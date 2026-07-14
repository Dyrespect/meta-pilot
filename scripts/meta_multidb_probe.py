#!/usr/bin/env python3
"""Multi-database rapid scoping probe for meta-analysis topic feasibility.

Databases:
- PubMed (NCBI E-utilities)
- Europe PMC
- OpenAlex
- Semantic Scholar

This script is designed for topic-level triage, not final screening.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from collections import defaultdict
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Dict, List, Tuple

import requests


@dataclass
class Record:
    db: str
    title: str
    year: str
    journal: str
    doi: str
    pmid: str
    url: str


def clean_spaces(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).strip()


def norm_title(s: str) -> str:
    s = clean_spaces(s).lower()
    s = re.sub(r"[^a-z0-9\s]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def qterm(term: str) -> str:
    term = term.strip()
    if " " in term:
        return f'"{term}"'
    return term


def has_ascii_alnum(term: str) -> bool:
    return bool(re.search(r"[A-Za-z0-9]", term or ""))


def build_pubmed_base(groups: List[List[str]], from_year: int) -> str:
    parts = []
    for g in groups:
        valid_terms = [t for t in g if has_ascii_alnum(t)]
        if not valid_terms:
            continue
        ors = [f"{qterm(t)}[Title/Abstract]" for t in valid_terms]
        parts.append("(" + " OR ".join(ors) + ")")
    if not parts:
        core = '"__no_valid_ascii_term__[Title/Abstract]"'
    else:
        core = " AND ".join(parts)
    return f"({core}) AND (\"{from_year}/01/01\"[Date - Publication] : \"3000\"[Date - Publication])"


def build_epmc_base(groups: List[List[str]], from_year: int) -> str:
    parts = []
    for g in groups:
        ors = []
        valid_terms = [t for t in g if has_ascii_alnum(t)]
        if not valid_terms:
            continue
        for t in valid_terms:
            t = t.strip()
            if " " in t:
                ors.append(f'TITLE:"{t}"')
                ors.append(f'ABSTRACT:"{t}"')
            else:
                ors.append(f"TITLE:{t}")
                ors.append(f"ABSTRACT:{t}")
        parts.append("(" + " OR ".join(ors) + ")")
    if not parts:
        core = '(TITLE:"__no_valid_ascii_term__" OR ABSTRACT:"__no_valid_ascii_term__")'
    else:
        core = " AND ".join(parts)
    return f"({core}) AND PUB_YEAR:[{from_year} TO 3000]"


def build_flat_query(groups: List[List[str]]) -> str:
    # High-signal query: one representative term per group.
    picks: List[str] = []
    for g in groups:
        chosen = ""
        for t in g:
            if has_ascii_alnum(t):
                chosen = t.strip()
                break
        if not chosen:
            chosen = g[0].strip()
        picks.append(chosen)
    # Dedupe while preserving order
    out = []
    seen = set()
    for t in picks:
        low = t.lower()
        if low not in seen:
            seen.add(low)
            out.append(t)
    return " ".join(out)


def build_relaxed_query(groups: List[List[str]]) -> str:
    # Relaxed query: prefer compact single-word terms for broader retrieval APIs.
    picks: List[str] = []
    for g in groups:
        chosen = ""
        for t in g:
            t = t.strip()
            if " " not in t and has_ascii_alnum(t):
                chosen = t
                break
        if not chosen:
            for t in g:
                if has_ascii_alnum(t):
                    chosen = t.strip()
                    break
        if not chosen:
            chosen = g[0].strip()
        picks.append(chosen)
    out = []
    seen = set()
    for t in picks:
        low = t.lower()
        if low not in seen:
            seen.add(low)
            out.append(t)
    return " ".join(out)


def retry_get(url: str, params: dict, timeout: int = 40, retries: int = 3) -> requests.Response:
    last_err = None
    for i in range(retries):
        try:
            r = requests.get(url, params=params, timeout=timeout)
            r.raise_for_status()
            return r
        except Exception as e:  # pragma: no cover
            last_err = e
            time.sleep(1.2 * (i + 1))
    raise RuntimeError(f"Request failed after retries: {url} params={params} err={last_err}")


def safe_call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs), None
    except Exception as e:  # pragma: no cover
        return None, str(e)


def pubmed_counts(base_q: str) -> Dict[str, dict]:
    endpoint = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
    lanes = {
        "broad": base_q,
        "meta": base_q
        + ' AND ("Meta-Analysis"[Publication Type] OR "Systematic Review"[Publication Type] OR meta-analysis[Title] OR "systematic review"[Title])',
        "intervention": base_q
        + ' AND ("Randomized Controlled Trial"[Publication Type] OR random*[Title/Abstract] OR trial[Title/Abstract] OR intervention[Title/Abstract] OR program[Title/Abstract])',
    }
    out = {}
    for lane, q in lanes.items():
        r = retry_get(endpoint, {"db": "pubmed", "term": q, "retmode": "json", "retmax": 0})
        out[lane] = {
            "count": int(r.json()["esearchresult"]["count"]),
            "url": r.url,
            "query": q,
        }
    return out


def pubmed_records(base_q: str, top_n: int) -> List[Record]:
    esearch = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
    esummary = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
    r = retry_get(
        esearch,
        {
            "db": "pubmed",
            "term": base_q,
            "retmode": "json",
            "retmax": top_n,
            "sort": "relevance",
        },
    )
    ids = r.json()["esearchresult"]["idlist"]
    if not ids:
        return []
    # chunk in case of long URLs
    recs: List[Record] = []
    for i in range(0, len(ids), 200):
        chunk = ids[i : i + 200]
        s = retry_get(esummary, {"db": "pubmed", "id": ",".join(chunk), "retmode": "json"})
        data = s.json()["result"]
        for pmid in chunk:
            item = data.get(pmid, {})
            title = clean_spaces(item.get("title", ""))
            if not title:
                continue
            recs.append(
                Record(
                    db="pubmed",
                    title=title,
                    year=clean_spaces(item.get("pubdate", ""))[:4],
                    journal=clean_spaces(item.get("fulljournalname") or item.get("source", "")),
                    doi="",
                    pmid=pmid,
                    url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                )
            )
    return recs


def epmc_counts(base_q: str) -> Dict[str, dict]:
    endpoint = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
    lanes = {
        "broad": base_q,
        "meta": base_q
        + ' AND (TITLE:"systematic review" OR ABSTRACT:"systematic review" OR TITLE:"meta-analysis" OR ABSTRACT:"meta-analysis")',
        "intervention": base_q
        + " AND (TITLE:trial OR ABSTRACT:trial OR TITLE:intervention OR ABSTRACT:intervention OR TITLE:program OR ABSTRACT:program OR TITLE:random* OR ABSTRACT:random*)",
    }
    out = {}
    for lane, q in lanes.items():
        r = retry_get(endpoint, {"query": q, "format": "json", "pageSize": 1})
        out[lane] = {
            "count": int(r.json().get("hitCount", 0)),
            "url": r.url,
            "query": q,
        }
    return out


def epmc_records(base_q: str, top_n: int) -> List[Record]:
    endpoint = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
    recs: List[Record] = []
    page_size = 100
    pages = max(1, (top_n + page_size - 1) // page_size)
    for page in range(1, pages + 1):
        r = retry_get(
            endpoint,
            {
                "query": base_q,
                "format": "json",
                "pageSize": page_size,
                "page": page,
            },
        )
        results = r.json().get("resultList", {}).get("result", [])
        if not results:
            break
        for it in results:
            title = clean_spaces(it.get("title", ""))
            if not title:
                continue
            doi = clean_spaces(it.get("doi", ""))
            pmid = clean_spaces(it.get("pmid", ""))
            pid = clean_spaces(it.get("id", ""))
            source = clean_spaces(it.get("source", "")).lower()
            if pmid:
                url = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
            elif source and pid:
                url = f"https://europepmc.org/article/{source}/{pid}"
            else:
                url = ""
            recs.append(
                Record(
                    db="europepmc",
                    title=title,
                    year=clean_spaces(str(it.get("pubYear", ""))),
                    journal=clean_spaces(it.get("journalTitle", "")),
                    doi=doi,
                    pmid=pmid,
                    url=url,
                )
            )
            if len(recs) >= top_n:
                return recs
    return recs[:top_n]


def openalex_counts(flat_q: str, relaxed_q: str, from_year: int) -> Dict[str, dict]:
    endpoint = "https://api.openalex.org/works"
    lanes = {
        "broad": [flat_q, relaxed_q],
        "meta": [f"{flat_q} systematic review meta-analysis", f"{relaxed_q} systematic review meta-analysis"],
        "intervention": [f"{flat_q} intervention randomized trial program", f"{relaxed_q} intervention randomized trial program"],
    }
    out = {}
    for lane, q_list in lanes.items():
        best = {"count": -1, "url": "", "query": ""}
        for q in q_list:
            params = {
                "filter": f"title_and_abstract.search:{q},from_publication_date:{from_year}-01-01,type:article",
                "per-page": 1,
                "mailto": "meta-agent@example.com",
            }
            r = retry_get(endpoint, params)
            c = int(r.json().get("meta", {}).get("count", 0))
            if c > best["count"]:
                best = {"count": c, "url": r.url, "query": q}
        out[lane] = best
    return out


def openalex_records(flat_q: str, relaxed_q: str, from_year: int, top_n: int) -> List[Record]:
    endpoint = "https://api.openalex.org/works"
    recs: List[Record] = []
    cursor = "*"
    per_page = min(200, top_n)
    while len(recs) < top_n:
        params = {
            "filter": f"title_and_abstract.search:{relaxed_q},from_publication_date:{from_year}-01-01,type:article",
            "per-page": per_page,
            "cursor": cursor,
            "mailto": "meta-agent@example.com",
            "select": "id,display_name,publication_year,doi,primary_location,ids",
        }
        r = retry_get(endpoint, params)
        js = r.json()
        results = js.get("results", [])
        if not results:
            break
        for it in results:
            title = clean_spaces(it.get("display_name", ""))
            if not title:
                continue
            doi = clean_spaces(it.get("doi", "")).replace("https://doi.org/", "")
            ids = it.get("ids", {}) or {}
            pmid = ""
            pmid_url = ids.get("pmid", "") if isinstance(ids, dict) else ""
            if pmid_url:
                pmid = pmid_url.rstrip("/").split("/")[-1]
            src = (it.get("primary_location") or {}).get("source") or {}
            journal = clean_spaces(src.get("display_name", ""))
            url = clean_spaces(it.get("id", ""))
            recs.append(
                Record(
                    db="openalex",
                    title=title,
                    year=str(it.get("publication_year", "")),
                    journal=journal,
                    doi=doi,
                    pmid=pmid,
                    url=url,
                )
            )
            if len(recs) >= top_n:
                break
        cursor = js.get("meta", {}).get("next_cursor")
        if not cursor:
            break
    return recs[:top_n]


def s2_counts(flat_q: str) -> Dict[str, dict]:
    endpoint = "https://api.semanticscholar.org/graph/v1/paper/search"
    lanes = {
        "broad": flat_q,
        "meta": f"{flat_q} systematic review meta-analysis",
        "intervention": f"{flat_q} intervention randomized trial program",
    }
    out = {}
    for lane, q in lanes.items():
        r = retry_get(endpoint, {"query": q, "limit": 1, "fields": "title"})
        out[lane] = {
            "count": int(r.json().get("total", 0)),
            "url": r.url,
            "query": q,
        }
    return out


def s2_records(flat_q: str, top_n: int) -> List[Record]:
    endpoint = "https://api.semanticscholar.org/graph/v1/paper/search"
    recs: List[Record] = []
    limit = min(100, top_n)
    offset = 0
    while len(recs) < top_n:
        r = retry_get(
            endpoint,
            {
                "query": flat_q,
                "limit": limit,
                "offset": offset,
                "fields": "title,year,venue,externalIds,url",
            },
        )
        data = r.json().get("data", [])
        if not data:
            break
        for it in data:
            title = clean_spaces(it.get("title", ""))
            if not title:
                continue
            ext = it.get("externalIds", {}) or {}
            doi = clean_spaces(ext.get("DOI", ""))
            pmid = clean_spaces(ext.get("PubMed", ""))
            recs.append(
                Record(
                    db="semanticscholar",
                    title=title,
                    year=str(it.get("year", "")),
                    journal=clean_spaces(it.get("venue", "")),
                    doi=doi,
                    pmid=pmid,
                    url=clean_spaces(it.get("url", "")),
                )
            )
            if len(recs) >= top_n:
                break
        offset += limit
    return recs[:top_n]


def crossref_counts(flat_q: str, from_year: int) -> Dict[str, dict]:
    endpoint = "https://api.crossref.org/works"
    lanes = {
        "broad": flat_q,
        "meta": f"{flat_q} systematic review meta-analysis",
        "intervention": f"{flat_q} intervention randomized trial program",
    }
    out = {}
    for lane, q in lanes.items():
        params = {
            "query.bibliographic": q,
            "rows": 0,
            "filter": f"from-pub-date:{from_year}-01-01,type:journal-article",
            "sort": "relevance",
        }
        r = retry_get(endpoint, params)
        total = int(r.json().get("message", {}).get("total-results", 0))
        out[lane] = {"count": total, "url": r.url, "query": q}
    return out


def crossref_records(flat_q: str, from_year: int, top_n: int) -> List[Record]:
    endpoint = "https://api.crossref.org/works"
    recs: List[Record] = []
    rows = min(100, top_n)
    offset = 0
    while len(recs) < top_n:
        params = {
            "query.bibliographic": flat_q,
            "rows": rows,
            "offset": offset,
            "filter": f"from-pub-date:{from_year}-01-01,type:journal-article",
            "sort": "relevance",
        }
        r = retry_get(endpoint, params)
        items = r.json().get("message", {}).get("items", [])
        if not items:
            break
        for it in items:
            title_list = it.get("title", []) or []
            title = clean_spaces(title_list[0] if title_list else "")
            if not title:
                continue
            year = ""
            for dt_key in ["published-print", "published-online", "created"]:
                if dt_key in it:
                    parts = it[dt_key].get("date-parts", [[]])
                    if parts and parts[0]:
                        year = str(parts[0][0])
                        break
            journal_list = it.get("container-title", []) or []
            journal = clean_spaces(journal_list[0] if journal_list else "")
            doi = clean_spaces(it.get("DOI", ""))
            url = clean_spaces(it.get("URL", ""))
            recs.append(
                Record(
                    db="crossref",
                    title=title,
                    year=year,
                    journal=journal,
                    doi=doi,
                    pmid="",
                    url=url,
                )
            )
            if len(recs) >= top_n:
                break
        offset += rows
    return recs[:top_n]


def group_match_count(title: str, groups: List[List[str]]) -> int:
    t = clean_spaces(title).lower()
    hit = 0
    for g in groups:
        if any(term.lower() in t for term in g):
            hit += 1
    return hit


def dedupe(records: List[Record], groups: List[List[str]]) -> Tuple[List[dict], Dict[str, int]]:
    merged: Dict[str, dict] = {}
    alias_to_key: Dict[str, str] = {}
    for r in records:
        doi = r.doi.lower().strip()
        pmid = r.pmid.strip()
        tkey = norm_title(r.title)
        candidate_keys = []
        if doi:
            candidate_keys.append(f"doi:{doi}")
        if pmid:
            candidate_keys.append(f"pmid:{pmid}")
        candidate_keys.append(f"title:{tkey}")

        key = ""
        for ck in candidate_keys:
            if ck in alias_to_key:
                key = alias_to_key[ck]
                break
        if not key:
            key = candidate_keys[0]

        if key not in merged:
            merged[key] = {
                "key": key,
                "title": r.title,
                "year": r.year,
                "journal": r.journal,
                "doi": r.doi,
                "pmid": r.pmid,
                "url": r.url,
                "sources": set([r.db]),
            }
            for ck in candidate_keys:
                alias_to_key[ck] = key
        else:
            merged[key]["sources"].add(r.db)
            if not merged[key]["doi"] and r.doi:
                merged[key]["doi"] = r.doi
            if not merged[key]["pmid"] and r.pmid:
                merged[key]["pmid"] = r.pmid
            if not merged[key]["url"] and r.url:
                merged[key]["url"] = r.url
            for ck in candidate_keys:
                alias_to_key[ck] = key

    rows = []
    stats = {
        "strict_match_all_groups": 0,
        "match_2_groups": 0,
        "match_1_or_less": 0,
        "total_dedup": 0,
    }
    for item in merged.values():
        m = group_match_count(item["title"], groups)
        if m >= len(groups):
            stats["strict_match_all_groups"] += 1
        elif m == len(groups) - 1:
            stats["match_2_groups"] += 1
        else:
            stats["match_1_or_less"] += 1
        item["match_groups"] = m
        item["source_count"] = len(item["sources"])
        item["sources"] = ",".join(sorted(item["sources"]))
        rows.append(item)
    rows.sort(key=lambda x: (x["match_groups"], x["source_count"], x["year"]), reverse=True)
    stats["total_dedup"] = len(rows)
    return rows, stats


def write_csv(path: str, rows: List[dict], fields: List[str]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in fields})


def main() -> int:
    parser = argparse.ArgumentParser(description="Rapid multi-DB feasibility probe for meta-analysis topics.")
    parser.add_argument(
        "--group",
        action="append",
        required=True,
        help="Synonym group split by '|', e.g. 'school bullying|bullying'",
    )
    parser.add_argument("--from-year", type=int, default=2010)
    parser.add_argument("--top-n", type=int, default=150)
    parser.add_argument("--out-prefix", required=True)
    args = parser.parse_args()

    groups: List[List[str]] = []
    for g in args.group:
        terms = [clean_spaces(x) for x in g.split("|") if clean_spaces(x)]
        if not terms:
            continue
        groups.append(terms)
    if not groups:
        raise SystemExit("No valid groups provided.")

    pubmed_q = build_pubmed_base(groups, args.from_year)
    epmc_q = build_epmc_base(groups, args.from_year)
    flat_q = build_flat_query(groups)
    relaxed_q = build_relaxed_query(groups)

    counts = {
        "topic_groups": groups,
        "from_year": args.from_year,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "queries": {
            "pubmed_base": pubmed_q,
            "epmc_base": epmc_q,
            "flat_q": flat_q,
            "relaxed_q": relaxed_q,
        },
        "errors": {},
    }

    # Counts
    for db_name, fn, fn_args in [
        ("pubmed", pubmed_counts, (pubmed_q,)),
        ("europepmc", epmc_counts, (epmc_q,)),
        ("openalex", openalex_counts, (flat_q, relaxed_q, args.from_year)),
        ("crossref", crossref_counts, (relaxed_q, args.from_year)),
        ("semanticscholar", s2_counts, (flat_q,)),
    ]:
        data, err = safe_call(fn, *fn_args)
        if err:
            counts["errors"][db_name] = err
            counts[db_name] = {
                "broad": {"count": -1, "url": "", "query": ""},
                "meta": {"count": -1, "url": "", "query": ""},
                "intervention": {"count": -1, "url": "", "query": ""},
            }
        else:
            counts[db_name] = data

    # Records for precision triage and dedupe estimation
    all_recs: List[Record] = []
    for db_name, fn, fn_args in [
        ("pubmed", pubmed_records, (pubmed_q, args.top_n)),
        ("europepmc", epmc_records, (epmc_q, args.top_n)),
        ("openalex", openalex_records, (flat_q, relaxed_q, args.from_year, args.top_n)),
        ("crossref", crossref_records, (relaxed_q, args.from_year, args.top_n)),
        ("semanticscholar", s2_records, (flat_q, args.top_n)),
    ]:
        data, err = safe_call(fn, *fn_args)
        if err:
            counts["errors"][f"{db_name}_records"] = err
            continue
        all_recs.extend(data)

    raw_rows = [asdict(r) for r in all_recs]
    dedup_rows, relevance_stats = dedupe(all_recs, groups)

    # Save outputs
    counts_path = f"{args.out_prefix}_counts.json"
    raw_path = f"{args.out_prefix}_raw_records.csv"
    dedup_path = f"{args.out_prefix}_dedup_records.csv"
    strict_path = f"{args.out_prefix}_strict_candidates.csv"
    md_path = f"{args.out_prefix}_summary.md"

    with open(counts_path, "w", encoding="utf-8") as f:
        json.dump(counts, f, indent=2, ensure_ascii=False)

    write_csv(raw_path, raw_rows, ["db", "title", "year", "journal", "doi", "pmid", "url"])
    write_csv(
        dedup_path,
        dedup_rows,
        [
            "key",
            "title",
            "year",
            "journal",
            "doi",
            "pmid",
            "url",
            "sources",
            "source_count",
            "match_groups",
        ],
    )
    strict_rows = [r for r in dedup_rows if int(r.get("match_groups", 0)) >= len(groups)]
    write_csv(
        strict_path,
        strict_rows,
        [
            "title",
            "year",
            "journal",
            "sources",
            "source_count",
            "doi",
            "pmid",
            "url",
            "match_groups",
        ],
    )

    per_source = defaultdict(int)
    for r in all_recs:
        per_source[r.db] += 1

    with open(md_path, "w", encoding="utf-8") as f:
        f.write("# Rapid Multi-DB Probe Summary\n\n")
        f.write(f"Generated at (UTC): {counts['generated_at']}\n\n")
        f.write("## Topic Groups\n")
        for i, g in enumerate(groups, start=1):
            f.write(f"- Group {i}: {', '.join(g)}\n")
        f.write("\n")
        f.write("## Count Snapshot\n")
        for db in ["pubmed", "europepmc", "openalex", "crossref", "semanticscholar"]:
            f.write(f"- {db}: broad={counts[db]['broad']['count']}, meta={counts[db]['meta']['count']}, intervention={counts[db]['intervention']['count']}\n")
        f.write("\n")
        if counts.get("errors"):
            f.write("## Source Errors\n")
            for k, v in counts["errors"].items():
                f.write(f"- {k}: {v}\n")
            f.write("\n")
        f.write("## Retrieved Records (Top-N per source)\n")
        f.write(f"- Requested top_n per source: {args.top_n}\n")
        for db, n in sorted(per_source.items()):
            f.write(f"- {db}: {n}\n")
        f.write("\n")
        f.write("## Dedup + Title-level Relevance Heuristic\n")
        f.write(f"- Dedup unique records: {relevance_stats['total_dedup']}\n")
        f.write(f"- Strict (title matches all groups): {relevance_stats['strict_match_all_groups']}\n")
        f.write(f"- Medium (title matches 2 groups): {relevance_stats['match_2_groups']}\n")
        f.write(f"- Low (title matches <=1 group): {relevance_stats['match_1_or_less']}\n")
        f.write("\n")
        if relevance_stats["total_dedup"]:
            strict_ratio = relevance_stats["strict_match_all_groups"] / relevance_stats["total_dedup"]
            med_plus_ratio = (
                relevance_stats["strict_match_all_groups"] + relevance_stats["match_2_groups"]
            ) / relevance_stats["total_dedup"]
            f.write(f"- Strict ratio: {strict_ratio:.3f}\n")
            f.write(f"- Medium+ ratio: {med_plus_ratio:.3f}\n")
            f.write("\n")

        f.write("## Notes\n")
        f.write("- Counts are API-level retrieval counts and are not equivalent across databases.\n")
        f.write("- Use dedup + relevance ratios to calibrate effective candidate volume before full screening.\n")

    print(json.dumps({
        "counts_path": counts_path,
        "raw_path": raw_path,
        "dedup_path": dedup_path,
        "strict_path": strict_path,
        "summary_path": md_path,
        "unique_dedup": relevance_stats["total_dedup"],
        "strict_match_all_groups": relevance_stats["strict_match_all_groups"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
