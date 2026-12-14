"""Run codexclone itself as an MCP server (stdio) exposing `codex_exec`."""
from __future__ import annotations

import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path

from . import config as cfgmod, exec_mode


TOOLS = [{
    "name": "codex_exec",
    "description": "Run the codexclone coding agent non-interactively on a prompt "
                   "in a given directory and return its final message.",
    "inputSchema": {
        "type": "object",
        "properties": {
            "prompt": {"type": "string"},
            "cwd": {"type": "string", "description": "Working directory (optional)"},
            "model": {"type": "string", "description": "Override model (optional)"}},
        "required": ["prompt"]},
}]


def serve() -> int:
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        try:
            msg = json.loads(raw)
        except Exception:
            continue
        mid = msg.get("id")
        method = msg.get("method", "")

        def reply(result=None, error=None):
            if mid is None:
                return
            out = {"jsonrpc": "2.0", "id": mid}
            if error:
                out["error"] = {"code": -32000, "message": error}
            else:
                out["result"] = result
            sys.stdout.write(json.dumps(out) + "\n")
            sys.stdout.flush()

        if method == "initialize":
            reply({"protocolVersion": "2025-06-18",
                   "capabilities": {"tools": {}},
                   "serverInfo": {"name": "codexclone", "version": "0.1.0"}})
        elif method == "notifications/initialized":
            pass
        elif method == "tools/list":
            reply({"tools": TOOLS})
        elif method == "tools/call":
            params = msg.get("params") or {}
            args = params.get("arguments") or {}
            if params.get("name") != "codex_exec":
                reply(error=f"unknown tool {params.get('name')}")
                continue
            cfg = cfgmod.load()
            if args.get("model"):
                cfg.data["model"] = args["model"]
            if args.get("cwd"):
                cfg.cwd = Path(args["cwd"])
            cfg.data["approval_policy"] = "never"  # non-interactive
            buf = io.StringIO()
            import tempfile
            with tempfile.NamedTemporaryFile("r", suffix=".txt", delete=False) as tf:
                out_path = tf.name
            try:
                with redirect_stdout(buf):
                    exec_mode.run(cfg, args.get("prompt", ""),
                                  json_mode=True, output_last=out_path)
                final = Path(out_path).read_text(encoding="utf-8")
            except Exception as e:
                reply(error=str(e))
                continue
            finally:
                try:
                    Path(out_path).unlink()
                except OSError:
                    pass
            reply({"content": [{"type": "text", "text": final or "(no output)"}],
                   "isError": False})
        elif method == "ping":
            reply({})
        else:
            reply(error=f"method not supported: {method}")
    return 0
