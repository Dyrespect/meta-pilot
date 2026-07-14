from __future__ import annotations

import os
from typing import Any, Callable, Dict, List, TypedDict

from app.agent import MetaFeasibilityAgent
from app.config import settings
from app.tools import (
    deep_probe_topic_v2,
    deep_probe_topic_v3_experimental,
    deep_probe_topic_v4_experimental,
)

try:
    from langgraph.graph import END, START, StateGraph

    LANGGRAPH_AVAILABLE = True
except Exception:
    END = "END"  # type: ignore[assignment]
    START = "START"  # type: ignore[assignment]
    StateGraph = None  # type: ignore[assignment]
    LANGGRAPH_AVAILABLE = False


StageEmitter = Callable[[Dict[str, Any]], None]
DEFAULT_DEBUG_TRACE = os.getenv("LANGGRAPH_DEBUG_TRACE", "").strip().lower() in {"1", "true", "yes", "on"}


class WorkflowState(TypedDict, total=False):
    session_id: str
    action: str
    user_message: str
    history: List[Dict[str, Any]]
    files: List[Dict[str, Any]]
    from_year: int
    top_n: int
    analysis_mode: str
    use_context: bool
    include_uploaded_context: bool
    include_image_context: bool
    last_topic_text: str
    tag: str
    pipeline_version_requested: str
    pipeline_tuning: Dict[str, Any] | None
    emit_stage: StageEmitter | None
    topic_text_used: str
    context_note: str
    pipeline_version: str
    result: Dict[str, Any]
    reply: str
    updated_history: List[Dict[str, Any]]
    tool_events: List[Dict[str, Any]]
    next_step: str
    debug_trace: bool


def _build_file_context(files: List[Dict[str, Any]], include_image_context: bool) -> str:
    if not files:
        return ""
    lines = ["[会话附件上下文]"]
    for item in files[:8]:
        kind = str(item.get("kind", ""))
        if kind == "image" and (not include_image_context):
            continue
        summary = str(item.get("summary", "")).strip()
        if not summary:
            continue
        lines.append(f"- {item.get('filename', '')}: {summary}")
    return "\n".join(lines) if len(lines) > 1 else ""


def resolve_pipeline_version(requested: str | None) -> str:
    ver = str(requested or settings.default_pipeline_version or "v2").strip().lower()
    if ver in {"v3_experimental", "v4_experimental"} and settings.feature_experimental_pipeline_enabled:
        return ver
    return "v2"


