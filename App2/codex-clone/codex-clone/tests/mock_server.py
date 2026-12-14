"""Scripted OpenAI-compatible mock server for E2E tests.

Each request pops the next scripted step. Steps are computed from the incoming
messages so resumed sessions get sensible continuations.
"""
from __future__ import annotations

import json
import shutil
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

# Cross-platform: Windows installs usually have "python" but not "python3".
PYCMD = "python3" if shutil.which("python3") else "python"

PATCH = """*** Begin Patch
*** Add File: hello.py
+GREETING = "hi from codexclone"
+
+def main():
+    print(GREETING)
+
+if __name__ == "__main__":
+    main()
*** End Patch"""

UPDATE_PATCH = """*** Begin Patch
*** Update File: hello.py
@@
-GREETING = "hi from codexclone"
+GREETING = "hi from codexclone v2"
*** End Patch"""


def _tool_call(name: str, args: dict, call_id: str = "call_1"):
    return {"id": call_id, "type": "function",
            "function": {"name": name, "arguments": json.dumps(args)}}


class Handler(BaseHTTPRequestHandler):
    request_log: list[dict] = []

    def log_message(self, *a):  # silence
        pass

    def do_POST(self):
        if not self.path.endswith("/chat/completions"):
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length) or b"{}")
        Handler.request_log.append(body)
        msg = self._route(body)
        payload = {"id": "mock", "object": "chat.completion",
                   "model": body.get("model", "mock"),
                   "choices": [{"index": 0, "message": msg,
                                "finish_reason": "tool_calls" if msg.get("tool_calls") else "stop"}],
                   "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}}
        data = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _route(self, body: dict) -> dict:
        msgs = body.get("messages", [])
        tool_results = [m for m in msgs if m.get("role") == "tool"]
        users = [m for m in msgs if m.get("role") == "user"]
        last_user = ""
        if users:
            c = users[-1].get("content")
            last_user = c if isinstance(c, str) else json.dumps(c)

        if "Summarize this coding session" in (msgs[0].get("content") or ""):
            return {"role": "assistant", "content": "Summary: created hello.py."}

        if "rigorous code reviewer" in (msgs[0].get("content") or ""):
            return {"role": "assistant",
                    "content": "P1 mock-review-finding: patch looks consistent."}

        if "make it say v2" in last_user:  # resume scenario
            last_user_idx = max(i for i, m in enumerate(msgs)
                                if m.get("role") == "user")
            fresh_tools = [m for m in msgs[last_user_idx:] if m.get("role") == "tool"]
            if not fresh_tools:
                return {"role": "assistant", "content": None,
                        "tool_calls": [_tool_call("apply_patch", {"input": UPDATE_PATCH})]}
            return {"role": "assistant",
                    "content": "Updated hello.py greeting to v2 and verified."}

        # main scenario: create -> run -> finish
        n = len(tool_results)
        if n == 0:
            return {"role": "assistant", "content": None,
                    "tool_calls": [_tool_call("update_plan", {"plan": [
                        {"step": "create hello.py", "status": "in_progress"},
                        {"step": "run it", "status": "pending"}]}, "call_0"),
                        _tool_call("apply_patch", {"input": PATCH})]}
        if n <= 2:
            return {"role": "assistant", "content": None,
                    "tool_calls": [_tool_call("shell", {"command": f"{PYCMD} hello.py"})]}
        return {"role": "assistant",
                "content": "Done: created hello.py and verified it prints the greeting."}


def start(port: int = 8377) -> HTTPServer:
    server = HTTPServer(("127.0.0.1", port), Handler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    return server


if __name__ == "__main__":
    start()
    print("mock server on :8377 — Ctrl+C to stop")
    threading.Event().wait()
