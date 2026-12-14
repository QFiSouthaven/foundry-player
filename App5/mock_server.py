"""
Foundry Harness - Mock OpenAI-compatible server
================================================
A tiny local stand-in for LM Studio used by `harness.py --selftest`.
It scripts two conversations so the ENTIRE agent loop can be proven
end-to-end without any LLM running:

  model "mock-native" : replies with real OpenAI tool_calls
                        (fs_write -> fs_read -> final answer)
  model "mock-text"   : replies with fenced ```tool blocks
                        (fs_write -> final answer)

Also serves /page (a small HTML page) to test web_fetch.
Pure standard library.
"""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAGE_HTML = """<!doctype html>
<html><head><title>t</title><style>body{color:red}</style>
<script>console.log('ignore me')</script></head>
<body><h1>Local page for harness test</h1><p>web fetch is working.</p></body></html>"""


def _native_reply(messages):
    """Scripted native tool-calling conversation, driven by how many tool results exist."""
    tool_results = [m for m in messages if m.get("role") == "tool"]
    if len(tool_results) == 0:
        return {
            "role": "assistant",
            "content": None,
            "tool_calls": [{
                "id": "call_1", "type": "function",
                "function": {"name": "fs_write",
                             "arguments": json.dumps({"path": "hello.txt",
                                                      "content": "hello from selftest"})},
            }],
        }
    if len(tool_results) == 1:
        return {
            "role": "assistant",
            "content": None,
            "tool_calls": [{
                "id": "call_2", "type": "function",
                "function": {"name": "fs_read",
                             "arguments": json.dumps({"path": "hello.txt"})},
            }],
        }
    return {"role": "assistant",
            "content": "SELFTEST-OK: I wrote hello.txt and read it back successfully."}


def _text_reply(messages):
    """Scripted text-protocol conversation, driven by TOOL RESULT messages."""
    got_result = any(m.get("role") == "user" and str(m.get("content", "")).startswith("TOOL RESULT")
                     for m in messages)
    if not got_result:
        return {"role": "assistant", "content":
                'I will create the file now.\n```tool\n'
                '{"tool": "fs_write", "args": {"path": "fallback.txt", "content": "fallback works"}}\n'
                '```'}
    return {"role": "assistant",
            "content": "SELFTEST-OK: fallback.txt created via the text tool protocol."}


class MockHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # silence request logging
        pass

    def _send_json(self, obj, code=200):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.endswith("/models"):
            self._send_json({"object": "list",
                             "data": [{"id": "mock-native", "object": "model"},
                                      {"id": "mock-text", "object": "model"}]})
        elif self.path == "/page":
            body = PAGE_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self._send_json({"error": "not found"}, 404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except json.JSONDecodeError:
            self._send_json({"error": "bad json"}, 400)
            return
        if not self.path.endswith("/chat/completions"):
            self._send_json({"error": "not found"}, 404)
            return
        model = payload.get("model", "")
        messages = payload.get("messages", [])
        msg = _text_reply(messages) if model == "mock-text" else _native_reply(messages)
        self._send_json({
            "id": "chatcmpl-mock", "object": "chat.completion", "model": model,
            "choices": [{"index": 0, "message": msg, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        })


def make_mock_server():
    """Returns (server, port) bound to an ephemeral port on 127.0.0.1."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), MockHandler)
    return server, server.server_address[1]


if __name__ == "__main__":
    srv, port = make_mock_server()
    print(f"Mock OpenAI server on http://127.0.0.1:{port}/v1  (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
