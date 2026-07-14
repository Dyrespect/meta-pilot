#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple


REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.config import settings
from app.modes import get_mode_spec
from app.tools import (  # type: ignore
    _AI_SIGNAL_LEXICON_CACHE,
    _ai_term_markers_from_groups,
    _build_evidence_pack,
    _load_ai_signal_lexicon,
    _row_has_ai_signal,
)


TMP_DIR = REPO_ROOT / "outputs" / "_tmp_ai_lexicon_validation"
TMP_DIR.mkdir(parents=True, exist_ok=True)


@contextmanager
def _settings_patch(name: str, value: Any):
    old = getattr(settings, name)
    setattr(settings, name, value)
    try:
        yield
    finally:
        setattr(settings, name, old)


def _invalidate_ai_lexicon_cache() -> None:
    _AI_SIGNAL_LEXICON_CACHE.update(
        {
            "loaded": False,
            "path": "",
            "mtime": None,
        }
    )


def _write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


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
    out = {
        "name": name,
        "ok": ok,
        "elapsed_sec": elapsed,
        "error": err,
        "detail": detail,
    }
    return out


def case_lexicon_integrity() -> Dict[str, Any]:
    _invalidate_ai_lexicon_cache()
    lex = _load_ai_signal_lexicon()
    src = str(lex.get("source", ""))
    path = str(lex.get("path", ""))
    patterns = lex.get("patterns", [])
    hints = lex.get("group_marker_hints", [])
    errors = lex.get("errors", [])
    ok = (
        src in {"file", "defaults"}
        and len(patterns) >= 30
        and len(hints) >= 30
        and any("大语言模型" in str(h) for h in hints)
        and any("chatgpt" in str(h).lower() for h in hints)
    )
    return {
        "ok": ok,
        "source": src,
        "path": path,
        "pattern_count": len(patterns),
        "hint_count": len(hints),
        "errors": errors,
    }


def case_positive_detection() -> Dict[str, Any]:
    groups = [["mental health"], ["trial"]]
    samples: List[Tuple[str, bool]] = [
        ("ChatGPT-assisted CBT for depression: randomized trial", True),
        ("A large language model for psychotherapy triage", True),
        ("Generative AI chatbot intervention in anxiety", True),
        ("Retrieval-augmented generation agent for counseling", True),
        ("基于大语言模型的心理咨询分诊系统", True),
        ("生成式人工智能聊天机器人干预焦虑", True),
        ("检索增强生成智能体用于心理支持", True),
        ("机器学习模型用于抑郁风险预测", True),
    ]
    rows = []
    correct = 0
    for title, expected in samples:
        got = _row_has_ai_signal({"title": title}, groups)
        rows.append({"title": title, "expected": expected, "got": got})
        if got == expected:
            correct += 1
    return {
        "ok": correct == len(samples),
        "total": len(samples),
        "correct": correct,
        "rows": rows,
    }


def case_negative_detection() -> Dict[str, Any]:
    groups = [["depression"], ["randomized trial"]]
    samples: List[Tuple[str, bool]] = [
        ("Mindfulness-based stress reduction for college anxiety", False),
        ("Cognitive behavioral therapy for adolescent depression", False),
        ("Pain management in chronic insomnia patients", False),
        ("Family intervention and school climate outcomes", False),
        ("Neurofeedback for PTSD symptoms in veterans", False),
        ("青少年抑郁认知行为治疗随机对照试验", False),
        ("正念减压对大学生焦虑的影响", False),
    ]
    rows = []
    correct = 0
    for title, expected in samples:
        got = _row_has_ai_signal({"title": title}, groups)
        rows.append({"title": title, "expected": expected, "got": got})
        if got == expected:
            correct += 1
    return {
        "ok": correct == len(samples),
        "total": len(samples),
        "correct": correct,
        "rows": rows,
    }


