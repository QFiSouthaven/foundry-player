"""
Foundry Conductor - MCP Server (stdio)
=======================================
Lets your AnythingLLM @agent (or any MCP client) talk to the Conductor's
mission queue. The local model can QUEUE work for your strongest setup to
execute later, check on progress, and read finished reports - all from chat.

Registered in:
  %APPDATA%\\anythingllm-desktop\\storage\\plugins\\anythingllm_mcp_servers.json

Tools:
  mission_submit  - queue a mission (goal + optional acceptance criteria)
  mission_list    - queue + recent results at a glance
  mission_result  - full report of a finished mission
  mission_cancel  - remove a queued mission

The queue is just files in missions/ next to this script; the Conductor
(conductor.py / run_conductor.bat) is the process that actually executes
missions against LM Studio. This server never calls a model itself.

Protocol: JSON-RPC 2.0, newline-delimited, over stdin/stdout (MCP stdio).
Pure standard library.  Self test:  python mcp_server.py --selftest
"""

import json
import os
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import conductor as core  # noqa: E402

SERVER_INFO = {"name": "foundry-conductor", "version": "1.0.0"}
SUPPORTED_PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")

TOOLS = [
    {
        "name": "mission_submit",
        "description": ("Queue a mission for the Foundry Conductor to execute later with the "
                        "local LLM. Use for multi-step work that should run unattended and be "
                        "machine-verified. Criteria is an optional JSON array string of checks: "
                        "{\"check\":\"file_exists\",\"path\":...}, "
                        "{\"check\":\"file_contains\",\"path\":...,\"text\":...}, "
                        "{\"check\":\"file_min_bytes\",\"path\":...,\"bytes\":N}, "
                        "{\"check\":\"answer_contains\",\"text\":...}."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "goal": {"type": "string", "description": "What the mission must accomplish"},
                "name": {"type": "string", "description": "Short mission name (optional)"},
                "criteria": {"type": "string",
                             "description": "JSON array of acceptance checks (optional)"},
                "not_before": {"type": "string",
                               "description": "Earliest start, ISO local time, e.g. 2026-08-02T06:00 (optional)"},
            },
            "required": ["goal"],
        },
    },
    {
        "name": "mission_list",
        "description": "List queued, running, and recently finished Conductor missions with verdicts.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "mission_result",
        "description": "Get the full report of a finished mission by name (verdict, checks, final answer).",
        "inputSchema": {
            "type": "object",
            "properties": {"name": {"type": "string", "description": "The mission name"}},
            "required": ["name"],
        },
    },
    {
        "name": "mission_cancel",
        "description": "Remove a queued (not yet started) mission from the Conductor inbox by name.",
        "inputSchema": {
            "type": "object",
            "properties": {"name": {"type": "string", "description": "The mission name"}},
            "required": ["name"],
        },
    },
]


def log(msg):
    """MCP rule: stdout is the protocol channel. All logging goes to stderr."""
    print(f"[foundry-conductor] {msg}", file=sys.stderr, flush=True)


# ---------------------------------------------------------------------------
# Tool implementations (all return plain strings; errors start with ERROR:)
# ---------------------------------------------------------------------------

def t_mission_submit(goal="", name="", criteria="", not_before=""):
    if not str(goal).strip():
        return "ERROR: 'goal' is required."
    crit = None
    if str(criteria).strip():
        try:
            crit = json.loads(criteria)
        except json.JSONDecodeError as e:
            return f"ERROR: 'criteria' is not valid JSON: {e}"
    try:
        path = core.submit_mission(goal, name=name or None, criteria=crit,
                                   not_before=not_before or None)
    except core.MissionError as e:
        return f"ERROR: {e}"
    return (f"OK: mission queued as {path.name}. The Conductor will execute it the next time "
            "it processes the queue (the human runs run_conductor.bat, or it is already watching). "
            "Check progress later with mission_list or mission_result.")


