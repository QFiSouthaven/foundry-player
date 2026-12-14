"""
Foundry Conductor - Mock LM Studio server for the self-test
============================================================
Scripts one fake model ("mock-conductor") that behaves differently per
mission so `conductor.py --selftest` can prove the ENTIRE pipeline -
queue -> agent loop -> machine verification -> heal cycle -> honest
failure -> reports -> dashboard -> shared memory - with no LLM running.

Scenarios (detected from the mission prompt):
  alpha : writes the right file first try            -> PASS, 0 heals
  beta  : writes the WRONG content first, fixes it
          after the verification-failed heal message -> PASS, 1 heal
  gamma : never writes the right content             -> honest FAIL
  delta : no tools needed, just acknowledges         -> PASS_UNVERIFIED

Pure standard library.
"""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODEL_ID = "mock-conductor"


def _reply(messages):
    first_user = next((m for m in messages if m.get("role") == "user"), {})
    prompt = str(first_user.get("content", "")).lower()
    heal_attempts = sum(1 for m in messages
                        if m.get("role") == "user"
                        and "MISSION VERIFICATION FAILED" in str(m.get("content", "")))
    tools_used = sum(1 for m in messages if m.get("role") == "tool")

    if "delta" in prompt:
        return {"role": "assistant",
                "content": "Noted for the record. Nothing needed building."}

    if "alpha" in prompt:
        fname, content = "brief.txt", "MISSION-ALPHA-DONE"
    elif "beta" in prompt:
        fname = "beta.txt"
        content = "WRONG-FIRST-TRY" if heal_attempts == 0 else "BETA-FIXED"
    elif "gamma" in prompt:
        fname, content = "gamma.txt", "STILL-WRONG"
    else:
        return {"role": "assistant",
                "content": "MISSION-ACCOMPLISHED: generic completion (no scenario matched)."}

    # one fs_write per cycle, then a final answer
    if tools_used < heal_attempts + 1:
        return {
            "role": "assistant",
            "content": None,
            "tool_calls": [{
                "id": f"call_{tools_used + 1}", "type": "function",
                "function": {"name": "fs_write",
                             "arguments": json.dumps({"path": fname, "content": content})},
            }],
        }
    return {"role": "assistant",
            "content": f"MISSION-ACCOMPLISHED: wrote {fname} (cycle {heal_attempts})."}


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
            self._send_json({"object": "list", "data": [{"id": MODEL_ID, "object": "model"}]})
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
        msg = _reply(payload.get("messages", []))
        self._send_json({
            "id": "chatcmpl-mock", "object": "chat.completion", "model": MODEL_ID,
            "choices": [{"index": 0, "message": msg, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        })


def make_mock_server():
    """Returns (server, port) bound to an ephemeral port on 127.0.0.1."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), MockHandler)
    return server, server.server_address[1]


if __name__ == "__main__":
    srv, port = make_mock_server()
    print(f"Mock mission server on http://127.0.0.1:{port}/v1  (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
