from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Tuple

from .config import settings
from .llm_client import LLMClient
from .prompt_v2 import DISCUSSION_PROMPT, SYSTEM_PROMPT
from .tools import TOOL_REGISTRY, TOOL_SCHEMAS


class MetaFeasibilityAgent:
    def __init__(self) -> None:
        self.client = LLMClient()
        self.max_tool_rounds = max(1, settings.max_tool_rounds)

    @staticmethod
    def _trim_history(history: List[Dict[str, Any]], max_messages: int = 14) -> List[Dict[str, Any]]:
        if len(history) <= max_messages:
            return history
        return history[-max_messages:]

    @staticmethod
    def _safe_json_loads(raw: str) -> Dict[str, Any]:
        try:
            if not raw:
                return {}
            return json.loads(raw)
        except Exception:
            return {}

    def _execute_tool(self, name: str, args: Dict[str, Any]) -> Dict[str, Any]:
        fn = TOOL_REGISTRY.get(name)
        if not fn:
            return {"ok": False, "error": f"unknown tool: {name}"}
        try:
            return fn(**args)
        except Exception as e:
            return {"ok": False, "error": str(e), "tool": name}

    @staticmethod
    def _fmt_count(v: Any) -> str:
        try:
            n = int(v)
        except Exception:
            return "N/A"
        if n < 0:
            return "N/A"
        return str(n)

    def _enforce_probe_numbers(self, text: str, tool_events: List[Dict[str, Any]]) -> str:
        if not text:
            return text
        latest_probe = None
        for ev in reversed(tool_events):
            if ev.get("tool") == "probe_topic_v2":
                latest_probe = ev.get("result") or {}
                break
        if not latest_probe:
            return text

        metrics = latest_probe.get("metrics") or {}
        pub = metrics.get("pubmed") or {}
        epm = metrics.get("europepmc") or {}
        dedup = metrics.get("dedup_unique")
        strict = metrics.get("strict_count")

        pub_line = f"- PubMed：{self._fmt_count(pub.get('broad'))} / {self._fmt_count(pub.get('meta'))} / {self._fmt_count(pub.get('intervention'))}"
        epm_line = f"- EuropePMC：{self._fmt_count(epm.get('broad'))} / {self._fmt_count(epm.get('meta'))} / {self._fmt_count(epm.get('intervention'))}"
        dedup_line = f"- 去重后候选：{self._fmt_count(dedup)}"
        strict_line = f"- 严格匹配候选：{self._fmt_count(strict)}"

        out = text
        patterns = [
            (r"^- PubMed：.*$", pub_line),
            (r"^- EuropePMC：.*$", epm_line),
            (r"^- 去重后候选：.*$", dedup_line),
            (r"^- 严格匹配候选：.*$", strict_line),
        ]
        for pat, repl in patterns:
            if re.search(pat, out, flags=re.M):
                out = re.sub(pat, repl, out, flags=re.M)
        return out

    def run(
        self,
        user_message: str,
        history: List[Dict[str, Any]],
        *,
        force_deep_probe: bool = True,
        allow_tools: bool = True,
    ) -> Tuple[str, List[Dict[str, Any]], List[Dict[str, Any]]]:
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is missing. Please set environment variables first.")

        prompt = SYSTEM_PROMPT if allow_tools else DISCUSSION_PROMPT
        convo: List[Dict[str, Any]] = [{"role": "system", "content": prompt}]
        trimmed_history = self._trim_history(history)
        convo.extend(trimmed_history)
        convo.append({"role": "user", "content": user_message})

        tool_events: List[Dict[str, Any]] = []
        final_text = ""

        if not allow_tools:
            resp = self.client.chat(convo, [])
            final_text = resp.get("content", "") or ""
            convo.append({"role": "assistant", "content": final_text})
        else:
            for _ in range(self.max_tool_rounds):
                resp = self.client.chat(convo, TOOL_SCHEMAS)
                assistant_msg: Dict[str, Any] = {
                    "role": "assistant",
                    "content": resp.get("content", ""),
                }
                tool_calls = resp.get("tool_calls", [])
                if tool_calls:
                    assistant_msg["tool_calls"] = tool_calls
                convo.append(assistant_msg)

                if not tool_calls:
                    final_text = resp.get("content", "") or ""
                    break

                for tc in tool_calls:
                    tool_id = tc.get("id", "")
                    fn = (tc.get("function") or {}).get("name", "")
                    raw_args = (tc.get("function") or {}).get("arguments", "")
                    args = self._safe_json_loads(raw_args)

                    result = self._execute_tool(fn, args)
                    tool_events.append({"tool": fn, "args": args, "result": result})

                    convo.append(
                        {
                            "role": "tool",
                            "tool_call_id": tool_id,
                            "name": fn,
                            "content": json.dumps(result, ensure_ascii=False),
                        }
                    )
            else:
                final_text = "达到最大工具调用轮次，已停止。请缩小问题范围后重试。"

        used_deep_probe = any(ev.get("tool") == "deep_probe_topic_v2" for ev in tool_events)
        if force_deep_probe and allow_tools and (not used_deep_probe):
            forced = self._execute_tool(
                "deep_probe_topic_v2",
                {
                    "topic_text": user_message,
                    "from_year": settings.default_from_year,
                    "top_n": settings.default_top_n,
                    "analysis_mode": settings.default_analysis_mode,
                },
            )
            tool_events.append(
                {
                    "tool": "deep_probe_topic_v2",
                    "args": {
                        "topic_text": user_message,
                        "from_year": settings.default_from_year,
                        "top_n": settings.default_top_n,
                        "analysis_mode": settings.default_analysis_mode,
                    },
                    "result": forced,
                }
            )
            if forced.get("ok"):
                final_text = str(forced.get("report_markdown", "")).strip() or final_text
            elif not final_text:
                final_text = "深度流程执行失败，请重试。"
        elif force_deep_probe and allow_tools:
            for ev in reversed(tool_events):
                if ev.get("tool") != "deep_probe_topic_v2":
                    continue
                result = ev.get("result") or {}
                if result.get("ok") and result.get("report_markdown"):
                    final_text = str(result.get("report_markdown", "")).strip()
                    break

        if not final_text:
            final_text = "未生成最终文本结论，请重试。"

        # Ensure key numeric lines always reflect tool outputs exactly.
        if allow_tools:
            final_text = self._enforce_probe_numbers(final_text, tool_events)

        updated_history = [m for m in convo if m.get("role") != "system"]
        updated_history = self._trim_history(updated_history, max_messages=20)
        return final_text, updated_history, tool_events