def _recent_bundles(limit=8):
    core.ensure_dirs()
    bundles = sorted((p for root in (core.done(), core.failed())
                      for p in root.iterdir() if p.is_dir()),
                     key=lambda p: p.name, reverse=True)
    return bundles[:limit]


def _bundle_verdict(bundle):
    rj = bundle / "report.json"
    if rj.exists():
        try:
            return json.loads(rj.read_text(encoding="utf-8")).get("verdict", "?")
        except (json.JSONDecodeError, OSError):
            pass
    return "?"


def t_mission_list():
    core.ensure_dirs()
    lines = ["QUEUED:"]
    queued = sorted(p for p in core.inbox().iterdir() if p.is_file())
    if not queued:
        lines.append("  (inbox is empty)")
    for f in queued:
        try:
            m = core.parse_mission_file(f)
            state = "ready" if core.eligible(m) else f"waiting until {m['not_before']}"
            lines.append(f"  - {m['name']}  ({state})")
        except core.MissionError as e:
            lines.append(f"  - {f.name}  (INVALID: {e})")
    run_now = sorted(p for p in core.running().iterdir() if p.is_file())
    if run_now:
        lines.append("RUNNING NOW:")
        for f in run_now:
            lines.append(f"  - {f.name}")
    lines.append("RECENT RESULTS (newest first):")
    recents = _recent_bundles()
    if not recents:
        lines.append("  (no missions finished yet)")
    for b in recents:
        name = "__".join(b.name.split("__")[1:]) or b.name
        lines.append(f"  - [{_bundle_verdict(b)}] {name}  ({b.name.split('__')[0]})")
    return "\n".join(lines)


def _find_bundles(name):
    core.ensure_dirs()
    hits = [d for root in (core.done(), core.failed())
            for d in root.iterdir() if d.is_dir() and f"__{name}" in d.name]
    return sorted(hits, key=lambda d: d.name, reverse=True)


def t_mission_result(name=""):
    clean = core.sanitize_name(name)
    if not clean or clean == "mission" and not str(name).strip():
        return "ERROR: 'name' is required."
    bundles = _find_bundles(clean)
    if not bundles:
        queued = [f.name for f in core.inbox().iterdir() if clean in f.name]
        active = [f.name for f in core.running().iterdir() if clean in f.name]
        if active:
            return f"Mission '{clean}' is RUNNING right now. Ask again in a little while."
        if queued:
            return (f"Mission '{clean}' is still QUEUED ({queued[0]}). It runs when the "
                    "Conductor next processes the queue.")
        return (f"No result found for '{clean}'. Use mission_list to see what exists, "
                "or mission_submit to queue it.")
    report = bundles[0] / "report.md"
    if report.exists():
        return report.read_text(encoding="utf-8", errors="replace")
    return f"ERROR: bundle {bundles[0].name} exists but its report.md is missing."


def t_mission_cancel(name=""):
    clean = core.sanitize_name(name)
    if not str(name).strip():
        return "ERROR: 'name' is required."
    core.ensure_dirs()
    matches = [f for f in core.inbox().iterdir() if f.is_file() and clean in f.name]
    if not matches:
        return f"ERROR: no queued mission matching '{clean}' in the inbox."
    for f in matches:
        f.unlink()
    return "OK: cancelled " + ", ".join(f.name for f in matches)


HANDLERS = {
    "mission_submit": t_mission_submit,
    "mission_list": t_mission_list,
    "mission_result": t_mission_result,
    "mission_cancel": t_mission_cancel,
}


# ---------------------------------------------------------------------------
# MCP plumbing (mirrors the proven foundry-harness server exactly)
# ---------------------------------------------------------------------------