def run_deep_probe_by_version(
    *,
    pipeline_version: str,
    topic_text: str,
    from_year: int,
    top_n: int,
    analysis_mode: str,
    tag: str | None,
    emit_stage: StageEmitter | None = None,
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


def is_langgraph_available() -> bool:
    return bool(LANGGRAPH_AVAILABLE)


class LangGraphFeasibilityWorkflow:
    """
    Thin orchestration layer:
    - route_action: choose discussion vs rerun path
    - discussion: reuse legacy discussion behavior
    - prepare_context: merge history topic and current message
    - run_deep_probe: execute existing deep pipeline (v2/v3/v4)
    """

    def __init__(self, agent: MetaFeasibilityAgent | None = None) -> None:
        if not LANGGRAPH_AVAILABLE:
            raise RuntimeError(
                "langgraph is not installed. Please run: pip install -r requirements_langgraph_vnext.txt"
            )
        self.agent = agent or MetaFeasibilityAgent()
        self.graph = self._compile_graph()

    @staticmethod
    def _emit(state: WorkflowState, payload: Dict[str, Any]) -> None:
        emitter = state.get("emit_stage")
        if callable(emitter):
            try:
                emitter(payload)
            except Exception:
                return

    @staticmethod
    def _trace(state: WorkflowState, node: str, phase: str, **extra: Any) -> None:
        if not bool(state.get("debug_trace", DEFAULT_DEBUG_TRACE)):
            return
        payload: Dict[str, Any] = {"type": "trace", "node": node, "phase": phase}
        if extra:
            payload.update(extra)
        LangGraphFeasibilityWorkflow._emit(state, payload)

    @staticmethod
    def _normalize_action(raw: str) -> str:
        action = (raw or "rerun").strip().lower()
        if action not in {"discuss", "rerun"}:
            return "rerun"
        return action

    def _route_action(self, state: WorkflowState) -> WorkflowState:
        self._trace(state, "route_action", "enter", action=state.get("action"))
        action = self._normalize_action(str(state.get("action", "rerun")))
        self._trace(state, "route_action", "exit", normalized_action=action)
        return {
            "action": action,
            "next_step": "discussion" if action == "discuss" else "rerun",
        }

    @staticmethod
    def _pick_route(state: WorkflowState) -> str:
        return "discussion" if state.get("next_step") == "discussion" else "prepare_context"

    def _discussion(self, state: WorkflowState) -> WorkflowState:
        self._trace(state, "discussion", "enter")
        self._emit(
            state,
            {
                "type": "stage",
                "stage": "讨论",
                "status": "running",
                "message": "基于当前会话上下文进行讨论",
            },
        )

        user_message = str(state.get("user_message", "")).strip()
        final_message = user_message
        include_uploaded_context = bool(state.get("include_uploaded_context", True))
        if include_uploaded_context:
            file_context = _build_file_context(
                list(state.get("files", []) or []),
                include_image_context=bool(state.get("include_image_context", False)),
            )
            if file_context:
                final_message = f"{user_message}\n\n{file_context}"

        reply, updated_history, tool_events = self.agent.run(
            final_message,
            list(state.get("history", []) or []),
            force_deep_probe=False,
            allow_tools=False,
        )

        self._trace(
            state,
            "discussion",
            "exit",
            reply_chars=len(reply or ""),
            tool_events=len(tool_events or []),
        )
        self._emit(
            state,
            {
                "type": "stage",
                "stage": "讨论",
                "status": "completed",
                "message": "讨论完成",
            },
        )
        return {
            "reply": reply,
            "updated_history": updated_history,
            "tool_events": tool_events,
        }

    def _prepare_context(self, state: WorkflowState) -> WorkflowState:
        self._trace(
            state,
            "prepare_context",
            "enter",
            use_context=bool(state.get("use_context", True)),
            has_last_topic=bool(str(state.get("last_topic_text", "")).strip()),
        )
        self._emit(
            state,
            {
                "type": "stage",
                "stage": "上下文整合",
                "status": "running",
                "message": "准备本轮检索输入",
            },
        )

        base_topic = str(state.get("last_topic_text", "")).strip()
        current = str(state.get("user_message", "")).strip()
        use_context = bool(state.get("use_context", True))

        if use_context and base_topic and current:
            topic_text = f"{base_topic}\n{current}"
            note = "已合并上轮主题 + 本轮补充条件"
        elif use_context and base_topic and (not current):
            topic_text = base_topic
            note = "沿用上轮主题重跑"
        else:
            topic_text = current
            note = "使用当前输入独立检索"

        self._emit(
            state,
            {
                "type": "stage",
                "stage": "上下文整合",
                "status": "completed",
                "message": note,
            },
        )
        self._trace(state, "prepare_context", "exit", topic_text_chars=len(topic_text or ""))
        return {"topic_text_used": topic_text, "context_note": note}

    def _run_deep_probe(self, state: WorkflowState) -> WorkflowState:
        self._trace(state, "run_deep_probe", "enter")
        pipeline_version = resolve_pipeline_version(str(state.get("pipeline_version_requested", "")))
        result = run_deep_probe_by_version(
            pipeline_version=pipeline_version,
            topic_text=str(state.get("topic_text_used", "")),
            from_year=int(state.get("from_year", settings.default_from_year)),
            top_n=int(state.get("top_n", settings.default_top_n)),
            analysis_mode=str(state.get("analysis_mode", settings.default_analysis_mode)),
            tag=str(state.get("tag", "") or ""),
            emit_stage=state.get("emit_stage"),
            max_sync_quality_retries=0,
            allow_pending_result=True,
            tuning=state.get("pipeline_tuning"),
        )
        reply = str(result.get("report_markdown", "")).strip()
        self._trace(
            state,
            "run_deep_probe",
            "exit",
            pipeline_version=pipeline_version,
            ok=bool(result.get("ok")),
            report_chars=len(reply),
        )
        return {
            "pipeline_version": pipeline_version,
            "result": result,
            "reply": reply,
        }

    def _compile_graph(self) -> Any:
        # Keep graph explicit and small so new contributors can follow every edge.
        workflow = StateGraph(WorkflowState)
        workflow.add_node("route_action", self._route_action)
        workflow.add_node("discussion", self._discussion)
        workflow.add_node("prepare_context", self._prepare_context)
        workflow.add_node("run_deep_probe", self._run_deep_probe)

        workflow.add_edge(START, "route_action")
        workflow.add_conditional_edges(
            "route_action",
            self._pick_route,
            {
                "discussion": "discussion",
                "prepare_context": "prepare_context",
            },
        )
        workflow.add_edge("discussion", END)
        workflow.add_edge("prepare_context", "run_deep_probe")
        workflow.add_edge("run_deep_probe", END)
        return workflow.compile()

    def invoke(self, state: WorkflowState) -> WorkflowState:
        out = self.graph.invoke(state)
        if isinstance(out, dict):
            return out
        return dict(state)
