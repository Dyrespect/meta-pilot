from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Tuple

import requests

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
os.chdir(REPO_ROOT)


@dataclass
class MonitorStats:
    health_checks: int = 0
    health_failures: int = 0
    stream_runs: int = 0
    stream_failures: int = 0
    stage_events: int = 0
    final_events: int = 0
    errors: List[str] = field(default_factory=list)
    durations_sec: List[float] = field(default_factory=list)

    def summary(self) -> Dict[str, Any]:
        duration_avg = 0.0
        if self.durations_sec:
            duration_avg = sum(self.durations_sec) / len(self.durations_sec)
        return {
            "health_checks": self.health_checks,
            "health_failures": self.health_failures,
            "stream_runs": self.stream_runs,
            "stream_failures": self.stream_failures,
            "stage_events": self.stage_events,
            "final_events": self.final_events,
            "duration_avg_sec": round(duration_avg, 2),
            "duration_max_sec": round(max(self.durations_sec), 2) if self.durations_sec else 0.0,
            "errors": self.errors[-20:],
        }


def _wait_server_ready(base_url: str, timeout_sec: int = 60) -> None:
    deadline = time.time() + timeout_sec
    last_error = ""
    while time.time() < deadline:
        try:
            resp = requests.get(f"{base_url}/api/health", timeout=5)
            if resp.status_code == 200:
                return
            last_error = f"status={resp.status_code}"
        except Exception as exc:
            last_error = str(exc)
        time.sleep(1)
    raise RuntimeError(f"server not ready within {timeout_sec}s: {last_error}")


def _start_server(port: int, log_path: Path) -> subprocess.Popen[str]:
    env = os.environ.copy()
    cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        "app_vnext.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
    ]
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_file = log_path.open("w", encoding="utf-8")
    proc = subprocess.Popen(  # noqa: S603
        cmd,
        stdout=log_file,
        stderr=subprocess.STDOUT,
        text=True,
        env=env,
    )
    return proc


def _stop_server(proc: subprocess.Popen[str]) -> None:
    if proc.poll() is not None:
        return
    proc.send_signal(signal.SIGTERM)
    try:
        proc.wait(timeout=15)
    except Exception:
        proc.kill()
        proc.wait(timeout=5)


def _require_ok(resp: requests.Response, label: str) -> Dict[str, Any]:
    if resp.status_code != 200:
        raise RuntimeError(f"{label} failed: status={resp.status_code}, body={resp.text[:500]}")
    body = resp.json()
    if not isinstance(body, dict):
        raise RuntimeError(f"{label} failed: non-json body")
    if body.get("ok") is False:
        raise RuntimeError(f"{label} failed: {body}")
    return body


def _stream_chat(
    base_url: str,
    payload: Dict[str, Any],
    stats: MonitorStats,
    timeout_sec: int = 600,
) -> Tuple[Dict[str, Any], List[Dict[str, Any]], float]:
    started = time.time()
    stats.stream_runs += 1
    events: List[Dict[str, Any]] = []
    final_event: Dict[str, Any] = {}
    with requests.post(
        f"{base_url}/api/chat_stream",
        json=payload,
        timeout=timeout_sec,
        stream=True,
    ) as resp:
        if resp.status_code != 200:
            stats.stream_failures += 1
            raise RuntimeError(f"chat_stream status={resp.status_code}, body={resp.text[:400]}")
        for raw in resp.iter_lines(decode_unicode=True):
            if not raw:
                continue
            event = json.loads(raw)
            events.append(event)
            et = str(event.get("type", ""))
            if et == "stage":
                stats.stage_events += 1
            elif et == "final":
                stats.final_events += 1
                final_event = event
                break
            elif et == "error":
                stats.stream_failures += 1
                msg = str(event.get("message", "unknown error"))
                stats.errors.append(msg)
                raise RuntimeError(f"chat_stream error event: {msg}")

    elapsed = time.time() - started
    stats.durations_sec.append(elapsed)
    if not final_event:
        stats.stream_failures += 1
        raise RuntimeError("chat_stream missing final event")
    return final_event, events, elapsed


def _health_monitor(
    base_url: str,
    stats: MonitorStats,
    stop_event: threading.Event,
    interval_sec: float = 3.0,
) -> None:
    while not stop_event.is_set():
        try:
            resp = requests.get(f"{base_url}/api/health", timeout=4)
            stats.health_checks += 1
            if resp.status_code != 200:
                stats.health_failures += 1
                stats.errors.append(f"health status={resp.status_code}")
        except Exception as exc:
            stats.health_failures += 1
            stats.errors.append(f"health exc={exc}")
        stop_event.wait(interval_sec)


