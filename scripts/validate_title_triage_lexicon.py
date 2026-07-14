#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
import re
import sys
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple


REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.config import settings
from app.modes import get_mode_spec
from app.tools import (  # type: ignore
    _TITLE_TRIAGE_LEXICON_CACHE,
    _build_evidence_pack,
    _classify_candidate_row,
    _load_title_triage_lexicon,
)


TMP_DIR = REPO_ROOT / "outputs" / "_tmp_title_triage_validation"
TMP_DIR.mkdir(parents=True, exist_ok=True)


@contextmanager
def _settings_patch(name: str, value: Any):
    old = getattr(settings, name)
    setattr(settings, name, value)
    try:
        yield
    finally:
        setattr(settings, name, old)


def _invalidate_title_lexicon_cache() -> None:
    _TITLE_TRIAGE_LEXICON_CACHE.update(
        {
            "loaded": False,
            "path": "",
            "mtime": None,
        }
    )


def _write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_rows_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["title", "year", "journal", "match_groups", "source_count", "pmid", "doi", "url"]
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in fields})


def _run_case(name: str, fn: Callable[[], Dict[str, Any]]) -> Dict[str, Any]:
    t0 = time.perf_counter()
    try:
        detail = fn()
        ok = bool(detail.get("ok", False))
        err = ""
    except Exception as e:
        ok = False
        err = str(e)
        detail = {}
    elapsed = round(time.perf_counter() - t0, 6)
    return {
        "name": name,
        "ok": ok,
        "elapsed_sec": elapsed,
        "error": err,
        "detail": detail,
    }


def case_lexicon_integrity() -> Dict[str, Any]:
    _invalidate_title_lexicon_cache()
    lex = _load_title_triage_lexicon()

    source = str(lex.get("source", ""))
    path = str(lex.get("path", ""))
    errors = list(lex.get("errors", []) if isinstance(lex, dict) else [])
    counts = {
        "review": len(lex.get("review_patterns", []) if isinstance(lex, dict) else []),
        "intervention_design": len(lex.get("intervention_design_patterns", []) if isinstance(lex, dict) else []),
        "intervention_action": len(lex.get("intervention_action_patterns", []) if isinstance(lex, dict) else []),
        "observational": len(lex.get("observational_patterns", []) if isinstance(lex, dict) else []),
    }

    raw_payload: Dict[str, Any] = {}
    raw_patterns: List[str] = []
    cfg_path = REPO_ROOT / settings.title_triage_lexicon_path
    if cfg_path.exists():
        raw_payload = json.loads(cfg_path.read_text(encoding="utf-8"))
        for key in (
            "review_protocol_patterns",
            "intervention_design_patterns",
            "intervention_action_patterns",
            "observational_patterns",
        ):
            rows = raw_payload.get(key, [])
            if isinstance(rows, list):
                raw_patterns.extend([str(x) for x in rows if str(x).strip()])

    has_cn = any(re.search(r"[\u4e00-\u9fff]", p) for p in raw_patterns)
    has_en = any(re.search(r"[A-Za-z]", p) for p in raw_patterns)
    ok = (
        source == "file"
        and counts["review"] >= 25
        and counts["intervention_design"] >= 25
        and counts["intervention_action"] >= 25
        and counts["observational"] >= 35
        and has_cn
        and has_en
        and len(errors) == 0
    )
    return {
        "ok": ok,
        "source": source,
        "path": path,
        "counts": counts,
        "has_cn_patterns": has_cn,
        "has_en_patterns": has_en,
        "error_count": len(errors),
        "errors": errors[:5],
    }


