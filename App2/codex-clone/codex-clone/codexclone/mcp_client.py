"""Minimal MCP stdio client (JSON-RPC 2.0, newline-delimited)."""
from __future__ import annotations

import json
import os
import subprocess
import threading


class MCPServerConn:
    def __init__(self, name: str, command: str, args: list[str], env: dict):
        self.name = name
        full_env = dict(os.environ)
        full_env.update({k: str(v) for k, v in (env or {}).items()})
        self.proc = subprocess.Popen(
            [command] + list(args or []), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, env=full_env, text=True, bufsize=1)
        self._id = 0
        self._lock = threading.Lock()
        self.tools: list[dict] = []
        self._handshake()

    def _rpc(self, method: str, params: dict | None = None, notify: bool = False):
        with self._lock:
            msg = {"jsonrpc": "2.0", "method": method}
            if params is not None:
                msg["params"] = params
            if not notify:
                self._id += 1
                msg["id"] = self._id
            self.proc.stdin.write(json.dumps(msg) + "\n")
            self.proc.stdin.flush()
            if notify:
                return None
            while True:
                line = self.proc.stdout.readline()
                if not line:
                    raise RuntimeError(f"MCP server '{self.name}' closed the pipe")
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if obj.get("id") == self._id:
                    if "error" in obj:
                        raise RuntimeError(str(obj["error"]))
                    return obj.get("result")

    def _handshake(self):
        self._rpc("initialize", {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "codexclone", "version": "0.1.0"}})
        self._rpc("notifications/initialized", {}, notify=True)
        res = self._rpc("tools/list", {}) or {}
        self.tools = res.get("tools", [])

    def call_tool(self, tool: str, arguments: dict) -> str:
        res = self._rpc("tools/call", {"name": tool, "arguments": arguments}) or {}
        parts = []
        for c in res.get("content", []):
            if c.get("type") == "text":
                parts.append(c.get("text", ""))
            else:
                parts.append(json.dumps(c))
        if res.get("isError"):
            return "MCP tool error: " + "\n".join(parts)
        return "\n".join(parts) or json.dumps(res)

    def close(self):
        try:
            self.proc.terminate()
        except Exception:
            pass


class MCPManager:
    """Lazily connects to servers from [mcp_servers] config on first use."""

    def __init__(self, servers_cfg: dict):
        self.cfg = servers_cfg or {}
        self.conns: dict[str, MCPServerConn] = {}
        self.errors: dict[str, str] = {}

    def connect_all(self):
        for name in self.cfg:
            self.get(name)

    def get(self, name: str) -> MCPServerConn | None:
        if name in self.conns:
            return self.conns[name]
        spec = self.cfg.get(name)
        if not spec:
            return None
        try:
            conn = MCPServerConn(name, spec.get("command", ""),
                                 spec.get("args", []), spec.get("env", {}))
            self.conns[name] = conn
            return conn
        except Exception as e:
            self.errors[name] = str(e)
            return None

    def tool_schemas(self) -> list[dict]:
        """Expose MCP tools as OpenAI function tools named mcp__server__tool."""
        out = []
        for name, conn in self.conns.items():
            for t in conn.tools:
                out.append({
                    "type": "function",
                    "function": {
                        "name": f"mcp__{name}__{t['name']}"[:64],
                        "description": (t.get("description") or "")[:1024],
                        "parameters": t.get("inputSchema") or {"type": "object", "properties": {}},
                    }})
        return out

    def is_destructive(self, server: str, tool: str) -> bool:
        conn = self.conns.get(server)
        if not conn:
            return False
        for t in conn.tools:
            if t["name"] == tool:
                ann = t.get("annotations") or {}
                return bool(ann.get("destructiveHint"))
        return False

    def call(self, server: str, tool: str, arguments: dict) -> str:
        conn = self.get(server)
        if not conn:
            return f"error: MCP server '{server}' unavailable: {self.errors.get(server, 'not configured')}"
        return conn.call_tool(tool, arguments)

    def close(self):
        for c in self.conns.values():
            c.close()
