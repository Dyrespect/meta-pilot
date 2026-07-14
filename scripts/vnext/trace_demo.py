from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app_vnext.main import app


def main() -> int:
    parser = argparse.ArgumentParser(description="Demo chat_stream trace events for app_vnext")
    parser.add_argument("--message", type=str, default="校园霸凌 旁观者效应 小学生 干预")
    parser.add_argument("--action", type=str, default="rerun", choices=["discuss", "rerun"])
    parser.add_argument("--analysis-mode", type=str, default="lite", choices=["lite", "standard", "deep"])
    parser.add_argument("--from-year", type=int, default=2021)
    parser.add_argument("--top-n", type=int, default=35)
    args = parser.parse_args()

    client = TestClient(app)
    session = client.post("/api/sessions/new", json={"title": "trace-demo"}).json()
    session_id = ((session.get("session") or {}).get("session_id")) or ""
    if not session_id:
        raise RuntimeError("failed to create session")

    payload: Dict[str, Any] = {
        "session_id": session_id,
        "message": args.message,
        "action": args.action,
        "analysis_mode": args.analysis_mode,
        "from_year": args.from_year,
        "top_n": args.top_n,
        "pipeline_version": "v2",
        "debug_trace": True,
        "use_context": True,
    }

    try:
        with client.stream("POST", "/api/chat_stream", json=payload) as resp:
            print("status:", resp.status_code)
            for line in resp.iter_lines():
                if not line:
                    continue
                event = json.loads(line)
                et = event.get("type")
                if et in {"trace", "stage", "error"}:
                    print(json.dumps(event, ensure_ascii=False))
                if et == "final":
                    print("final:")
                    print(json.dumps({"type": "final", "result": event.get("result", {})}, ensure_ascii=False))
                    break
    finally:
        client.delete(f"/api/sessions/{session_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