def case_classification_matrix() -> Dict[str, Any]:
    samples: List[Tuple[str, str]] = [
        ("Systematic review and meta-analysis of AI counseling interventions", "review_or_protocol"),
        ("青少年焦虑干预的系统综述与荟萃分析", "review_or_protocol"),
        ("Study protocol for a randomized controlled trial of digital CBT", "review_or_protocol"),
        ("Randomized controlled trial of chatbot-assisted CBT for depression", "likely_intervention_effect"),
        ("Cluster-randomized clinical trial of school counseling program", "likely_intervention_effect"),
        ("双盲随机对照试验：数字干预降低社交焦虑", "likely_intervention_effect"),
        ("Cross-sectional study of depression and smartphone use among adolescents", "observational_or_non_effect"),
        ("回顾性队列研究：大学生焦虑风险因素", "observational_or_non_effect"),
        ("Qualitative thematic analysis of counselor experiences", "observational_or_non_effect"),
        ("Digital intervention for anxiety in college students", "uncertain_need_abstract"),
        ("心理咨询项目对学生福祉的影响", "uncertain_need_abstract"),
        ("Adolescent mental health support in schools", "uncertain_need_abstract"),
    ]
    rows: List[Dict[str, Any]] = []
    correct = 0
    for title, expected in samples:
        out = _classify_candidate_row({"title": title, "journal": "Journal of Tests"})
        got = str(out.get("class_label", ""))
        rows.append({"title": title, "expected": expected, "got": got, "priority": str(out.get("priority", ""))})
        if got == expected:
            correct += 1
    return {
        "ok": correct == len(samples),
        "total": len(samples),
        "correct": correct,
        "rows": rows,
    }


def case_precision_guard() -> Dict[str, Any]:
    samples: List[Tuple[str, str]] = [
        ("A school program for adolescent well-being", "uncertain_need_abstract"),
        ("Digital counseling intervention for anxiety", "uncertain_need_abstract"),
        ("Editorial: mental health support in schools", "observational_or_non_effect"),
        ("Peer support and depression in adolescents", "uncertain_need_abstract"),
        ("Validation study of a depression screening scale", "observational_or_non_effect"),
    ]
    rows: List[Dict[str, Any]] = []
    correct = 0
    for title, expected in samples:
        out = _classify_candidate_row({"title": title})
        got = str(out.get("class_label", ""))
        rows.append({"title": title, "expected": expected, "got": got, "reason": str(out.get("reason", ""))})
        if got == expected:
            correct += 1
    return {
        "ok": correct == len(samples),
        "total": len(samples),
        "correct": correct,
        "rows": rows,
    }


def case_journal_title_isolation() -> Dict[str, Any]:
    rows = [
        {
            "title": "Adolescent depression in schools",
            "journal": "Artificial Intelligence Review",
            "expected": "uncertain_need_abstract",
        },
        {
            "title": "校园心理健康结局研究",
            "journal": "系统综述与Meta分析",
            "expected": "uncertain_need_abstract",
        },
        {
            "title": "Randomized controlled trial of school counseling",
            "journal": "Journal of Observational Science",
            "expected": "likely_intervention_effect",
        },
    ]
    out_rows: List[Dict[str, Any]] = []
    correct = 0
    for row in rows:
        out = _classify_candidate_row(row)
        got = str(out.get("class_label", ""))
        expected = str(row.get("expected", ""))
        out_rows.append(
            {
                "title": str(row.get("title", "")),
                "journal": str(row.get("journal", "")),
                "expected": expected,
                "got": got,
            }
        )
        if got == expected:
            correct += 1
    return {
        "ok": correct == len(rows),
        "total": len(rows),
        "correct": correct,
        "rows": out_rows,
    }


def case_design_over_observational_precedence() -> Dict[str, Any]:
    samples = [
        "Prospective cohort follow-up of a randomized controlled intervention trial for anxiety",
        "前瞻性队列随访：随机对照干预试验的结局分析",
    ]
    rows = []
    correct = 0
    for title in samples:
        out = _classify_candidate_row({"title": title})
        got = str(out.get("class_label", ""))
        rows.append({"title": title, "got": got, "reason": str(out.get("reason", ""))})
        if got == "likely_intervention_effect":
            correct += 1
    return {
        "ok": correct == len(samples),
        "total": len(samples),
        "correct": correct,
        "rows": rows,
    }


