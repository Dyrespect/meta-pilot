#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.config import settings
from app.tools import deep_probe_topic_v2, deep_probe_topic_v3_experimental


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _candidate_band_score(n: int, lo: int = 30, hi: int = 80) -> float:
    if lo <= n <= hi:
        return 1.0
    if n < lo:
        return _clamp(float(n) / float(max(1, lo)), 0.0, 1.0)
    # n > hi
    over = float(n - hi)
    return _clamp(1.0 - over / 80.0, 0.0, 1.0)


def _collect_metrics(run: Dict[str, Any], elapsed_sec: float, name: str, tuning: Dict[str, Any]) -> Dict[str, Any]:
    ev = (run.get("evidence_pack_summary") or {}) if isinstance(run, dict) else {}
    llm = (ev.get("llm_triage") or {}) if isinstance(ev, dict) else {}
    sem = (ev.get("semantic_retrieval") or {}) if isinstance(ev, dict) else {}
    preview = list(run.get("priority_preview") or []) if isinstance(run, dict) else []
    top20 = preview[:20]
    top20_n = len(top20)
    top20_ai = sum(1 for r in top20 if int(r.get("ai_signal", 0) or 0) > 0)
    top20_include = sum(1 for r in top20 if str(r.get("verdict", "")).strip() == "include_candidate")
    ai_ratio = (float(top20_ai) / float(top20_n)) if top20_n else 0.0
    include_ratio = (float(top20_include) / float(top20_n)) if top20_n else 0.0
    cand_n = int(ev.get("candidate_unique_rows", 0) or 0)
    mapped_n = int(ev.get("journal_mapped_rows", 0) or 0)
    mapped_ratio = (float(mapped_n) / float(max(1, cand_n))) if cand_n else 0.0
    llm_triaged = int(llm.get("triaged", 0) or 0)
    llm_required = int(llm.get("required", 0) or 0)
    llm_completion = (float(llm_triaged) / float(max(1, llm_required))) if llm_required else 1.0
    band_score = _candidate_band_score(cand_n, lo=30, hi=80)

    quality = (
        0.30 * ai_ratio
        + 0.25 * include_ratio
        + 0.15 * mapped_ratio
        + 0.20 * llm_completion
        + 0.10 * band_score
    )
    speed_penalty = 0.08 * (float(elapsed_sec) / 60.0)
    overall = quality - speed_penalty

    return {
        "name": name,
        "elapsed_sec": round(float(elapsed_sec), 3),
        "decision": str(((run.get("decision") or {}).get("label", ""))),
        "report_path": str(run.get("report_path", "")),
        "priority_csv": str((run.get("evidence_files") or {}).get("priority_csv", "")),
        "priority_md": str((run.get("evidence_files") or {}).get("priority_md", "")),
        "tuning_input": tuning,
        "tuning_applied": run.get("tuning_applied", {}),
        "pool_source": str(ev.get("pool_source", "")),
        "pool_rows": int(ev.get("pool_rows", 0) or 0),
        "candidate_unique_rows": cand_n,
        "ai_signal_rows": int(ev.get("ai_signal_rows", 0) or 0),
        "ai_gate_blocked_rows": int(ev.get("ai_gate_blocked_rows", 0) or 0),
        "journal_mapped_rows": mapped_n,
        "top20_ai_ratio": round(ai_ratio, 4),
        "top20_include_ratio": round(include_ratio, 4),
        "llm_triaged": llm_triaged,
        "llm_required": llm_required,
        "llm_completion": round(llm_completion, 4),
        "semantic_rerank_candidates": int(sem.get("rerank_candidates", 0) or 0),
        "semantic_rerank_top_n": int(sem.get("rerank_top_n", 0) or 0),
        "quality_score": round(float(quality), 4),
        "speed_penalty": round(float(speed_penalty), 4),
        "overall_score": round(float(overall), 4),
        "top5_titles": [str(r.get("title", "")).strip() for r in preview[:5]],
    }


def _run_v2_reference(topic: str, from_year: int, top_n: int, retries: int, tag: str) -> Dict[str, Any]:
    t0 = time.perf_counter()
    run = deep_probe_topic_v2(
        topic_text=topic,
        from_year=from_year,
        top_n=top_n,
        analysis_mode="standard",
        tag=tag,
        max_sync_quality_retries=retries,
        allow_pending_result=True,
        tuning={
            "enforce_ai_hard_gate": False,
            "enable_ai_sort_boost": False,
            "enable_journal_prior": False,
            "enable_final_rank_blend": False,
        },
    )
    return _collect_metrics(run, time.perf_counter() - t0, "v2_reference", {})


