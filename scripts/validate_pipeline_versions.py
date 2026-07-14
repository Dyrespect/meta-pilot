#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict


REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.config import settings
from app.tools import deep_probe_topic_v2, deep_probe_topic_v3_experimental, deep_probe_topic_v4_experimental


def _print_json(data: Dict[str, Any]) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate v2/v3/v4 pipeline routing and optional smoke run."
    )
    parser.add_argument("--topic", default="AI心理咨询+焦虑+随机对照试验")
    parser.add_argument("--from-year", type=int, default=2015)
    parser.add_argument("--top-n", type=int, default=40)
    parser.add_argument("--analysis-mode", default="lite")
    parser.add_argument("--smoke-run", action="store_true")
    args = parser.parse_args()

    header = {
        "feature_experimental_pipeline_enabled": settings.feature_experimental_pipeline_enabled,
        "feature_open_llm_expansion_enabled": settings.feature_open_llm_expansion_enabled,
        "default_pipeline_version": settings.default_pipeline_version,
        "default_top_n": settings.default_top_n,
    }
    _print_json({"ok": True, "stage": "config", "data": header})

    if not args.smoke_run:
        _print_json(
            {
                "ok": True,
                "stage": "hint",
                "message": "Use --smoke-run to run network probe for v2 and optional v3/v4.",
            }
        )
        return 0

    v2 = deep_probe_topic_v2(
        topic_text=args.topic,
        from_year=args.from_year,
        top_n=args.top_n,
        analysis_mode=args.analysis_mode,
        tag="validate_v2",
        max_sync_quality_retries=0,
        allow_pending_result=True,
    )
    _print_json(
        {
            "ok": bool(v2.get("ok")),
            "stage": "v2_smoke",
            "pipeline_version": v2.get("pipeline_version", "v2"),
            "decision": ((v2.get("decision") or {}).get("label", "")),
            "report_path": v2.get("report_path", ""),
        }
    )

    if settings.feature_experimental_pipeline_enabled:
        v3 = deep_probe_topic_v3_experimental(
            topic_text=args.topic,
            from_year=args.from_year,
            top_n=args.top_n,
            analysis_mode=args.analysis_mode,
            tag="validate_v3",
            max_sync_quality_retries=0,
            allow_pending_result=True,
        )
        _print_json(
            {
                "ok": bool(v3.get("ok")),
                "stage": "v3_smoke",
                "pipeline_version": v3.get("pipeline_version", ""),
                "decision": ((v3.get("decision") or {}).get("label", "")),
                "report_path": v3.get("report_path", ""),
                "expansion": v3.get("expansion", {}),
            }
        )
        v4 = deep_probe_topic_v4_experimental(
            topic_text=args.topic,
            from_year=args.from_year,
            top_n=args.top_n,
            analysis_mode=args.analysis_mode,
            tag="validate_v4",
            max_sync_quality_retries=0,
            allow_pending_result=True,
        )
        _print_json(
            {
                "ok": bool(v4.get("ok")),
                "stage": "v4_smoke",
                "pipeline_version": v4.get("pipeline_version", ""),
                "decision": ((v4.get("decision") or {}).get("label", "")),
                "report_path": v4.get("report_path", ""),
                "v4_verdict_rerank_enabled": bool(v4.get("v4_verdict_rerank_enabled", False)),
            }
        )
    else:
        _print_json(
            {
                "ok": True,
                "stage": "v3_v4_smoke_skipped",
                "message": "FEATURE_EXPERIMENTAL_PIPELINE_ENABLED=false",
            }
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