def case_invalid_regex_resilience() -> Dict[str, Any]:
    tmp = TMP_DIR / "title_lexicon_invalid_regex.json"
    payload = {
        "review_protocol_patterns": ["["],
        "intervention_design_patterns": [r"\brandomized controlled trial\b", r"\brct\b"],
        "intervention_action_patterns": [r"\bintervention\b"],
        "observational_patterns": [r"\bcohort\b"],
    }
    _write_json(tmp, payload)

    _invalidate_title_lexicon_cache()
    with _settings_patch("title_triage_lexicon_path", str(tmp)):
        lex = _load_title_triage_lexicon()
        row_review = _classify_candidate_row({"title": "Systematic review of adolescent anxiety interventions"})
        row_trial = _classify_candidate_row({"title": "Randomized controlled trial of school counseling intervention"})
    _invalidate_title_lexicon_cache()

    errs = list(lex.get("errors", []) if isinstance(lex, dict) else [])
    ok = (
        len(errs) >= 1
        and str(row_review.get("class_label", "")) == "review_or_protocol"
        and str(row_trial.get("class_label", "")) == "likely_intervention_effect"
    )
    return {
        "ok": ok,
        "error_count": len(errs),
        "errors": errs[:5],
        "review_class": str(row_review.get("class_label", "")),
        "trial_class": str(row_trial.get("class_label", "")),
    }


def case_mtime_reload() -> Dict[str, Any]:
    tmp = TMP_DIR / "title_lexicon_mtime_reload.json"
    payload1 = {
        "review_protocol_patterns": [r"quantumreviewtag"],
        "intervention_design_patterns": [r"\brct\b"],
        "intervention_action_patterns": [r"\bintervention\b"],
        "observational_patterns": [r"\bcohort\b"],
    }
    payload2 = {
        "review_protocol_patterns": [r"neuroreviewtag"],
        "intervention_design_patterns": [r"\brct\b"],
        "intervention_action_patterns": [r"\bintervention\b"],
        "observational_patterns": [r"\bcohort\b"],
    }
    _write_json(tmp, payload1)

    _invalidate_title_lexicon_cache()
    with _settings_patch("title_triage_lexicon_path", str(tmp)):
        first = _classify_candidate_row({"title": "QuantumReviewTag for adolescent anxiety"})
        time.sleep(0.05)
        _write_json(tmp, payload2)
        second_old = _classify_candidate_row({"title": "QuantumReviewTag for adolescent anxiety"})
        second_new = _classify_candidate_row({"title": "NeuroReviewTag for adolescent anxiety"})
    _invalidate_title_lexicon_cache()

    first_ok = str(first.get("class_label", "")) == "review_or_protocol"
    second_old_ok = str(second_old.get("class_label", "")) != "review_or_protocol"
    second_new_ok = str(second_new.get("class_label", "")) == "review_or_protocol"
    return {
        "ok": bool(first_ok and second_old_ok and second_new_ok),
        "first_class": str(first.get("class_label", "")),
        "second_old_class": str(second_old.get("class_label", "")),
        "second_new_class": str(second_new.get("class_label", "")),
    }


