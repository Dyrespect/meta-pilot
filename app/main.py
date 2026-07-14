from __future__ import annotations

import csv
import json
import queue
import re
import shutil
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .agent import MetaFeasibilityAgent
from .config import settings
from .modes import MODE_REGISTRY
from .tools import (
    deep_probe_topic_v2,
    deep_probe_topic_v3_experimental,
    deep_probe_topic_v4_experimental,
    list_recent_runs,
    probe_topic_v2,
)


REPO_ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = REPO_ROOT / "web"
LANDING_DIR = REPO_ROOT / "landing" / "dist"
GREETING_DIR = REPO_ROOT / "webapp" / "dist"
UPLOAD_DIR = REPO_ROOT / "outputs" / "uploads"

app = FastAPI(title="Meta Feasibility Agent V2", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

agent = MetaFeasibilityAgent()
SESSIONS: Dict[str, Dict[str, Any]] = {}
PENDING_COMPLETIONS: Dict[str, Dict[str, Any]] = {}
PENDING_COMPLETIONS_LOCK = threading.Lock()

if WEB_DIR.exists():
    app.mount("/web", StaticFiles(directory=str(WEB_DIR)), name="web")
if LANDING_DIR.exists():
    app.mount("/landing", StaticFiles(directory=str(LANDING_DIR)), name="landing")
if GREETING_DIR.exists():
    app.mount("/assets", StaticFiles(directory=str(GREETING_DIR / "assets")), name="app_assets")
    app.mount("/lottie", StaticFiles(directory=str(GREETING_DIR / "lottie")), name="app_lottie")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_session_title(raw: str, fallback_idx: int) -> str:
    txt = (raw or "").strip()
    if not txt:
        return f"新选题会话 {fallback_idx}"
    txt = re.sub(r"\s+", " ", txt)
    return txt[:48]


def _safe_filename(name: str) -> str:
    base = Path(name or "upload.bin").name
    base = re.sub(r"[^A-Za-z0-9._\-\u4e00-\u9fff]+", "_", base)
    base = re.sub(r"_+", "_", base).strip("._")
    return base or "upload.bin"


def _safe_remove_file_rel(rel_path: str) -> None:
    raw = (rel_path or "").strip()
    if not raw:
        return
    target = (REPO_ROOT / raw).resolve()
    root = REPO_ROOT.resolve()
    if root != target and root not in target.parents:
        return
    if target.exists() and target.is_file():
        target.unlink(missing_ok=True)


def _safe_remove_upload_dir(session_id: str) -> None:
    sid = (session_id or "").strip()
    if not sid:
        return
    target = (UPLOAD_DIR / sid).resolve()
    root = UPLOAD_DIR.resolve()
    if root != target and root not in target.parents:
        return
    if target.exists() and target.is_dir():
        shutil.rmtree(target, ignore_errors=True)


def _new_session(session_id: str | None = None, title: str = "") -> Dict[str, Any]:
    sid = session_id or str(uuid4())
    now = _now_iso()
    idx = len(SESSIONS) + 1
    state = {
        "session_id": sid,
        "title": _safe_session_title(title, fallback_idx=idx),
        "created_at": now,
        "updated_at": now,
        "messages": [],
        "history": [],
        "last_topic_text": "",
        "last_probe_params": {},
        "last_decision": "",
        "last_report_path": "",
        "last_mode": "",
        "last_pipeline_version": "v2",
        "last_baseline_summary": "",
        "last_tightened_summary": "",
        "last_evidence_files": {},
        "last_strict_preview": [],
        "last_priority_preview": [],
        "files": [],
        "pending_job_id": "",
        "pending_note": "",
    }
    SESSIONS[sid] = state
    return state


def _ensure_session(session_id: str | None, title_hint: str = "") -> Tuple[str, Dict[str, Any]]:
    sid = (session_id or "").strip()
    if sid and sid in SESSIONS and isinstance(SESSIONS[sid], dict):
        return sid, SESSIONS[sid]
    if sid and sid in SESSIONS and isinstance(SESSIONS[sid], list):
        # Legacy compatibility: old structure only had history list
        legacy_history = SESSIONS[sid]
        state = _new_session(session_id=sid, title=title_hint)
        state["history"] = list(legacy_history)
        for m in legacy_history:
            if m.get("role") in {"user", "assistant"}:
                state["messages"].append(
                    {
                        "role": m.get("role"),
                        "content": str(m.get("content", "")),
                        "kind": "chat",
                        "created_at": _now_iso(),
                    }
                )
        return sid, state
    if sid:
        state = _new_session(session_id=sid, title=title_hint)
        return sid, state
    state = _new_session(title=title_hint)
    return state["session_id"], state


def _append_session_message(state: Dict[str, Any], role: str, content: str, kind: str = "chat") -> None:
    state.setdefault("messages", []).append(
        {
            "role": role,
            "content": content,
            "kind": kind,
            "created_at": _now_iso(),
        }
    )
    state["updated_at"] = _now_iso()


def _touch_session_title_if_empty(state: Dict[str, Any], seed: str) -> None:
    title = str(state.get("title", "")).strip()
    if title and not title.startswith("新选题会话"):
        return
    seed = re.sub(r"\s+", " ", (seed or "").strip())
    if not seed:
        return
    state["title"] = seed[:40]
    state["updated_at"] = _now_iso()


def _session_summary(state: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "session_id": state.get("session_id", ""),
        "title": state.get("title", ""),
        "created_at": state.get("created_at", ""),
        "updated_at": state.get("updated_at", ""),
        "last_decision": state.get("last_decision", ""),
        "last_report_path": state.get("last_report_path", ""),
        "last_mode": state.get("last_mode", ""),
        "last_pipeline_version": state.get("last_pipeline_version", "v2"),
        "is_processing": bool(state.get("pending_job_id")),
        "pending_note": state.get("pending_note", ""),
        "message_count": len(state.get("messages", []) or []),
        "file_count": len(state.get("files", []) or []),
    }


def _is_pending_result(result: Dict[str, Any]) -> bool:
    if not isinstance(result, dict):
        return False
    if "processing" in result:
        return bool(result.get("processing"))
    decision = result.get("decision", {}) if isinstance(result.get("decision"), dict) else {}
    return not bool(decision.get("is_final", True))


def _apply_rerun_result_to_state(
    *,
    state: Dict[str, Any],
    user_message: str,
    topic_text_used: str,
    from_year: int,
    top_n: int,
    analysis_mode: str,
    result: Dict[str, Any],
    append_user_message: bool,
) -> str:
    final_reply = str(result.get("report_markdown", "")).strip()
    history = list(state.get("history", []) or [])
    if append_user_message:
        history.append({"role": "user", "content": user_message})
        _append_session_message(state, "user", user_message, kind="rerun_request")
        _touch_session_title_if_empty(state, user_message)
    if final_reply:
        history.append({"role": "assistant", "content": final_reply})
        _append_session_message(state, "assistant", final_reply, kind="report")
    state["history"] = history[-24:]
    state["last_topic_text"] = topic_text_used
    state["last_probe_params"] = {
        "from_year": from_year,
        "top_n": top_n,
        "analysis_mode": analysis_mode,
    }
    state["last_decision"] = str((result.get("decision") or {}).get("label", ""))
    state["last_report_path"] = str(result.get("report_path", ""))
    state["last_mode"] = str(result.get("analysis_mode", analysis_mode))
    state["last_pipeline_version"] = str(result.get("pipeline_version", "v2") or "v2")
    state["last_baseline_summary"] = str((((result.get("baseline") or {}).get("files") or {}).get("summary", "")))
    state["last_tightened_summary"] = str((((result.get("tightened") or {}).get("files") or {}).get("summary", "")))
    state["last_evidence_files"] = (result.get("evidence_files") or {}) if isinstance(result, dict) else {}
    state["last_strict_preview"] = list(result.get("strict_preview", []) or []) if isinstance(result, dict) else []
    state["last_priority_preview"] = list(result.get("priority_preview", []) or []) if isinstance(result, dict) else []
    state["updated_at"] = _now_iso()
    return final_reply


def _resolve_pipeline_version(requested: str | None) -> str:
    ver = str(requested or settings.default_pipeline_version or "v2").strip().lower()
    if ver in {"v3_experimental", "v4_experimental"} and settings.feature_experimental_pipeline_enabled:
        return ver
    return "v2"


def _run_deep_probe_by_version(
    *,
    pipeline_version: str,
    topic_text: str,
    from_year: int,
    top_n: int,
    analysis_mode: str,
    tag: str | None,
    emit_stage: Any = None,
    max_sync_quality_retries: int | None = None,
    allow_pending_result: bool = True,
    tuning: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    if pipeline_version == "v4_experimental":
        return deep_probe_topic_v4_experimental(
            topic_text=topic_text,
            from_year=from_year,
            top_n=top_n,
            analysis_mode=analysis_mode,
            tag=tag,
            emit_stage=emit_stage,
            max_sync_quality_retries=max_sync_quality_retries,
            allow_pending_result=allow_pending_result,
            tuning=tuning,
        )
    if pipeline_version == "v3_experimental":
        return deep_probe_topic_v3_experimental(
            topic_text=topic_text,
            from_year=from_year,
            top_n=top_n,
            analysis_mode=analysis_mode,
            tag=tag,
            emit_stage=emit_stage,
            max_sync_quality_retries=max_sync_quality_retries,
            allow_pending_result=allow_pending_result,
            tuning=tuning,
        )
    return deep_probe_topic_v2(
        topic_text=topic_text,
        from_year=from_year,
        top_n=top_n,
        analysis_mode=analysis_mode,
        tag=tag,
        emit_stage=emit_stage,
        max_sync_quality_retries=max_sync_quality_retries,
        allow_pending_result=allow_pending_result,
        tuning=tuning,
    )


def _start_pending_completion_job(
    *,
    session_id: str,
    pending_job_id: str,
    user_message: str,
    topic_text_used: str,
    from_year: int,
    top_n: int,
    analysis_mode: str,
    tag: str | None,
    pipeline_version: str,
    pipeline_tuning: Dict[str, Any] | None = None,
) -> None:
    def worker() -> None:
        max_rounds = max(1, int(settings.quality_lock_max_retries) + 2)
        sleep_sec = max(2.0, float(settings.quality_lock_retry_sleep_sec) * 4.0)
        sync_retry_limit = max(1, int(settings.quality_lock_max_retries))
        try:
            for idx in range(max_rounds):
                state = SESSIONS.get(session_id)
                if not isinstance(state, dict):
                    return
                if str(state.get("pending_job_id", "")) != pending_job_id:
                    return

                round_tag = (tag or f"pending_{session_id[:8]}").strip()
                round_tag = f"{round_tag}_bg{idx + 1}"
                result = _run_deep_probe_by_version(
                    pipeline_version=pipeline_version,
                    topic_text=topic_text_used,
                    from_year=from_year,
                    top_n=top_n,
                    analysis_mode=analysis_mode,
                    tag=round_tag,
                    max_sync_quality_retries=sync_retry_limit,
                    allow_pending_result=True,
                    tuning=pipeline_tuning,
                )
                if not result.get("ok"):
                    if idx < max_rounds - 1:
                        time.sleep(sleep_sec)
                    continue

                if not _is_pending_result(result):
                    state = SESSIONS.get(session_id)
                    if not isinstance(state, dict):
                        return
                    if str(state.get("pending_job_id", "")) != pending_job_id:
                        return
                    _apply_rerun_result_to_state(
                        state=state,
                        user_message=user_message,
                        topic_text_used=topic_text_used,
                        from_year=from_year,
                        top_n=top_n,
                        analysis_mode=analysis_mode,
                        result=result,
                        append_user_message=False,
                    )
                    state["pending_job_id"] = ""
                    state["pending_note"] = ""
                    state["updated_at"] = _now_iso()
                    return

                if idx < max_rounds - 1:
                    time.sleep(sleep_sec)

            state = SESSIONS.get(session_id)
            if isinstance(state, dict) and str(state.get("pending_job_id", "")) == pending_job_id:
                state["pending_job_id"] = ""
                state["pending_note"] = "LLM 复核暂未补全，稍后可再次点击“再检索”继续补全。"
                _append_session_message(
                    state,
                    "assistant",
                    "当前结果仍在补全中，LLM 复核尚未完成。可稍后点击“再检索”继续补全。",
                    kind="chat",
                )
                state["updated_at"] = _now_iso()
        finally:
            with PENDING_COMPLETIONS_LOCK:
                existing = PENDING_COMPLETIONS.get(session_id, {})
                if str(existing.get("pending_job_id", "")) == pending_job_id:
                    PENDING_COMPLETIONS.pop(session_id, None)

    t = threading.Thread(target=worker, daemon=True)
    with PENDING_COMPLETIONS_LOCK:
        PENDING_COMPLETIONS[session_id] = {"pending_job_id": pending_job_id, "started_at": _now_iso()}
    t.start()


def _detect_file_kind(filename: str, content_type: str) -> str:
    ext = Path(filename).suffix.lower()
    image_ext = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
    text_ext = {".txt", ".md", ".csv", ".tsv", ".json"}
    spreadsheet_ext = {".xlsx", ".xls"}
    if ext in image_ext or (content_type or "").startswith("image/"):
        return "image"
    if ext in text_ext:
        return "text"
    if ext in spreadsheet_ext:
        return "spreadsheet"
    if ext == ".pdf":
        return "pdf"
    if ext == ".docx":
        return "docx"
    return "binary"


def _guess_image_hint(filename: str, ocr_text: str) -> str:
    name = (filename or "").lower()
    text = (ocr_text or "").lower()
    if "forest" in name or re.search(r"\b(forest plot|odds ratio|risk ratio|hazard ratio)\b", text):
        return "疑似森林图/效应量图。"
    if ("prisma" in name) or re.search(
        r"\b(prisma|records identified|studies included|full[- ]text)\b",
        text,
    ):
        return "疑似 PRISMA / 文献筛选流程图。"
    if "flow" in name:
        return "疑似流程图。"
    return ""


def _extract_image_text_with_ocr(path: Path, engine: str = "auto") -> str:
    selected = (engine or "auto").strip().lower()

    # Try pytesseract first when available.
    if selected in {"auto", "pytesseract"}:
        try:
            import pytesseract  # type: ignore
            from PIL import Image  # type: ignore

            with Image.open(path) as im:
                text = pytesseract.image_to_string(im)
            if text and text.strip():
                return text.strip()
        except Exception:
            if selected == "pytesseract":
                return ""

    # Fallback to system tesseract binary.
    if selected in {"auto", "tesseract"}:
        try:
            proc = subprocess.run(
                ["tesseract", str(path), "stdout", "--dpi", "300"],
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout and proc.stdout.strip():
                return proc.stdout.strip()
        except Exception:
            return ""

    return ""


def _summarize_uploaded_file(
    path: Path,
    kind: str,
    enable_image_understanding: bool,
    enable_image_ocr: bool,
    image_ocr_engine: str,
) -> Dict[str, Any]:
    info: Dict[str, Any] = {"summary": "", "preview": "", "image_insight": ""}
    if kind == "text":
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
            info["preview"] = text[:1200]
            info["summary"] = f"文本文件，已提取前 {min(len(text), 1200)} 字符。"
            return info
        except Exception:
            info["summary"] = "文本文件读取失败。"
            return info

    if kind == "spreadsheet":
        try:
            rows = []
            with path.open("r", encoding="utf-8", errors="ignore") as f:
                reader = csv.reader(f)
                for i, row in enumerate(reader):
                    if i >= 5:
                        break
                    rows.append(" | ".join(row[:8]))
            info["preview"] = "\n".join(rows)
            info["summary"] = "表格文件，已提取前 5 行预览。"
        except Exception:
            info["summary"] = "表格预览提取失败。"
        return info

    if kind == "image":
        if not enable_image_understanding:
            info["summary"] = "图片已上传（图片理解关闭）。"
            return info
        try:
            from PIL import Image  # type: ignore

            with Image.open(path) as im:
                w, h = im.size
                mode = str(im.mode)
            ocr_text = ""
            if enable_image_ocr:
                ocr_text = _extract_image_text_with_ocr(path, engine=image_ocr_engine)

            hint = _guess_image_hint(path.name, ocr_text)
            if ocr_text:
                compact = re.sub(r"\s+", " ", ocr_text).strip()
                preview = compact[:280]
                info["preview"] = preview
                info["summary"] = (
                    f"图片已解析：{w}x{h}, 模式={mode}。OCR提取约 {len(compact)} 字符。{hint}".strip()
                )
                info["image_insight"] = f"{info['summary']} OCR片段：{preview}"
            else:
                ocr_note = "OCR未提取到可用文本。"
                if not enable_image_ocr:
                    ocr_note = "OCR关闭。"
                info["summary"] = f"图片已解析：{w}x{h}, 模式={mode}。{ocr_note} {hint}".strip()
                info["image_insight"] = info["summary"]
        except Exception:
            info["summary"] = "图片已上传，但未能完成结构化解析（可后续接 OCR/VLM）。"
        return info

    if kind == "pdf":
        info["summary"] = "PDF 已上传（当前仅存储与索引，后续可扩展全文解析）。"
        return info
    if kind == "docx":
        info["summary"] = "DOCX 已上传（当前仅存储与索引，后续可扩展正文抽取）。"
        return info

    info["summary"] = "文件已上传（当前未启用该类型自动解析）。"
    return info


def _build_file_context(state: Dict[str, Any], include_image_context: bool) -> str:
    files = state.get("files", []) or []
    if not files:
        return ""
    lines = ["[会话附件上下文]"]
    for it in files[:8]:
        kind = str(it.get("kind", ""))
        if kind == "image" and (not include_image_context):
            continue
        summary = str(it.get("summary", "")).strip()
        if not summary:
            continue
        lines.append(f"- {it.get('filename', '')}: {summary}")
    return "\n".join(lines) if len(lines) > 1 else ""


def _build_probe_report_markdown(result: Dict[str, Any]) -> str:
    metrics = result.get("metrics", {}) if isinstance(result, dict) else {}
    pubmed = metrics.get("pubmed", {}) if isinstance(metrics, dict) else {}
    epmc = metrics.get("europepmc", {}) if isinstance(metrics, dict) else {}
    files = result.get("files", {}) if isinstance(result, dict) else {}

    decision = str(metrics.get("decision_hint", "N/A"))
    reasons = metrics.get("decision_reasons", [])
    reasons_text = "; ".join([str(x) for x in reasons[:4]]) if isinstance(reasons, list) else ""
    groups = result.get("topic_groups", [])
    topic_line = " / ".join([" | ".join([str(x) for x in g]) for g in groups]) if isinstance(groups, list) else ""

    def _n(v: Any) -> str:
        try:
            return str(int(v))
        except Exception:
            return "N/A"

    lines = [
        f"截至 {datetime.now().strftime('%Y-%m-%d')}，我已完成一轮结构化单轮 Probe。",
        "",
        "结论",
        f"- {decision}",
        "",
        "检索主题组",
        f"- {topic_line or 'N/A'}",
        "",
        "核心数量（字段含义：广义相关 / Meta或系统综述 / 干预或试验线索）",
        f"- PubMed：{_n(pubmed.get('broad'))} / {_n(pubmed.get('meta'))} / {_n(pubmed.get('intervention'))}",
        f"- EuropePMC：{_n(epmc.get('broad'))} / {_n(epmc.get('meta'))} / {_n(epmc.get('intervention'))}",
        f"- 去重后候选：{_n(metrics.get('dedup_unique'))}",
        f"- 严格匹配候选：{_n(metrics.get('strict_count'))}",
        f"- 中等放宽候选（>=N-1 组命中）：{_n(metrics.get('medium_plus_count'))}",
        f"- 严格比例：{metrics.get('strict_ratio', 0)}",
        f"- 中等放宽比例：{metrics.get('medium_plus_ratio', 0)}",
        "",
        "判定依据",
        f"- {reasons_text or 'N/A'}",
        "",
        "本地结果文件",
        f"- {files.get('summary', '')}",
        f"- {files.get('counts', '')}",
        f"- {files.get('strict_candidates', '')}",
    ]
    return "\n".join(lines).strip()


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1)
    session_id: str | None = None


class PipelineTuningRequest(BaseModel):
    candidate_pool_min_rows: int | None = Field(default=None, ge=4, le=80)
    fallback_min_match_groups: int | None = Field(default=None, ge=1, le=12)
    drop_review_protocol: bool | None = None
    drop_non_effect_design: bool | None = None
    llm_triage_max_rows: int | None = Field(default=None, ge=0, le=120)
    llm_triage_timeout_sec: int | None = Field(default=None, ge=20, le=240)


class ChatStreamRequest(BaseModel):
    message: str = Field(..., min_length=1)
    session_id: str | None = None
    action: str = Field(default="rerun")  # discuss | rerun
    from_year: int = Field(default=settings.default_from_year)
    top_n: int = Field(default=settings.default_top_n)
    analysis_mode: str = Field(default=settings.default_analysis_mode)
    use_context: bool = Field(default=True)
    include_uploaded_context: bool = Field(default=True)
    include_image_context: bool = Field(default=False)
    pipeline_version: str | None = None  # v2 | v3_experimental | v4_experimental
    pipeline_tuning: PipelineTuningRequest | None = None
    tag: str | None = None


class ProbeRequest(BaseModel):
    topic_groups: List[List[str]]
    session_id: str | None = None
    from_year: int = Field(default=settings.default_from_year)
    top_n: int = Field(default=settings.default_top_n)
    tag: str | None = None


class NewSessionRequest(BaseModel):
    title: str = ""


class RenameSessionRequest(BaseModel):
    title: str = Field(..., min_length=1)


@app.get("/")
def root() -> FileResponse:
    landing_index = LANDING_DIR / "index.html"
    if landing_index.exists():
        return FileResponse(landing_index)
    landing_html = WEB_DIR / "landing.html"
    if landing_html.exists():
        return FileResponse(landing_html)
    index = WEB_DIR / "index.html"
    if not index.exists():
        raise HTTPException(status_code=404, detail="web/index.html not found")
    return FileResponse(index)


@app.get("/app")
def workbench() -> FileResponse:
    greeting_index = GREETING_DIR / "index.html"
    if greeting_index.exists():
        return FileResponse(greeting_index)
    index = WEB_DIR / "index.html"
    if not index.exists():
        raise HTTPException(status_code=404, detail="web/index.html not found")
    return FileResponse(index)


@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {
        "ok": True,
        "model": settings.openai_model,
        "base_url": settings.openai_base_url,
        "wire_api": settings.openai_wire_api,
        "reasoning_effort": settings.openai_reasoning_effort,
        "default_top_n": settings.default_top_n,
        "default_analysis_mode": settings.default_analysis_mode,
        "available_modes": [
            {"id": m.id, "label": m.label, "eta_hint": m.eta_hint}
            for m in MODE_REGISTRY.values()
        ],
        "feature_file_upload_enabled": settings.feature_file_upload_enabled,
        "feature_image_understanding_enabled": settings.feature_image_understanding_enabled,
        "feature_image_ocr_enabled": settings.feature_image_ocr_enabled,
        "feature_llm_triage_enabled": settings.feature_llm_triage_enabled,
        "feature_quality_lock_enabled": settings.feature_quality_lock_enabled,
        "feature_result_cache_enabled": settings.feature_result_cache_enabled,
        "feature_semantic_retrieval_enabled": settings.feature_semantic_retrieval_enabled,
        "feature_experimental_pipeline_enabled": settings.feature_experimental_pipeline_enabled,
        "feature_open_llm_expansion_enabled": settings.feature_open_llm_expansion_enabled,
        "feature_mesh_umls_expansion_enabled": settings.feature_mesh_umls_expansion_enabled,
        "feature_embedding_neighbor_expansion_enabled": settings.feature_embedding_neighbor_expansion_enabled,
        "feature_journal_prior_enabled": settings.feature_journal_prior_enabled,
        "feature_ai_hard_gate_enabled": settings.feature_ai_hard_gate_enabled,
        "feature_ai_sort_boost_enabled": settings.feature_ai_sort_boost_enabled,
        "default_pipeline_version": settings.default_pipeline_version,
        "available_pipeline_versions": ["v2", "v3_experimental", "v4_experimental"],
        "image_ocr_engine": settings.image_ocr_engine,
        "llm_triage_max_rows": settings.llm_triage_max_rows,
        "llm_triage_abstract_chars": settings.llm_triage_abstract_chars,
        "llm_triage_batch_size": settings.llm_triage_batch_size,
        "llm_triage_workers": settings.llm_triage_workers,
        "llm_triage_timeout_sec": settings.llm_triage_timeout_sec,
        "mesh_lookup_limit": settings.mesh_lookup_limit,
        "umls_lookup_limit": settings.umls_lookup_limit,
        "expansion_neighbor_top_k": settings.expansion_neighbor_top_k,
        "expansion_seed_phrase_limit": settings.expansion_seed_phrase_limit,
        "umls_configured": bool(settings.umls_api_key),
        "journal_mapping_csv_path": settings.journal_mapping_csv_path,
        "ai_signal_lexicon_path": settings.ai_signal_lexicon_path,
        "title_triage_lexicon_path": settings.title_triage_lexicon_path,
        "dashscope_configured": bool(settings.dashscope_api_key),
        "dashscope_embedding_model": settings.dashscope_embedding_model,
        "dashscope_embedding_dimensions": settings.dashscope_embedding_dimensions,
        "dashscope_rerank_model": settings.dashscope_rerank_model,
        "semantic_vector_db_path": settings.semantic_vector_db_path,
        "semantic_recall_top_k": settings.semantic_recall_top_k,
        "semantic_rerank_candidates": settings.semantic_rerank_candidates,
        "quality_lock_max_retries": settings.quality_lock_max_retries,
        "quality_lock_retry_sleep_sec": settings.quality_lock_retry_sleep_sec,
        "max_upload_mb": settings.max_upload_mb,
        "has_api_key": bool(settings.openai_api_key),
    }


@app.get("/api/sessions")
def list_sessions() -> Dict[str, Any]:
    sessions = [_session_summary(s) for s in SESSIONS.values() if isinstance(s, dict)]
    sessions.sort(key=lambda x: str(x.get("updated_at", "")), reverse=True)
    return {"ok": True, "sessions": sessions}


@app.post("/api/sessions/new")
def create_session(req: NewSessionRequest) -> Dict[str, Any]:
    state = _new_session(title=req.title or "")
    return {"ok": True, "session": _session_summary(state)}


@app.get("/api/sessions/{session_id}")
def get_session(session_id: str) -> Dict[str, Any]:
    sid = (session_id or "").strip()
    if not sid or sid not in SESSIONS or not isinstance(SESSIONS[sid], dict):
        raise HTTPException(status_code=404, detail="session not found")
    state = SESSIONS[sid]
    return {
        "ok": True,
        "session": _session_summary(state),
        "meta": {
            "baseline_summary": state.get("last_baseline_summary", ""),
            "tightened_summary": state.get("last_tightened_summary", ""),
            "evidence_files": state.get("last_evidence_files", {}),
            "strict_preview": state.get("last_strict_preview", []),
            "priority_preview": state.get("last_priority_preview", []),
            "pipeline_version": state.get("last_pipeline_version", "v2"),
            "pending_note": state.get("pending_note", ""),
            "is_processing": bool(state.get("pending_job_id")),
        },
        "messages": state.get("messages", []),
        "files": state.get("files", []),
    }


@app.post("/api/sessions/{session_id}/rename")
def rename_session(session_id: str, req: RenameSessionRequest) -> Dict[str, Any]:
    sid, state = _ensure_session(session_id)
    state["title"] = _safe_session_title(req.title, fallback_idx=1)
    state["updated_at"] = _now_iso()
    return {"ok": True, "session": _session_summary(state)}


@app.delete("/api/sessions/{session_id}")
def delete_session(session_id: str) -> Dict[str, Any]:
    sid = (session_id or "").strip()
    if not sid or sid not in SESSIONS or not isinstance(SESSIONS[sid], dict):
        raise HTTPException(status_code=404, detail="session not found")

    state = SESSIONS.pop(sid)
    with PENDING_COMPLETIONS_LOCK:
        PENDING_COMPLETIONS.pop(sid, None)
    for item in (state.get("files") or []):
        _safe_remove_file_rel(str(item.get("path", "")))
    _safe_remove_upload_dir(sid)
    return {"ok": True, "deleted_session_id": sid}


@app.get("/api/files")
def list_session_files(session_id: str) -> Dict[str, Any]:
    _, state = _ensure_session(session_id)
    return {"ok": True, "files": state.get("files", [])}


@app.delete("/api/files/{file_id}")
def delete_session_file(file_id: str, session_id: str) -> Dict[str, Any]:
    sid = (session_id or "").strip()
    if not sid:
        raise HTTPException(status_code=400, detail="session_id is required")
    if sid not in SESSIONS or not isinstance(SESSIONS[sid], dict):
        raise HTTPException(status_code=404, detail="session not found")

    state = SESSIONS[sid]
    files = list(state.get("files", []) or [])
    idx = -1
    for i, item in enumerate(files):
        if str(item.get("file_id", "")) == str(file_id):
            idx = i
            break
    if idx < 0:
        raise HTTPException(status_code=404, detail="file not found")

    item = files.pop(idx)
    state["files"] = files
    state["updated_at"] = _now_iso()
    _safe_remove_file_rel(str(item.get("path", "")))

    # Clean empty upload dir.
    upload_dir = (UPLOAD_DIR / sid)
    try:
        if upload_dir.exists() and upload_dir.is_dir() and not any(upload_dir.iterdir()):
            upload_dir.rmdir()
    except Exception:
        pass

    return {
        "ok": True,
        "deleted_file_id": str(file_id),
        "session_id": sid,
        "file_count": len(state.get("files", []) or []),
    }


@app.post("/api/upload")
async def upload_file(
    session_id: str = Form(...),
    file: UploadFile = File(...),
    enable_image_understanding: bool = Form(False),
) -> Dict[str, Any]:
    if not settings.feature_file_upload_enabled:
        return {
            "ok": False,
            "error": "file_upload_disabled",
            "message": "文件上传处理已关闭（feature flag=false）",
        }
    sid, state = _ensure_session(session_id)

    raw = await file.read()
    size = len(raw)
    if size <= 0:
        return {"ok": False, "error": "empty_file"}
    if size > settings.max_upload_mb * 1024 * 1024:
        return {"ok": False, "error": f"file_too_large>{settings.max_upload_mb}MB"}

    safe = _safe_filename(file.filename or "upload.bin")
    save_dir = UPLOAD_DIR / sid
    save_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = save_dir / f"{ts}_{safe}"
    path.write_bytes(raw)

    kind = _detect_file_kind(safe, file.content_type or "")
    img_enabled = settings.feature_image_understanding_enabled and enable_image_understanding
    ocr_enabled = settings.feature_image_ocr_enabled and img_enabled
    summary_info = _summarize_uploaded_file(
        path,
        kind=kind,
        enable_image_understanding=img_enabled,
        enable_image_ocr=ocr_enabled,
        image_ocr_engine=settings.image_ocr_engine,
    )
    fid = str(uuid4())
    item = {
        "file_id": fid,
        "session_id": sid,
        "filename": safe,
        "kind": kind,
        "size_bytes": size,
        "content_type": file.content_type or "",
        "path": str(path.relative_to(REPO_ROOT)),
        "uploaded_at": _now_iso(),
        "summary": summary_info.get("summary", ""),
        "preview": summary_info.get("preview", ""),
        "image_insight": summary_info.get("image_insight", ""),
        "image_understanding_enabled": bool(img_enabled),
        "image_ocr_enabled": bool(ocr_enabled),
    }
    state.setdefault("files", []).insert(0, item)
    state["updated_at"] = _now_iso()
    return {"ok": True, "file": item}


@app.post("/api/chat")
def chat(req: ChatRequest) -> Dict[str, Any]:
    sid, state = _ensure_session(req.session_id, title_hint=req.message)
    history = state.get("history", []) or []
    try:
        reply, updated, tool_events = agent.run(
            req.message,
            history,
            force_deep_probe=True,
            allow_tools=True,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    state["history"] = updated
    _append_session_message(state, "user", req.message, kind="chat")
    _append_session_message(state, "assistant", reply, kind="chat")
    _touch_session_title_if_empty(state, req.message)
    return {
        "ok": True,
        "session_id": sid,
        "reply": reply,
        "tool_events": tool_events,
    }


@app.post("/api/chat_stream")
def chat_stream(req: ChatStreamRequest) -> StreamingResponse:
    sid, state = _ensure_session(req.session_id, title_hint=req.message)

    action = (req.action or "rerun").strip().lower()
    if action not in {"discuss", "rerun"}:
        action = "rerun"

    def _stream():
        q: "queue.Queue[Dict[str, Any] | str]" = queue.Queue()
        result_holder: Dict[str, Any] = {}
        sentinel = "__DONE__"
        tuning_payload = req.pipeline_tuning.model_dump(exclude_none=True) if req.pipeline_tuning else None
        pipeline_version = _resolve_pipeline_version(req.pipeline_version)

        def emit_stage(ev: Dict[str, Any]) -> None:
            payload = dict(ev)
            payload["session_id"] = sid
            q.put(payload)

        def worker() -> None:
            try:
                if action == "discuss":
                    emit_stage({"type": "stage", "stage": "讨论", "status": "running", "message": "基于当前会话上下文进行讨论"})
                    file_ctx = ""
                    if req.include_uploaded_context:
                        file_ctx = _build_file_context(state, include_image_context=req.include_image_context)
                    msg = req.message
                    if file_ctx:
                        msg = f"{req.message}\n\n{file_ctx}"
                    reply, updated, tool_events = agent.run(
                        msg,
                        state.get("history", []) or [],
                        force_deep_probe=False,
                        allow_tools=False,
                    )
                    result_holder["result"] = {
                        "ok": True,
                        "mode": "discussion",
                        "reply": reply,
                        "tool_events": tool_events,
                        "updated_history": updated,
                    }
                    emit_stage({"type": "stage", "stage": "讨论", "status": "completed", "message": "讨论完成"})
                    return

                emit_stage(
                    {
                        "type": "stage",
                        "stage": "上下文整合",
                        "status": "running",
                        "message": "准备本轮检索输入",
                    }
                )
                base_topic = str(state.get("last_topic_text", "")).strip()
                current = req.message.strip()
                if req.use_context and base_topic and current:
                    topic_text = f"{base_topic}\n{current}"
                    ctx_note = "已合并上轮主题 + 本轮补充条件"
                elif req.use_context and base_topic and (not current):
                    topic_text = base_topic
                    ctx_note = "沿用上轮主题重跑"
                else:
                    topic_text = current
                    ctx_note = "使用当前输入独立检索"
                emit_stage(
                    {
                        "type": "stage",
                        "stage": "上下文整合",
                        "status": "completed",
                        "message": ctx_note,
                    }
                )

                result = _run_deep_probe_by_version(
                    pipeline_version=pipeline_version,
                    topic_text=topic_text,
                    from_year=req.from_year,
                    top_n=req.top_n,
                    analysis_mode=req.analysis_mode,
                    tag=req.tag,
                    emit_stage=emit_stage,
                    max_sync_quality_retries=0,
                    allow_pending_result=True,
                    tuning=tuning_payload,
                )
                result_holder["result"] = result
                result_holder["topic_text_used"] = topic_text
                result_holder["pipeline_version"] = pipeline_version
            except Exception as e:  # pragma: no cover
                result_holder["error"] = str(e)
            finally:
                q.put(sentinel)

        t = threading.Thread(target=worker, daemon=True)
        t.start()

        yield json.dumps({"type": "session", "session_id": sid, "action": action}, ensure_ascii=False) + "\n"

        while True:
            item = q.get()
            if item == sentinel:
                break
            yield json.dumps(item, ensure_ascii=False) + "\n"

        if result_holder.get("error"):
            yield json.dumps(
                {
                    "type": "error",
                    "session_id": sid,
                    "message": result_holder["error"],
                },
                ensure_ascii=False,
            ) + "\n"
            return

        result = result_holder.get("result") or {}
        if not result.get("ok"):
            yield json.dumps(
                {
                    "type": "error",
                    "session_id": sid,
                    "message": result.get("error", "execution failed"),
                    "data": result,
                },
                ensure_ascii=False,
            ) + "\n"
            return

        if action == "discuss":
            reply = str(result.get("reply", "")).strip()
            state["history"] = result.get("updated_history", state.get("history", []))
            _append_session_message(state, "user", req.message, kind="chat")
            _append_session_message(state, "assistant", reply, kind="chat")
            _touch_session_title_if_empty(state, req.message)
            yield json.dumps(
                {
                    "type": "final",
                    "session_id": sid,
                    "reply": reply,
                    "result": {"mode": "discussion"},
                },
                ensure_ascii=False,
            ) + "\n"
            return

        # rerun
        topic_text_used = str(result_holder.get("topic_text_used", req.message)).strip()
        pipeline_version = str(result_holder.get("pipeline_version", pipeline_version))
        final_reply = _apply_rerun_result_to_state(
            state=state,
            user_message=req.message,
            topic_text_used=topic_text_used,
            from_year=req.from_year,
            top_n=req.top_n,
            analysis_mode=req.analysis_mode,
            result=result,
            append_user_message=True,
        )
        processing = _is_pending_result(result)
        if processing:
            pending_job_id = str(uuid4())
            state["pending_job_id"] = pending_job_id
            state["pending_note"] = (
                str(result.get("processing_note", "")).strip()
                or "阶段性报告已返回，LLM 复核仍在处理中，已转入后台补全。"
            )
            state["updated_at"] = _now_iso()
            _start_pending_completion_job(
                session_id=sid,
                pending_job_id=pending_job_id,
                user_message=req.message,
                topic_text_used=topic_text_used,
                from_year=req.from_year,
                top_n=req.top_n,
                analysis_mode=req.analysis_mode,
                tag=req.tag,
                pipeline_version=pipeline_version,
                pipeline_tuning=tuning_payload,
            )
        else:
            state["pending_job_id"] = ""
            state["pending_note"] = ""
            state["updated_at"] = _now_iso()

        yield json.dumps(
            {
                "type": "final",
                "session_id": sid,
                "reply": final_reply,
                "result": {
                    "mode": "rerun",
                    "decision": result.get("decision", {}),
                    "report_path": result.get("report_path", ""),
                    "selected_mode": result.get("selected_mode", ""),
                    "baseline_summary": ((result.get("baseline") or {}).get("files") or {}).get("summary", ""),
                    "tightened_summary": ((result.get("tightened") or {}).get("files") or {}).get("summary", ""),
                    "strict_preview": result.get("strict_preview", []),
                    "priority_preview": result.get("priority_preview", []),
                    "source_errors": (((result.get("selected") or {}).get("metrics") or {}).get("source_errors") or {}),
                    "evidence_files": result.get("evidence_files", {}),
                    "tuning_applied": result.get("tuning_applied", {}),
                    "processing": processing,
                    "processing_note": state.get("pending_note", ""),
                    "pipeline_version": pipeline_version,
                },
            },
            ensure_ascii=False,
        ) + "\n"

    return StreamingResponse(_stream(), media_type="application/x-ndjson")


@app.post("/api/deep_probe")
def deep_probe(req: ChatStreamRequest) -> Dict[str, Any]:
    try:
        result = _run_deep_probe_by_version(
            pipeline_version=_resolve_pipeline_version(req.pipeline_version),
            topic_text=req.message,
            from_year=req.from_year,
            top_n=req.top_n,
            analysis_mode=req.analysis_mode,
            tag=req.tag,
            tuning=req.pipeline_tuning.model_dump(exclude_none=True) if req.pipeline_tuning else None,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    return result


@app.post("/api/probe")
def probe(req: ProbeRequest) -> Dict[str, Any]:
    try:
        result = probe_topic_v2(
            topic_groups=req.topic_groups,
            from_year=req.from_year,
            top_n=req.top_n,
            tag=req.tag,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not result.get("ok"):
        return result

    sid = None
    if req.session_id:
        sid, state = _ensure_session(req.session_id, title_hint=(req.tag or "结构化 Probe"))
        report_markdown = _build_probe_report_markdown(result)
        _append_session_message(state, "user", f"[结构化Probe]\n{json.dumps(req.topic_groups, ensure_ascii=False)}", kind="probe_request")
        _append_session_message(state, "assistant", report_markdown, kind="report")
        state["last_probe_params"] = {
            "from_year": req.from_year,
            "top_n": req.top_n,
            "analysis_mode": "probe",
        }
        state["last_decision"] = str(((result.get("metrics") or {}).get("decision_hint")) or "")
        state["last_report_path"] = str(((result.get("files") or {}).get("summary")) or "")
        state["last_mode"] = "probe"
        state["last_baseline_summary"] = ""
        state["last_tightened_summary"] = ""
        state["last_evidence_files"] = {}
        state["last_strict_preview"] = list(result.get("strict_preview", []) or [])
        state["last_priority_preview"] = []
        state["updated_at"] = _now_iso()
        result["session_id"] = sid
        result["report_markdown"] = report_markdown
        result["session"] = _session_summary(state)
        return result

    result["report_markdown"] = _build_probe_report_markdown(result)
    return result


@app.get("/api/runs")
def runs(limit: int = 10) -> Dict[str, Any]:
    return list_recent_runs(limit=limit)
