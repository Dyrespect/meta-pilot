from __future__ import annotations

import json
from typing import Any, Dict, List

import requests

from .config import settings


class LLMClient:
    def __init__(self) -> None:
        self.base_url = self._normalize_base_url(settings.openai_base_url)
        self.api_key = settings.openai_api_key
        self.model = settings.openai_model
        self.wire_api = settings.openai_wire_api
        self.temperature = settings.temperature
        self.reasoning_effort = settings.openai_reasoning_effort

    @staticmethod
    def _normalize_base_url(base: str) -> str:
        base = (base or "").strip().rstrip("/")
        if not base:
            return "https://api.openai.com/v1"
        if not base.endswith("/v1"):
            return base + "/v1"
        return base

    def _headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def chat(
        self,
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
        *,
        timeout_sec: int | None = None,
    ) -> Dict[str, Any]:
        if self.wire_api == "responses":
            return self._responses_chat(messages, tools, timeout_sec=timeout_sec)
        return self._chat_completions(messages, tools, timeout_sec=timeout_sec)

    def _chat_completions(
        self,
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
        *,
        timeout_sec: int | None = None,
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
        }
        if self.reasoning_effort:
            payload["reasoning_effort"] = self.reasoning_effort
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        resp = requests.post(
            f"{self.base_url}/chat/completions",
            headers=self._headers(),
            data=json.dumps(payload, ensure_ascii=False),
            timeout=int(timeout_sec or 120),
        )
        resp.raise_for_status()
        data = resp.json()
        if not data.get("choices"):
            raise RuntimeError(f"No choices in LLM response: {data}")

        msg = data["choices"][0]["message"]
        # Normalize content across providers
        content = msg.get("content", "")
        if isinstance(content, list):
            # Some providers return array of content blocks.
            text_parts = []
            for block in content:
                if isinstance(block, dict) and block.get("type") == "text":
                    text_parts.append(block.get("text", ""))
            content = "\n".join([x for x in text_parts if x])
        if content is None:
            content = ""

        return {
            "content": content,
            "tool_calls": msg.get("tool_calls", []) or [],
            "raw": data,
        }

    @staticmethod
    def _tool_schema_for_responses(tools: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for t in tools or []:
            if t.get("type") == "function":
                fn = t.get("function", {}) or {}
                out.append(
                    {
                        "type": "function",
                        "name": fn.get("name", ""),
                        "description": fn.get("description", ""),
                        "parameters": fn.get("parameters", {}),
                    }
                )
        return out

    @staticmethod
    def _messages_for_responses(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        converted: List[Dict[str, Any]] = []
        for m in messages or []:
            role = m.get("role")
            content = m.get("content", "")
            if role in {"system", "user"}:
                converted.append({"role": role, "content": content or ""})
                continue
            if role == "assistant":
                tool_calls = m.get("tool_calls") or []
                if tool_calls:
                    for tc in tool_calls:
                        fn = tc.get("function") or {}
                        args = fn.get("arguments", "{}")
                        if not isinstance(args, str):
                            args = json.dumps(args, ensure_ascii=False)
                        cid = tc.get("id") or ""
                        converted.append(
                            {
                                "type": "function_call",
                                "call_id": cid,
                                "name": fn.get("name", ""),
                                "arguments": args,
                            }
                        )
                elif content:
                    converted.append({"role": "assistant", "content": content})
                continue
            if role == "tool":
                call_id = m.get("tool_call_id")
                if call_id:
                    converted.append(
                        {
                            "type": "function_call_output",
                            "call_id": call_id,
                            "output": content or "",
                        }
                    )
                else:
                    converted.append(
                        {
                            "role": "assistant",
                            "content": f"Tool output: {content or ''}",
                        }
                    )
        return converted

    @staticmethod
    def _extract_text_from_output(data: Dict[str, Any]) -> str:
        if isinstance(data.get("output_text"), str) and data.get("output_text"):
            return data["output_text"]
        texts: List[str] = []
        for item in data.get("output", []) or []:
            if item.get("type") == "message":
                for c in item.get("content", []) or []:
                    if c.get("type") in {"output_text", "text"}:
                        t = c.get("text", "")
                        if isinstance(t, str) and t:
                            texts.append(t)
        return "\n".join(texts).strip()

    @staticmethod
    def _extract_tool_calls_from_output(data: Dict[str, Any]) -> List[Dict[str, Any]]:
        calls: List[Dict[str, Any]] = []
        for item in data.get("output", []) or []:
            t = item.get("type")
            if t not in {"function_call", "tool_call"}:
                continue
            name = item.get("name") or (item.get("function") or {}).get("name", "")
            arguments = item.get("arguments")
            if arguments is None:
                arguments = (item.get("function") or {}).get("arguments", "{}")
            if not isinstance(arguments, str):
                arguments = json.dumps(arguments, ensure_ascii=False)
            cid = item.get("call_id") or item.get("id") or ""
            calls.append(
                {
                    "id": cid,
                    "type": "function",
                    "function": {
                        "name": name,
                        "arguments": arguments,
                    },
                }
            )
        return calls

    def _responses_chat(
        self,
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
        *,
        timeout_sec: int | None = None,
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "model": self.model,
            "input": self._messages_for_responses(messages),
            "temperature": self.temperature,
        }
        if self.reasoning_effort:
            payload["reasoning"] = {"effort": self.reasoning_effort}
        rtools = self._tool_schema_for_responses(tools)
        if rtools:
            payload["tools"] = rtools

        resp = requests.post(
            f"{self.base_url}/responses",
            headers=self._headers(),
            data=json.dumps(payload, ensure_ascii=False),
            timeout=int(timeout_sec or 120),
        )
        resp.raise_for_status()
        data = resp.json()
        return {
            "content": self._extract_text_from_output(data),
            "tool_calls": self._extract_tool_calls_from_output(data),
            "raw": data,
        }