def case_evidence_pack_integration() -> Dict[str, Any]:
    rows = [
        {
            "title": "Systematic review and meta-analysis of school counseling",
            "year": "2024",
            "journal": "Journal A",
            "match_groups": 3,
            "source_count": 2,
            "pmid": "",
            "doi": "10.0000/review",
            "url": "",
        },
        {
            "title": "Randomized controlled trial of school counseling intervention",
            "year": "2023",
            "journal": "Journal B",
            "match_groups": 3,
            "source_count": 2,
            "pmid": "",
            "doi": "10.0000/rct",
            "url": "",
        },
        {
            "title": "Prospective cohort study of adolescent depression risk factors",
            "year": "2022",
            "journal": "Journal C",
            "match_groups": 2,
            "source_count": 2,
            "pmid": "",
            "doi": "10.0000/obs",
            "url": "",
        },
        {
            "title": "Digital counseling intervention for adolescent anxiety",
            "year": "2025",
            "journal": "Journal D",
            "match_groups": 2,
            "source_count": 1,
            "pmid": "",
            "doi": "10.0000/uncertain",
            "url": "",
        },
    ]
    strict_csv = TMP_DIR / "pack_strict.csv"
    dedup_csv = TMP_DIR / "pack_dedup.csv"
    _write_rows_csv(strict_csv, rows)
    _write_rows_csv(dedup_csv, rows)

    with ExitStack() as stack:
        stack.enter_context(_settings_patch("feature_semantic_retrieval_enabled", False))
        stack.enter_context(_settings_patch("feature_llm_triage_enabled", False))
        mode = get_mode_spec("lite")
        pack = _build_evidence_pack(
            strict_csv_path=str(strict_csv),
            dedup_csv_path=str(dedup_csv),
            groups=[["school"], ["anxiety"]],
            mode_spec=mode,
            context_text="",
            from_year_ref=2015,
            llm_triage_max_rows=0,
            enforce_ai_hard_gate=False,
            enable_ai_sort_boost=False,
            enable_journal_prior=False,
            enable_final_rank_blend=False,
            enable_v4_verdict_rerank=False,
        )

    summary = dict((pack.get("summary") or {}) if isinstance(pack, dict) else {})
    class_counts = dict(summary.get("class_counts", {}) if isinstance(summary, dict) else {})
    scored_rows = list(pack.get("scored_rows", []) if isinstance(pack, dict) else [])
    by_doi = {
        str(r.get("doi", "")).strip().lower(): {
            "class_label": str(r.get("class_label", "")),
            "priority": str(r.get("priority", "")),
            "verdict": str(r.get("verdict", "")),
        }
        for r in scored_rows
    }
    expected = {
        "10.0000/review": ("review_or_protocol", "C", "exclude"),
        "10.0000/rct": ("likely_intervention_effect", "A", "include_candidate"),
        "10.0000/obs": ("observational_or_non_effect", "C", "background_only"),
        "10.0000/uncertain": ("uncertain_need_abstract", "B", "background_only"),
    }
    all_match = True
    for doi, (cl, pr, vd) in expected.items():
        got = by_doi.get(doi, {})
        if (
            str(got.get("class_label", "")) != cl
            or str(got.get("priority", "")) != pr
            or str(got.get("verdict", "")) != vd
        ):
            all_match = False
            break
    counts_ok = (
        int(class_counts.get("review_or_protocol", -1)) == 1
        and int(class_counts.get("likely_intervention_effect", -1)) == 1
        and int(class_counts.get("observational_or_non_effect", -1)) == 1
        and int(class_counts.get("uncertain_need_abstract", -1)) == 1
    )
    return {
        "ok": bool(pack.get("ok")) and all_match and counts_ok,
        "pack_ok": bool(pack.get("ok")),
        "class_counts": class_counts,
        "expected": expected,
        "got": by_doi,
        "priority_rows": len(list(pack.get("priority_rows", []) if isinstance(pack, dict) else [])),
    }