def _run_v3_case(topic: str, from_year: int, top_n: int, retries: int, case: Dict[str, Any], tag: str) -> Dict[str, Any]:
    t0 = time.perf_counter()
    tuning = dict(case.get("tuning", {}))
    run = deep_probe_topic_v3_experimental(
        topic_text=topic,
        from_year=from_year,
        top_n=top_n,
        analysis_mode="standard",
        tag=tag,
        max_sync_quality_retries=retries,
        allow_pending_result=True,
        tuning=tuning,
    )
    return _collect_metrics(run, time.perf_counter() - t0, str(case.get("name", "case")), tuning)


def _write_report(out_path: Path, payload: Dict[str, Any]) -> None:
    runs = list(payload.get("runs", []))
    lines: List[str] = []
    lines.append("# Auto Tune Standard")
    lines.append("")
    lines.append(f"- created_at: {payload.get('created_at', '')}")
    lines.append(f"- topic: {payload.get('topic', '')}")
    lines.append(f"- from_year: {payload.get('from_year', '')}")
    lines.append(f"- top_n: {payload.get('top_n', '')}")
    lines.append("")
    lines.append("## Ranking Rule")
    lines.append("- `overall_score = quality_score - speed_penalty`")
    lines.append("- `quality_score = 0.30*top20_ai_ratio + 0.25*top20_include_ratio + 0.15*mapped_ratio + 0.20*llm_completion + 0.10*candidate_band_score`")
    lines.append("- `speed_penalty = 0.08*(elapsed_min)`")
    lines.append("")
    lines.append("## Runs")
    lines.append("")
    lines.append("| run | overall | quality | elapsed(s) | pool | candidate | top20_ai | top20_include | mapped | llm triage | decision |")
    lines.append("| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | --- | --- |")
    for r in runs:
        lines.append(
            f"| {r.get('name','')} | {r.get('overall_score',0)} | {r.get('quality_score',0)} | {r.get('elapsed_sec',0)} | {r.get('pool_source','')}({r.get('pool_rows',0)}) | {r.get('candidate_unique_rows',0)} | {r.get('top20_ai_ratio',0)} | {r.get('top20_include_ratio',0)} | {r.get('journal_mapped_rows',0)} | {r.get('llm_triaged',0)}/{r.get('llm_required',0)} | {r.get('decision','')} |"
        )
    lines.append("")
    best = payload.get("best_run", {})
    if isinstance(best, dict) and best:
        lines.append("## Recommended")
        lines.append(f"- run: `{best.get('name', '')}`")
        lines.append(f"- overall_score: `{best.get('overall_score', 0)}`")
        lines.append(f"- tuning: `{json.dumps(best.get('tuning_input', {}), ensure_ascii=False)}`")
        lines.append(f"- report_path: `{best.get('report_path', '')}`")
        lines.append(f"- priority_csv: `{best.get('priority_csv', '')}`")
        lines.append("")
    out_path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Auto tune v3 standard retrieval with multiple parameter sets.")
    parser.add_argument("--topic", default="AI心理咨询+焦虑+随机对照试验")
    parser.add_argument("--from-year", type=int, default=2015)
    parser.add_argument("--top-n", type=int, default=35)
    parser.add_argument("--retries", type=int, default=1)
    parser.add_argument("--run-v2-reference", action="store_true")
    args = parser.parse_args()

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_json = Path("outputs") / f"auto_tune_standard_{ts}.json"
    out_md = Path("outputs") / f"auto_tune_standard_{ts}.md"
    out_json.parent.mkdir(parents=True, exist_ok=True)

    orig_sem = settings.feature_semantic_retrieval_enabled
    orig_v3 = settings.feature_experimental_pipeline_enabled
    settings.feature_semantic_retrieval_enabled = True
    settings.feature_experimental_pipeline_enabled = True

    cases: List[Dict[str, Any]] = [
        {
            "name": "v3_std_default_blend",
            "tuning": {
                "enforce_ai_hard_gate": True,
                "enable_ai_sort_boost": True,
                "enable_journal_prior": True,
                "candidate_pool_min_rows": 30,
                "enable_final_rank_blend": True,
                "final_rank_semantic_weight": 0.52,
                "final_rank_priority_weight": 0.20,
                "final_rank_ai_weight": 0.14,
                "final_rank_journal_weight": 0.08,
                "final_rank_recency_weight": 0.06,
            },
        },
        {
            "name": "v3_std_pool40_balanced",
            "tuning": {
                "enforce_ai_hard_gate": True,
                "enable_ai_sort_boost": True,
                "enable_journal_prior": True,
                "candidate_pool_min_rows": 40,
                "fallback_min_match_groups": 2,
                "enable_final_rank_blend": True,
                "final_rank_semantic_weight": 0.50,
                "final_rank_priority_weight": 0.20,
                "final_rank_ai_weight": 0.14,
                "final_rank_journal_weight": 0.10,
                "final_rank_recency_weight": 0.06,
            },
        },
        {
            "name": "v3_std_pool30_journal_plus",
            "tuning": {
                "enforce_ai_hard_gate": True,
                "enable_ai_sort_boost": True,
                "enable_journal_prior": True,
                "candidate_pool_min_rows": 30,
                "enable_final_rank_blend": True,
                "final_rank_semantic_weight": 0.45,
                "final_rank_priority_weight": 0.20,
                "final_rank_ai_weight": 0.13,
                "final_rank_journal_weight": 0.14,
                "final_rank_recency_weight": 0.08,
            },
        },
        {
            "name": "v3_std_pool30_no_journal",
            "tuning": {
                "enforce_ai_hard_gate": True,
                "enable_ai_sort_boost": True,
                "enable_journal_prior": False,
                "candidate_pool_min_rows": 30,
                "enable_final_rank_blend": True,
                "final_rank_semantic_weight": 0.62,
                "final_rank_priority_weight": 0.22,
                "final_rank_ai_weight": 0.16,
                "final_rank_journal_weight": 0.00,
                "final_rank_recency_weight": 0.00,
            },
        },
        {
            "name": "v3_std_pool40_recency_plus",
            "tuning": {
                "enforce_ai_hard_gate": True,
                "enable_ai_sort_boost": True,
                "enable_journal_prior": True,
                "candidate_pool_min_rows": 40,
                "fallback_min_match_groups": 2,
                "enable_final_rank_blend": True,
                "final_rank_semantic_weight": 0.46,
                "final_rank_priority_weight": 0.20,
                "final_rank_ai_weight": 0.12,
                "final_rank_journal_weight": 0.10,
                "final_rank_recency_weight": 0.12,
            },
        },
    ]

    runs: List[Dict[str, Any]] = []
    try:
        if args.run_v2_reference:
            runs.append(
                _run_v2_reference(
                    topic=args.topic,
                    from_year=int(args.from_year),
                    top_n=int(args.top_n),
                    retries=max(0, int(args.retries)),
                    tag=f"auto_tune_std_v2_{ts}",
                )
            )
        for idx, case in enumerate(cases, 1):
            runs.append(
                _run_v3_case(
                    topic=args.topic,
                    from_year=int(args.from_year),
                    top_n=int(args.top_n),
                    retries=max(0, int(args.retries)),
                    case=case,
                    tag=f"auto_tune_std_{idx}_{ts}",
                )
            )
    finally:
        settings.feature_semantic_retrieval_enabled = orig_sem
        settings.feature_experimental_pipeline_enabled = orig_v3

    runs.sort(key=lambda x: float(x.get("overall_score", -999.0)), reverse=True)
    best = runs[0] if runs else {}

    payload = {
        "created_at": datetime.now().isoformat(),
        "topic": args.topic,
        "from_year": int(args.from_year),
        "top_n": int(args.top_n),
        "retries": int(args.retries),
        "runs": runs,
        "best_run": best,
    }
    out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    _write_report(out_md, payload)

    print(
        json.dumps(
            {
                "ok": True,
                "out_json": str(out_json),
                "out_md": str(out_md),
                "best_run": {
                    "name": best.get("name", ""),
                    "overall_score": best.get("overall_score", 0),
                    "elapsed_sec": best.get("elapsed_sec", 0),
                    "report_path": best.get("report_path", ""),
                    "priority_csv": best.get("priority_csv", ""),
                    "tuning_input": best.get("tuning_input", {}),
                },
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