def handle(request):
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
        return ok({"protocolVersion": proto, "capabilities": {"tools": {}},
                   "serverInfo": SERVER_INFO})

    if method in ("notifications/initialized", "notifications/cancelled"):
        return None

    if method == "ping":
        return ok({})

    if method == "tools/list":
        return ok({"tools": TOOLS})

    if method == "tools/call":
        name = params.get("name", "")
        args = params.get("arguments") or {}
        log(f"tool call: {name}")
        fn = HANDLERS.get(name)
        if fn is None:
            result = f"ERROR: unknown tool '{name}'. Available: " + ", ".join(HANDLERS)
        else:
            try:
                result = fn(**args) if args else fn()
            except TypeError as e:
                result = f"ERROR: bad arguments for '{name}': {e}"
            except Exception as e:  # noqa: BLE001
                result = f"ERROR: {type(e).__name__}: {e}"
        return ok({"content": [{"type": "text", "text": result}],
                   "isError": result.startswith("ERROR:")})

    if req_id is not None:
        return err(-32601, f"Method not found: {method}")
    return None


def serve():
    core.ensure_dirs()
    log(f"ready. missions={core.MISSIONS_ROOT}")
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
            response = handle(request)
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

    print("Conductor MCP server self-test")
    print("=" * 40)
    tmp = Path(tempfile.mkdtemp(prefix="conductor_mcp_selftest_"))
    env = dict(os.environ)
    env["CONDUCTOR_MISSIONS_DIR"] = str(tmp / "missions")
    env["CONDUCTOR_DASHBOARD"] = str(tmp / "dashboard.html")
    env["CONDUCTOR_RUNS_DIR"] = str(tmp / "runs")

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

    def text_of(resp):
        return resp.get("result", {}).get("content", [{}])[0].get("text", "")

    results = []

    def check(label, ok):
        results.append(ok)
        print(f"  [{'PASS' if ok else 'FAIL'}] {label}")

    try:
        r = rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                 "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                            "clientInfo": {"name": "selftest", "version": "0"}}})
        check("initialize handshake",
              r.get("result", {}).get("serverInfo", {}).get("name") == "foundry-conductor")
        rpc({"jsonrpc": "2.0", "method": "notifications/initialized"})

        r = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = {t["name"] for t in r.get("result", {}).get("tools", [])}
        check("tools/list returns the 4 mission tools",
              names == {"mission_submit", "mission_list", "mission_result", "mission_cancel"})

        r = rpc({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                 "params": {"name": "mission_submit",
                            "arguments": {"goal": "Write hello.md saying hi",
                                          "name": "hello-mission",
                                          "criteria": "[{\"check\":\"file_exists\",\"path\":\"hello.md\"}]"}}})
        check("mission_submit queues a mission", text_of(r).startswith("OK:"))
        queued = list((tmp / "missions" / "inbox").glob("*hello-mission*"))
        check("mission file landed in the inbox", len(queued) == 1)

        r = rpc({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                 "params": {"name": "mission_list", "arguments": {}}})
        check("mission_list shows the queued mission", "hello-mission" in text_of(r))

        r = rpc({"jsonrpc": "2.0", "id": 5, "method": "tools/call",
                 "params": {"name": "mission_result", "arguments": {"name": "hello-mission"}}})
        check("mission_result reports it is still queued", "QUEUED" in text_of(r))

        r = rpc({"jsonrpc": "2.0", "id": 6, "method": "tools/call",
                 "params": {"name": "mission_submit",
                            "arguments": {"goal": "bad criteria", "criteria": "{not json"}}})
        check("bad criteria rejected honestly", text_of(r).startswith("ERROR:"))

        r = rpc({"jsonrpc": "2.0", "id": 7, "method": "tools/call",
                 "params": {"name": "mission_cancel", "arguments": {"name": "hello-mission"}}})
        check("mission_cancel removes it", text_of(r).startswith("OK:")
              and not list((tmp / "missions" / "inbox").glob("*hello-mission*")))

        r = rpc({"jsonrpc": "2.0", "id": 8, "method": "nonsense/method"})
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