def case_real_csv_smoke() -> Dict[str, Any]:
    candidates: List[Path] = []
    for pat in ("*_strict_candidates.csv", "*_dedup_records.csv", "*_priority_reading.csv"):
        candidates.extend((REPO_ROOT / "outputs").glob(pat))
    if not candidates:
        return {"ok": True, "skipped": True, "reason": "no outputs csv found"}

    target = sorted(candidates, key=lambda p: p.stat().st_mtime, reverse=True)[0]
    rows: List[Dict[str, str]] = []
    with target.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader):
            title = str(row.get("title", "")).strip()
            if not title:
                continue
            rows.append({"title": title, "journal": str(row.get("journal", "")).strip()})
            if i >= 119:
                break

    if not rows:
        return {
            "ok": True,
            "skipped": True,
            "reason": "target csv has no title rows",
            "target": str(target.relative_to(REPO_ROOT)),
        }

    counts = {
        "review_or_protocol": 0,
        "likely_intervention_effect": 0,
        "observational_or_non_effect": 0,
        "uncertain_need_abstract": 0,
        "invalid": 0,
    }
    for row in rows:
        out = _classify_candidate_row(row)
        cl = str(out.get("class_label", ""))
        if cl in counts:
            counts[cl] += 1
        else:
            counts["invalid"] += 1

    return {
        "ok": counts["invalid"] == 0 and sum(counts[k] for k in counts if k != "invalid") == len(rows),
        "target": str(target.relative_to(REPO_ROOT)),
        "rows_checked": len(rows),
        "counts": counts,
    }


def _make_markdown_report(results: List[Dict[str, Any]], out_path: Path) -> None:
    total = len(results)
    passed = sum(1 for r in results if r.get("ok"))
    failed = total - passed
    lines: List[str] = []
    lines.append("# Title Triage Lexicon Validation")
    lines.append("")
    lines.append(f"- total: {total}")
    lines.append(f"- passed: {passed}")
    lines.append(f"- failed: {failed}")
    lines.append("")
    lines.append("| case | status | elapsed(s) | error |")
    lines.append("| --- | --- | ---: | --- |")
    for r in results:
        lines.append(
            f"| {r.get('name','')} | {'PASS' if r.get('ok') else 'FAIL'} | {r.get('elapsed_sec',0)} | {r.get('error','')} |"
        )
    lines.append("")
    for r in results:
        lines.append(f"## {r.get('name','')}")
        lines.append("")
        lines.append(f"- status: {'PASS' if r.get('ok') else 'FAIL'}")
        lines.append(f"- elapsed_sec: {r.get('elapsed_sec',0)}")
        if r.get("error"):
            lines.append(f"- error: {r.get('error','')}")
        lines.append("- detail:")
        lines.append("```json")
        lines.append(json.dumps(r.get("detail", {}), ensure_ascii=False, indent=2))
        lines.append("```")
        lines.append("")
    out_path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def main() -> int:
    cases: List[Tuple[str, Callable[[], Dict[str, Any]]]] = [
        ("lexicon_integrity", case_lexicon_integrity),
        ("classification_matrix", case_classification_matrix),
        ("precision_guard", case_precision_guard),
        ("journal_title_isolation", case_journal_title_isolation),
        ("design_over_observational_precedence", case_design_over_observational_precedence),
        ("invalid_regex_resilience", case_invalid_regex_resilience),
        ("mtime_reload", case_mtime_reload),
        ("evidence_pack_integration", case_evidence_pack_integration),
        ("real_csv_smoke", case_real_csv_smoke),
    ]
    results: List[Dict[str, Any]] = []
    for name, fn in cases:
        r = _run_case(name, fn)
        results.append(r)
        print(json.dumps({"case": name, "ok": r.get("ok"), "elapsed_sec": r.get("elapsed_sec")}, ensure_ascii=False))

    ts = time.strftime("%Y%m%d_%H%M%S")
    out_json = REPO_ROOT / "outputs" / f"title_triage_lexicon_validation_{ts}.json"
    out_md = REPO_ROOT / "outputs" / f"title_triage_lexicon_validation_{ts}.md"

    payload = {
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "total": len(results),
        "passed": sum(1 for r in results if r.get("ok")),
        "failed": sum(1 for r in results if not r.get("ok")),
        "results": results,
    }
    out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    _make_markdown_report(results, out_md)

    print(
        json.dumps(
            {
                "ok": True,
                "out_json": str(out_json.relative_to(REPO_ROOT)),
                "out_md": str(out_md.relative_to(REPO_ROOT)),
                "passed": payload["passed"],
                "failed": payload["failed"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

