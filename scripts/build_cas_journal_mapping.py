#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple
from urllib.parse import quote

import requests


REPO_ROOT = Path(__file__).resolve().parent.parent
MAPPING_DIR = REPO_ROOT / "config" / "journal_mapping"
RAW_DIR = MAPPING_DIR / "raw"

GITHUB_REPO_RAW_PREFIX = (
    "https://raw.githubusercontent.com/IvyScience/journalQuartile/master/"
    "%E4%B8%AD%E7%A7%91%E9%99%A2%E5%88%86%E5%8C%BA%E8%A1%A8%E5%8F%8AJCR"
    "%E5%8E%9F%E5%A7%8B%E6%95%B0%E6%8D%AE%E6%96%87%E4%BB%B6"
)
GITHUB_REPO_PAGE = "https://github.com/IvyScience/journalQuartile"
OFFICIAL_FENQUBIAO_HOME = "https://www.fenqubiao.com/"
OFFICIAL_FENQUBIAO_API = "https://webapi.fenqubiao.com/"
LETPUB_DETAIL_URL_TMPL = "https://www.letpub.com.cn/index.php?journalid={jid}&page=journalapp&view=detail"

DEFAULT_YEARS = [2025, 2023, 2022, 2021]

# 心理学抽样对比用（来自 LetPub 心理学检索页）
PSYCH_SAMPLE_LETPUB = [
    ("12039", "Annual Review of Organizational Psychology and Organizational Behavior"),
    ("685", "Annual Review of Psychology"),
    ("44388", "Nature Reviews Psychology"),
    ("6998", "PSYCHOLOGICAL BULLETIN"),
    ("7014", "PSYCHOTHERAPY AND PSYCHOSOMATICS"),
    ("12222", "Psychological Science in the Public Interest"),
    ("7918", "TRENDS IN COGNITIVE SCIENCES"),
    ("662", "Annual Review of Clinical Psychology"),
    ("10588", "Nature Human Behaviour"),
    ("10862", "Lancet Child & Adolescent Health"),
]


def _norm_space(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip())


def _norm_journal(s: str) -> str:
    t = _norm_space(s)
    return t.upper()


def _norm_issn(s: str) -> str:
    raw = re.sub(r"[^0-9Xx]", "", (s or ""))
    if len(raw) != 8:
        return ""
    return f"{raw[:4]}-{raw[4:].upper()}"


def _zone_num(s: str) -> str:
    m = re.search(r"([1-4])", str(s or ""))
    return m.group(1) if m else ""


def _bool_cn(s: str) -> str:
    return "1" if str(s or "").strip() == "是" else "0"


def _download_with_retry(url: str, out_path: Path, retries: int = 3) -> None:
    last_err: Optional[Exception] = None
    for i in range(retries):
        try:
            resp = requests.get(url, timeout=60)
            resp.raise_for_status()
            out_path.write_bytes(resp.content)
            return
        except Exception as e:  # pragma: no cover - network instability
            last_err = e
            if i < retries - 1:
                time.sleep(1.2 * (i + 1))
    raise RuntimeError(f"download failed after retries: {url}; err={last_err}")


def _fetch_raw_if_missing(year: int, force: bool) -> Path:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    fn = f"FQBJCR{year}-UTF8.csv"
    p = RAW_DIR / fn
    if p.exists() and (not force):
        return p
    url = f"{GITHUB_REPO_RAW_PREFIX}/{quote(fn)}"
    _download_with_retry(url, p)
    return p


def _read_csv(path: Path) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _build_long_rows(years: Iterable[int], force_download: bool = False) -> List[Dict[str, str]]:
    long_rows: List[Dict[str, str]] = []
    for y in years:
        raw_path = _fetch_raw_if_missing(y, force=force_download)
        rows = _read_csv(raw_path)
        for r in rows:
            journal = _norm_space(str(r.get("Journal", "")))
            if not journal:
                continue
            issn = _norm_issn(str(r.get("ISSN", "")))
            row: Dict[str, str] = {
                "cas_version_year": str(y),
                "journal_title": journal,
                "journal_title_norm": _norm_journal(journal),
                "issn": str(r.get("ISSN", "")).strip(),
                "issn_norm": issn,
                "is_top": _bool_cn(str(r.get("Top", ""))),
                "is_review_journal": _bool_cn(str(r.get("Review", ""))),
                "is_open_access": _bool_cn(str(r.get("Open Access", ""))),
                "oa_journal_index_oaj": _bool_cn(str(r.get("OA Journal Index（OAJ）", ""))),
                "wos_index": _norm_space(str(r.get("Web of Science", ""))),
                "cas_big_category": _norm_space(str(r.get("大类", ""))),
                "cas_big_zone": _zone_num(str(r.get("大类分区", ""))),
                "source_repo": GITHUB_REPO_PAGE,
                "source_file": raw_path.name,
                "source_url": f"{GITHUB_REPO_RAW_PREFIX}/{quote(raw_path.name)}",
                "source_note": "IvyScience/journalQuartile raw FQBJCR table",
            }
            for i in range(1, 7):
                small = _norm_space(str(r.get(f"小类{i}", "")))
                row[f"cas_small_{i}"] = small
                row[f"cas_small_{i}_zone"] = _zone_num(str(r.get(f"小类{i}分区", "")))
            long_rows.append(row)
    return long_rows