def run_formal_test(
    *,
    port: int,
    loops: int,
    rerun_top_n: int,
    from_year: int,
) -> Dict[str, Any]:
    base_url = f"http://127.0.0.1:{port}"
    stats = MonitorStats()
    log_path = Path("outputs") / "_monitor" / f"vnext_formal_{int(time.time())}.log"
    proc = _start_server(port, log_path)
    stop_event = threading.Event()
    monitor_thread = threading.Thread(
        target=_health_monitor,
        args=(base_url, stats, stop_event),
        daemon=True,
    )

    try:
        _wait_server_ready(base_url, timeout_sec=90)
        monitor_thread.start()

        health = _require_ok(requests.get(f"{base_url}/api/health", timeout=8), "health")
        required_keys = [
            "execution_engine",
            "langgraph_available",
            "feature_file_upload_enabled",
            "default_pipeline_version",
            "max_upload_mb",
        ]
        for key in required_keys:
            if key not in health:
                raise RuntimeError(f"health missing key: {key}")

        for idx in range(loops):
            title = f"formal-{idx+1}"
            session_resp = _require_ok(
                requests.post(f"{base_url}/api/sessions/new", json={"title": title}, timeout=8),
                "create_session",
            )
            session_id = str(((session_resp.get("session") or {}).get("session_id")) or "").strip()
            if not session_id:
                raise RuntimeError("create_session missing session_id")

            file_content = f"formal monitor loop {idx+1}\n".encode("utf-8")
            files = {"file": ("notes.txt", file_content, "text/plain")}
            data = {"session_id": session_id, "enable_image_understanding": "false"}
            upload_resp = requests.post(f"{base_url}/api/upload", files=files, data=data, timeout=15)
            _require_ok(upload_resp, "upload")

            discuss_payload = {
                "session_id": session_id,
                "message": f"第 {idx+1} 轮：先讨论并给出检索建议",
                "action": "discuss",
                "include_uploaded_context": True,
            }
            discuss_final, _, discuss_sec = _stream_chat(base_url, discuss_payload, stats, timeout_sec=120)
            if (discuss_final.get("result") or {}).get("mode") != "discussion":
                raise RuntimeError(f"discussion mode mismatch: {discuss_final}")

            rerun_payload = {
                "session_id": session_id,
                "message": f"第 {idx+1} 轮：校园霸凌 旁观者效应 小学生",
                "action": "rerun",
                "analysis_mode": "lite",
                "from_year": from_year,
                "top_n": rerun_top_n,
                "use_context": True,
                "pipeline_version": "v2",
            }
            rerun_final, _, rerun_sec = _stream_chat(base_url, rerun_payload, stats, timeout_sec=900)
            rerun_result = rerun_final.get("result") or {}
            if rerun_result.get("mode") != "rerun":
                raise RuntimeError(f"rerun mode mismatch: {rerun_final}")
            if not str(rerun_final.get("reply", "")).strip():
                raise RuntimeError("rerun final reply is empty")

            session_detail = _require_ok(
                requests.get(f"{base_url}/api/sessions/{session_id}", timeout=12),
                "get_session",
            )
            msg_count = len(session_detail.get("messages", []) or [])
            if msg_count < 2:
                raise RuntimeError(f"session message_count too small: {msg_count}")

            delete_resp = _require_ok(
                requests.delete(f"{base_url}/api/sessions/{session_id}", timeout=10),
                "delete_session",
            )
            if not delete_resp.get("deleted_session_id"):
                raise RuntimeError("delete_session missing deleted_session_id")

            print(
                f"[loop {idx+1}/{loops}] discuss={discuss_sec:.1f}s rerun={rerun_sec:.1f}s "
                f"processing={bool(rerun_result.get('processing'))}"
            )

        probe_payload = {
            "topic_groups": [
                ["school bullying", "bullying"],
                ["bystander", "peer"],
                ["children", "primary school"],
            ],
            "from_year": from_year,
            "top_n": rerun_top_n,
            "tag": "formal_monitor_probe",
        }
        probe_resp = _require_ok(
            requests.post(f"{base_url}/api/probe", json=probe_payload, timeout=900),
            "probe",
        )
        if not isinstance(probe_resp.get("metrics"), dict):
            raise RuntimeError("probe metrics missing")

        return {
            "ok": True,
            "base_url": base_url,
            "log_path": str(log_path),
            "stats": stats.summary(),
            "probe_decision": ((probe_resp.get("metrics") or {}).get("decision_hint") or ""),
        }
    finally:
        stop_event.set()
        if monitor_thread.is_alive():
            monitor_thread.join(timeout=2)
        _stop_server(proc)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Formal E2E monitor test for app_vnext")
    parser.add_argument("--port", type=int, default=8011)
    parser.add_argument("--loops", type=int, default=2)
    parser.add_argument("--rerun-top-n", type=int, default=40)
    parser.add_argument("--from-year", type=int, default=2020)
    parser.add_argument("--out-json", type=str, default="")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        result = run_formal_test(
            port=int(args.port),
            loops=max(1, int(args.loops)),
            rerun_top_n=max(20, int(args.rerun_top_n)),
            from_year=max(1900, int(args.from_year)),
        )
    except Exception as exc:
        failure = {"ok": False, "error": str(exc)}
        print(json.dumps(failure, ensure_ascii=False, indent=2))
        if args.out_json:
            out = Path(args.out_json)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(failure, ensure_ascii=False, indent=2), encoding="utf-8")
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.out_json:
        out = Path(args.out_json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