def case_group_marker_trigger() -> Dict[str, Any]:
    tmp = TMP_DIR / "lexicon_marker_only.json"
    payload = {
        "regex_patterns": [r"DO_NOT_MATCH_ANYTHING_123456"],
        "group_marker_hints": ["psybot", "智能陪伴体"],
    }
    _write_json(tmp, payload)

    _invalidate_ai_lexicon_cache()
    with _settings_patch("ai_signal_lexicon_path", str(tmp)):
        yes = _row_has_ai_signal(
            {"title": "PsyBot-assisted counseling trial in depression"},
            [["psybot"], ["depression"]],
        )
        no = _row_has_ai_signal(
            {"title": "Counseling trial in depression"},
            [["psybot"], ["depression"]],
        )
        cn_yes = _row_has_ai_signal(
            {"title": "基于智能陪伴体的心理支持干预"},
            [["智能陪伴体"], ["心理支持"]],
        )
    _invalidate_ai_lexicon_cache()
    return {
        "ok": bool(yes and (not no) and cn_yes),
        "yes": yes,
        "no": no,
        "cn_yes": cn_yes,
    }


def case_mtime_reload() -> Dict[str, Any]:
    tmp = TMP_DIR / "lexicon_mtime_reload.json"
    payload1 = {
        "regex_patterns": [r"quantumcortexai"],
        "group_marker_hints": ["quantumcortexai"],
    }
    payload2 = {
        "regex_patterns": [r"neurobotx"],
        "group_marker_hints": ["neurobotx"],
    }
    _write_json(tmp, payload1)

    _invalidate_ai_lexicon_cache()
    with _settings_patch("ai_signal_lexicon_path", str(tmp)):
        first = _row_has_ai_signal({"title": "QuantumCortexAI mental health assistant"}, [["trial"]])
        # Ensure mtime changes on all filesystems.
        time.sleep(0.05)
        _write_json(tmp, payload2)
        second_old = _row_has_ai_signal({"title": "QuantumCortexAI mental health assistant"}, [["trial"]])
        second_new = _row_has_ai_signal({"title": "NeuroBotX mental health assistant"}, [["trial"]])
    _invalidate_ai_lexicon_cache()
    return {
        "ok": bool(first and (not second_old) and second_new),
        "first_match": first,
        "second_old_match": second_old,
        "second_new_match": second_new,
    }


def case_invalid_regex_resilience() -> Dict[str, Any]:
    tmp = TMP_DIR / "lexicon_invalid_regex.json"
    payload = {
        "regex_patterns": ["[", r"\bchatgpt\b"],
        "group_marker_hints": ["chatgpt"],
    }
    _write_json(tmp, payload)

    _invalidate_ai_lexicon_cache()
    with _settings_patch("ai_signal_lexicon_path", str(tmp)):
        lex = _load_ai_signal_lexicon()
        got = _row_has_ai_signal({"title": "ChatGPT-based counselor assistant"}, [["trial"]])
        errs = list(lex.get("errors", []) if isinstance(lex, dict) else [])
    _invalidate_ai_lexicon_cache()
    return {
        "ok": bool(got and len(errs) >= 1),
        "match_chatgpt": got,
        "error_count": len(errs),
        "errors": errs[:3],
    }


def _write_rows_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["title", "year", "journal", "match_groups", "source_count", "pmid", "doi", "url"]
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in fields})