def _latest_rows(long_rows: List[Dict[str, str]]) -> List[Dict[str, str]]:
    sorted_rows = sorted(
        long_rows,
        key=lambda x: (
            int(x.get("cas_version_year", "0") or 0),
            x.get("journal_title_norm", ""),
            x.get("issn_norm", ""),
        ),
        reverse=True,
    )
    picked: Dict[str, Dict[str, str]] = {}
    for r in sorted_rows:
        k = r.get("issn_norm", "") or r.get("journal_title_norm", "")
        if not k:
            continue
        if k not in picked:
            picked[k] = dict(r)
    out = list(picked.values())
    out.sort(key=lambda x: (x.get("cas_big_category", ""), x.get("journal_title_norm", "")))
    return out


def _psychology_subset(rows: List[Dict[str, str]]) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    for r in rows:
        big = (r.get("cas_big_category", "") or "").upper()
        sm = " ".join(str(r.get(f"cas_small_{i}", "") or "") for i in range(1, 7)).upper()
        if ("心理学" in big) or ("PSYCHOLOGY" in big) or ("心理学" in sm) or ("PSYCHOLOGY" in sm):
            out.append(r)
    return out


def _write_csv(path: Path, rows: List[Dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fields = list(rows[0].keys())
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def _lookup_latest_by_journal(rows: List[Dict[str, str]], journal_name: str) -> Optional[Dict[str, str]]:
    key = _norm_journal(journal_name)
    for r in rows:
        if r.get("journal_title_norm", "") == key:
            return r
    return None


def _extract_letpub_2025_zone(journal_id: str) -> Tuple[str, str]:
    # 依赖 pandas 会额外加重 requirements；这里用 requests + read_html 的轻依赖方式不可取。
    # 改用页面文本正则抽取第一段“2025升级版”区块的“心理学 x区 ... 是/否”信息，若失败返回空。
    # 为保证脚本稳健，抽样比对失败不会阻断主流程。
    try:
        import pandas as pd  # type: ignore
    except Exception:
        return "", ""
    url = LETPUB_DETAIL_URL_TMPL.format(jid=journal_id)
    try:
        tables = pd.read_html(url)
    except Exception:
        return "", ""
    for t in tables:
        cols = [str(c) for c in t.columns]
        if any("大类学科" in c for c in cols) and any("Top期刊" in c for c in cols):
            first = t.iloc[0]
            big = str(first.get("大类学科", ""))
            m = re.search(r"([1-4])区", big)
            zone = m.group(1) if m else ""
            top = str(first.get("Top期刊", "")).strip()
            return zone, top
    return "", ""


def _build_cross_check_report(latest_rows: List[Dict[str, str]]) -> Dict[str, object]:
    checks: List[Dict[str, str]] = []
    ok = 0
    parsed = 0
    for jid, journal in PSYCH_SAMPLE_LETPUB:
        let_zone, let_top = _extract_letpub_2025_zone(jid)
        loc = _lookup_latest_by_journal(latest_rows, journal)
        local_zone = (loc or {}).get("cas_big_zone", "")
        local_top_cn = "是" if (loc or {}).get("is_top", "0") == "1" else "否"
        status = "NA"
        if let_zone:
            parsed += 1
            status = "OK" if (let_zone == local_zone and let_top == local_top_cn) else "DIFF"
            if status == "OK":
                ok += 1
        checks.append(
            {
                "journal": journal,
                "letpub_journal_id": jid,
                "letpub_zone": let_zone,
                "letpub_top": let_top,
                "local_zone": local_zone,
                "local_top": local_top_cn,
                "status": status,
                "letpub_url": LETPUB_DETAIL_URL_TMPL.format(jid=jid),
            }
        )
    return {
        "parsed": parsed,
        "matched": ok,
        "total": len(PSYCH_SAMPLE_LETPUB),
        "checks": checks,
    }


def _write_validation_markdown(path: Path, summary: Dict[str, object]) -> None:
    checks = summary.get("checks", [])
    lines = [
        "# CAS Mapping Validation (Psychology Sample)",
        "",
        f"- parsed: {summary.get('parsed', 0)} / {summary.get('total', 0)}",
        f"- matched: {summary.get('matched', 0)}",
        "",
        "## Sample Checks",
        "",
        "| Journal | LetPub Zone | LetPub Top | Local Zone | Local Top | Status | LetPub URL |",
        "|---|---:|---|---:|---|---|---|",
    ]
    for c in checks if isinstance(checks, list) else []:
        lines.append(
            f"| {c.get('journal','')} | {c.get('letpub_zone','')} | {c.get('letpub_top','')} | "
            f"{c.get('local_zone','')} | {c.get('local_top','')} | {c.get('status','')} | "
            f"{c.get('letpub_url','')} |"
        )
    path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


@dataclass
class BuildResult:
    long_csv: Path
    latest_csv: Path
    psychology_csv: Path
    metadata_json: Path
    validation_md: Path


def build_mapping(years: Iterable[int], force_download: bool, with_cross_check: bool) -> BuildResult:
    years_list = list(dict.fromkeys(int(y) for y in years))
    long_rows = _build_long_rows(years_list, force_download=force_download)
    latest = _latest_rows(long_rows)
    psych = _psychology_subset(latest)

    long_csv = MAPPING_DIR / "cas_journal_mapping_long_2025_2023_2022_2021.csv"
    latest_csv = MAPPING_DIR / "cas_journal_mapping_latest_pref_2025.csv"
    psychology_csv = MAPPING_DIR / "cas_journal_mapping_psychology_pref_2025.csv"
    metadata_json = MAPPING_DIR / "cas_journal_mapping_metadata.json"
    validation_md = MAPPING_DIR / "cas_journal_mapping_validation_psych_sample.md"

    _write_csv(long_csv, long_rows)
    _write_csv(latest_csv, latest)
    _write_csv(psychology_csv, psych)

    meta = {
        "years_loaded": years_list,
        "official_reference": {
            "fenqubiao_home": OFFICIAL_FENQUBIAO_HOME,
            "fenqubiao_api": OFFICIAL_FENQUBIAO_API,
        },
        "source_repository": GITHUB_REPO_PAGE,
        "source_file_pattern": "FQBJCR{year}-UTF8.csv",
        "counts": {
            "long_rows": len(long_rows),
            "latest_rows": len(latest),
            "psychology_rows": len(psych),
        },
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }

    if with_cross_check:
        validation = _build_cross_check_report(latest)
        meta["letpub_cross_check"] = {
            "parsed": int(validation.get("parsed", 0)),
            "matched": int(validation.get("matched", 0)),
            "total": int(validation.get("total", 0)),
            "source": "LetPub journal detail pages",
        }
        _write_validation_markdown(validation_md, validation)
    else:
        if validation_md.exists():
            validation_md.unlink()

    metadata_json.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return BuildResult(
        long_csv=long_csv,
        latest_csv=latest_csv,
        psychology_csv=psychology_csv,
        metadata_json=metadata_json,
        validation_md=validation_md,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Build standalone CAS journal mapping files (2025 preferred, fallback to earlier years)."
    )
    parser.add_argument(
        "--years",
        nargs="+",
        type=int,
        default=DEFAULT_YEARS,
        help="Year list priority (default: 2025 2023 2022 2021)",
    )
    parser.add_argument(
        "--force-download",
        action="store_true",
        help="Force re-download raw csv files even if local cache exists.",
    )
    parser.add_argument(
        "--cross-check-letpub",
        action="store_true",
        help="Run a psychology sample cross-check against LetPub detail pages.",
    )
    args = parser.parse_args()

    res = build_mapping(
        years=args.years,
        force_download=bool(args.force_download),
        with_cross_check=bool(args.cross_check_letpub),
    )
    print("CAS mapping build completed:")
    print(f"- long: {res.long_csv.relative_to(REPO_ROOT)}")
    print(f"- latest: {res.latest_csv.relative_to(REPO_ROOT)}")
    print(f"- psychology: {res.psychology_csv.relative_to(REPO_ROOT)}")
    print(f"- metadata: {res.metadata_json.relative_to(REPO_ROOT)}")
    if res.validation_md.exists():
        print(f"- validation: {res.validation_md.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
