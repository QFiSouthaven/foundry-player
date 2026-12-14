"""OpenAI-compatible Chat Completions client (stdlib only).

Works against OpenAI, OpenRouter, Azure (with base_url), Ollama, LM Studio,
or any other /v1/chat/completions endpoint. Streams SSE when the server does;
falls back to plain JSON transparently.
"""
from __future__ import annotations

import json
import time
import urllib.request
import urllib.error


class ModelError(RuntimeError):
    pass


class ModelClient:
    def __init__(self, base_url: str, api_key: str = "", timeout: int = 300):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout

    def chat(self, model: str, messages: list, tools: list | None = None,
             stream_cb=None, reasoning_effort: str = "", temperature=None) -> dict:
        """Returns {"content": str, "tool_calls": [...], "usage": {...}}."""
        body = {"model": model, "messages": messages, "stream": stream_cb is not None}
        if tools:
            body["tools"] = tools
        if reasoning_effort:
            body["reasoning_effort"] = reasoning_effort
        if temperature is not None:
            body["temperature"] = temperature
        data = json.dumps(body).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        url = self.base_url + "/chat/completions"

        last_err = None
        for attempt in range(3):
            req = urllib.request.Request(url, data=data, headers=headers, method="POST")
            try:
                resp = urllib.request.urlopen(req, timeout=self.timeout)
                ctype = resp.headers.get("Content-Type", "")
                if "text/event-stream" in ctype:
                    return self._read_sse(resp, stream_cb)
                payload = json.loads(resp.read().decode("utf-8"))
                return self._from_json(payload, stream_cb)
            except urllib.error.HTTPError as e:
                detail = ""
                try:
                    detail = e.read().decode("utf-8", "replace")[:500]
                except Exception:
                    pass
                if e.code in (429, 500, 502, 503, 504) and attempt < 2:
                    time.sleep(1.5 * (attempt + 1))
                    last_err = f"HTTP {e.code}: {detail}"
                    continue
                raise ModelError(f"model request failed (HTTP {e.code}): {detail}") from None
            except urllib.error.URLError as e:
                raise ModelError(
                    f"cannot reach model endpoint {url} ({e.reason}). "
                    f"Check base_url / that your provider (e.g. Ollama) is running.") from None
        raise ModelError(f"model request failed after retries: {last_err}")

    # ------------------------------------------------------------------
    def _from_json(self, payload: dict, stream_cb) -> dict:
        if "error" in payload:
            raise ModelError(str(payload["error"]))
        choice = (payload.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        content = msg.get("content") or ""
        if content and stream_cb:
            stream_cb(content)
        return {
            "content": content,
            "tool_calls": msg.get("tool_calls") or [],
            "usage": payload.get("usage") or {},
        }

    def _read_sse(self, resp, stream_cb) -> dict:
        content_parts: list[str] = []
        tool_calls: dict[int, dict] = {}
        usage: dict = {}
        buffer = b""
        while True:
            chunk = resp.read(4096)
            if not chunk:
                break
            buffer += chunk
            while b"\n" in buffer:
                line, buffer = buffer.split(b"\n", 1)
                line = line.strip()
                if not line.startswith(b"data:"):
                    continue
                payload = line[5:].strip()
                if payload == b"[DONE]":
                    continue
                try:
                    obj = json.loads(payload.decode("utf-8"))
                except Exception:
                    continue
                if obj.get("usage"):
                    usage = obj["usage"]
                for choice in obj.get("choices") or []:
                    delta = choice.get("delta") or {}
                    piece = delta.get("content")
                    if piece:
                        content_parts.append(piece)
                        if stream_cb:
                            stream_cb(piece)
                    for tc in delta.get("tool_calls") or []:
                        idx = tc.get("index", 0)
                        slot = tool_calls.setdefault(idx, {
                            "id": "", "type": "function",
                            "function": {"name": "", "arguments": ""}})
                        if tc.get("id"):
                            slot["id"] = tc["id"]
                        fn = tc.get("function") or {}
                        if fn.get("name"):
                            slot["function"]["name"] += fn["name"]
                        if fn.get("arguments"):
                            slot["function"]["arguments"] += fn["arguments"]
        calls = [tool_calls[i] for i in sorted(tool_calls)]
        for i, c in enumerate(calls):
            if not c["id"]:
                c["id"] = f"call_{i}"
        return {"content": "".join(content_parts), "tool_calls": calls, "usage": usage}
