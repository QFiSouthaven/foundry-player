"""
Foundry Harness - MCP Server (stdio)
=====================================
Exposes the SAME toolbox to AnythingLLM (and any other MCP client) over the
Model Context Protocol. Registered in:

  %APPDATA%\\anythingllm-desktop\\storage\\plugins\\anythingllm_mcp_servers.json

AnythingLLM starts this automatically when you open Agent Skills or use @agent.
Because it shares the workspace + memory ledger with harness.py, your @agent
in AnythingLLM and your standalone harness see the same files and memories.

Environment variables (set in the mcp_servers json):
  HARNESS_WORKSPACE    - folder tools operate in  (default: <this dir>/workspace)
  HARNESS_MEMORY_DIR   - memory ledger folder     (default: <this dir>/memory)
  HARNESS_ALLOW_SHELL  - "true" to enable shell_run (default: false for safety)

Protocol: JSON-RPC 2.0, newline-delimited, over stdin/stdout (MCP stdio transport).
Only Tools are exposed (AnythingLLM supports tools only). Pure standard library.

Self test:  python mcp_server.py --selftest
"""

import json
import os
import sys
from pathlib import Path

from toolbox import Toolbox, mcp_tools

SCRIPT_DIR = Path(__file__).resolve().parent
SERVER_INFO = {"name": "foundry-harness", "version": "1.0.0"}
SUPPORTED_PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")


def log(msg):
    """MCP rule: stdout is the protocol channel. All logging goes to stderr."""
    print(f"[foundry-harness] {msg}", file=sys.stderr, flush=True)


def make_toolbox():
    workspace = os.environ.get("HARNESS_WORKSPACE") or str(SCRIPT_DIR / "workspace")
    memory_dir = os.environ.get("HARNESS_MEMORY_DIR") or str(SCRIPT_DIR / "memory")
    allow_shell = os.environ.get("HARNESS_ALLOW_SHELL", "false").strip().lower() in ("1", "true", "yes")
    return Toolbox(workspace, memory_dir=memory_dir, allow_shell=allow_shell, shell_approver=None)


def handle(request, box):
    """Returns a JSON-RPC response dict, or None for notifications."""
    method = request.get("method", "")
    req_id = request.get("id")
    params = request.get("params") or {}

    def ok(result):
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    def err(code, message):
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}

    if method == "initialize":
        client_proto = params.get("protocolVersion", "")
        proto = client_proto if client_proto in SUPPORTED_PROTOCOLS else SUPPORTED_PROTOCOLS[-1]
        return ok({
            "protocolVersion": proto,
            "capabilities": {"tools": {}},
            "serverInfo": SERVER_INFO,
        })

    if method in ("notifications/initialized", "notifications/cancelled"):
        return None  # notifications get no response

    if method == "ping":
        return ok({})

    if method == "tools/list":
        return ok({"tools": mcp_tools()})

    if method == "tools/call":
        name = params.get("name", "")
        args = params.get("arguments") or {}
        log(f"tool call: {name}")
        result = box.call(name, args)
        return ok({
            "content": [{"type": "text", "text": result}],
            "isError": result.startswith("ERROR:"),
        })

    if req_id is not None:
        return err(-32601, f"Method not found: {method}")
    return None


def serve():
    box = make_toolbox()
    log(f"ready. workspace={box.workspace} shell={'on' if box.allow_shell else 'off'}")
    stdin = sys.stdin.buffer
    stdout = sys.stdout.buffer
    while True:
        line = stdin.readline()
        if not line:
            log("stdin closed, exiting.")
            break
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            log(f"bad json on stdin: {e}")
            continue
        try:
            response = handle(request, box)
        except Exception as e:  # noqa: BLE001
            response = {"jsonrpc": "2.0", "id": request.get("id"),
                        "error": {"code": -32603, "message": f"internal error: {e}"}}
        if response is not None:
            stdout.write(json.dumps(response, ensure_ascii=False).encode("utf-8") + b"\n")
            stdout.flush()


# ---------------------------------------------------------------------------
# Self test: spawn ourselves as a subprocess and speak MCP to it.
# ---------------------------------------------------------------------------

def selftest():
    import shutil
    import subprocess
    import tempfile

    print("MCP server self-test")
    print("=" * 40)
    tmp = Path(tempfile.mkdtemp(prefix="mcp_selftest_"))
    env = dict(os.environ)
    env["HARNESS_WORKSPACE"] = str(tmp / "ws")
    env["HARNESS_MEMORY_DIR"] = str(tmp / "mem")
    env["HARNESS_ALLOW_SHELL"] = "false"

    proc = subprocess.Popen([sys.executable, str(Path(__file__).resolve())],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, env=env)

    def rpc(obj):
        proc.stdin.write((json.dumps(obj) + "\n").encode("utf-8"))
        proc.stdin.flush()
        if "id" not in obj:
            return None
        line = proc.stdout.readline()
        return json.loads(line.decode("utf-8"))

    results = []

    def check(label, ok):
        results.append(ok)
        print(f"  [{'PASS' if ok else 'FAIL'}] {label}")

    try:
        r = rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                 "params": {"protocolVersion": "2025-03-26",
                            "capabilities": {}, "clientInfo": {"name": "selftest", "version": "0"}}})
        check("initialize handshake", r.get("result", {}).get("serverInfo", {}).get("name") == "foundry-harness")
        rpc({"jsonrpc": "2.0", "method": "notifications/initialized"})

        r = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        tools = r.get("result", {}).get("tools", [])
        names = {t["name"] for t in tools}
        check(f"tools/list returns {len(tools)} tools",
              {"fs_read", "fs_write", "memory_save", "web_fetch"} <= names)

        r = rpc({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                 "params": {"name": "fs_write",
                            "arguments": {"path": "mcp.txt", "content": "written via MCP"}}})
        check("tools/call fs_write succeeds",
              not r.get("result", {}).get("isError", True))

        r = rpc({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                 "params": {"name": "fs_read", "arguments": {"path": "mcp.txt"}}})
        text = r.get("result", {}).get("content", [{}])[0].get("text", "")
        check("tools/call fs_read round trip", text == "written via MCP")

        r = rpc({"jsonrpc": "2.0", "id": 5, "method": "tools/call",
                 "params": {"name": "shell_run", "arguments": {"command": "echo hi"}}})
        text = r.get("result", {}).get("content", [{}])[0].get("text", "")
        check("shell is OFF by default in MCP context", text.startswith("ERROR:"))

        r = rpc({"jsonrpc": "2.0", "id": 6, "method": "nonsense/method"})
        check("unknown method returns JSON-RPC error", "error" in r)
    finally:
        proc.stdin.close()
        proc.wait(timeout=10)
        shutil.rmtree(tmp, ignore_errors=True)

    print("=" * 40)
    passed, total = sum(results), len(results)
    print(f"Result: {passed}/{total} checks passed.")
    return 0 if passed == total else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    serve()