def case_gate_integration() -> Dict[str, Any]:
    rows = [
        {
            "title": "ChatGPT-based anxiety intervention randomized controlled trial",
            "year": "2024",
            "journal": "Journal A",
            "match_groups": 3,
            "source_count": 2,
            "pmid": "",
            "doi": "10.0000/ai1",
            "url": "https://example.org/ai1",
        },
        {
            "title": "Mindfulness anxiety intervention randomized controlled trial",
            "year": "2023",
            "journal": "Journal B",
            "match_groups": 3,
            "source_count": 2,
            "pmid": "",
            "doi": "10.0000/nonai1",
            "url": "https://example.org/nonai1",
        },
    ]
    strict_csv = TMP_DIR / "gate_strict.csv"
    dedup_csv = TMP_DIR / "gate_dedup.csv"
    _write_rows_csv(strict_csv, rows)
    _write_rows_csv(dedup_csv, rows)

    mode = get_mode_spec("lite")
    pack_gate = _build_evidence_pack(
        strict_csv_path=str(strict_csv),
        dedup_csv_path=str(dedup_csv),
        groups=[["chatgpt"], ["anxiety"], ["randomized controlled trial"]],
        mode_spec=mode,
        context_text="",
        from_year_ref=2015,
        llm_triage_max_rows=0,
        enforce_ai_hard_gate=True,
        enable_ai_sort_boost=False,
        enable_journal_prior=False,
        enable_final_rank_blend=False,
    )
    pack_nogate = _build_evidence_pack(
        strict_csv_path=str(strict_csv),
        dedup_csv_path=str(dedup_csv),
        groups=[["chatgpt"], ["anxiety"], ["randomized controlled trial"]],
        mode_spec=mode,
        context_text="",
        from_year_ref=2015,
        llm_triage_max_rows=0,
        enforce_ai_hard_gate=False,
        enable_ai_sort_boost=False,
        enable_journal_prior=False,
        enable_final_rank_blend=False,
    )

    rows_gate = list(pack_gate.get("scored_rows", [])) if isinstance(pack_gate, dict) else []
    rows_no = list(pack_nogate.get("scored_rows", [])) if isinstance(pack_nogate, dict) else []
    blocked_gate = int(((pack_gate.get("summary") or {}).get("ai_gate_blocked_rows", 0) if isinstance(pack_gate, dict) else 0) or 0)
    blocked_no = int(((pack_nogate.get("summary") or {}).get("ai_gate_blocked_rows", 0) if isinstance(pack_nogate, dict) else 0) or 0)

    non_ai_gate = next((r for r in rows_gate if "Mindfulness" in str(r.get("title", ""))), {})
    non_ai_no = next((r for r in rows_no if "Mindfulness" in str(r.get("title", ""))), {})

    ok = (
        bool(pack_gate.get("ok"))
        and bool(pack_nogate.get("ok"))
        and blocked_gate >= 1
        and blocked_no == 0
        and int(non_ai_gate.get("ai_gate_blocked", 0) or 0) == 1
        and str(non_ai_gate.get("verdict", "")).strip() == "background_only"
        and int(non_ai_no.get("ai_gate_blocked", 0) or 0) == 0
    )
    return {
        "ok": ok,
        "with_gate_blocked_rows": blocked_gate,
        "without_gate_blocked_rows": blocked_no,
        "with_gate_non_ai_verdict": str(non_ai_gate.get("verdict", "")),
        "without_gate_non_ai_verdict": str(non_ai_no.get("verdict", "")),
        "with_gate_non_ai_priority": str(non_ai_gate.get("priority", "")),
        "without_gate_non_ai_priority": str(non_ai_no.get("priority", "")),
    }


def case_marker_list_precision() -> Dict[str, Any]:
    groups = [
        ["mindfulness", "depression"],
        ["school intervention"],
        ["smartphone app"],
    ]
    markers = _ai_term_markers_from_groups(groups)
    ok = len(markers) == 0
    return {
        "ok": ok,
        "marker_count": len(markers),
        "markers": markers,
    }


def _make_markdown_report(results: List[Dict[str, Any]], out_path: Path) -> None:
    total = len(results)
    passed = sum(1 for r in results if r.get("ok"))
    failed = total - passed
    lines: List[str] = []
    lines.append("# AI Signal Lexicon Validation")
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
        detail = r.get("detail", {})
        lines.append("```json")
        lines.append(json.dumps(detail, ensure_ascii=False, indent=2))
        lines.append("```")
        lines.append("")
    out_path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def main() -> int:
    cases: List[Tuple[str, Callable[[], Dict[str, Any]]]] = [
        ("lexicon_integrity", case_lexicon_integrity),
        ("positive_detection", case_positive_detection),
        ("negative_detection", case_negative_detection),
        ("group_marker_trigger", case_group_marker_trigger),
        ("mtime_reload", case_mtime_reload),
        ("invalid_regex_resilience", case_invalid_regex_resilience),
        ("marker_list_precision", case_marker_list_precision),
        ("gate_integration", case_gate_integration),
    ]
    results: List[Dict[str, Any]] = []
    for name, fn in cases:
        r = _run_case(name, fn)
        results.append(r)
        print(json.dumps({"case": name, "ok": r.get("ok"), "elapsed_sec": r.get("elapsed_sec")}, ensure_ascii=False))

    ts = time.strftime("%Y%m%d_%H%M%S")
    out_json = REPO_ROOT / "outputs" / f"ai_signal_lexicon_validation_{ts}.json"
    out_md = REPO_ROOT / "outputs" / f"ai_signal_lexicon_validation_{ts}.md"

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

