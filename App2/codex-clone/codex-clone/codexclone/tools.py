"""Agent tools: shell, apply_patch, read_file, list_dir, update_plan, view_image,
web_search, and MCP proxying — all routed through sandbox + approvals."""
from __future__ import annotations

import base64
import json
import re
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

from . import apply_patch as ap
from .approvals import ALLOW, ASK, DENY

MAX_OUTPUT = 12000

TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "shell",
        "description": "Run a shell command in the user's workspace. Output is truncated. "
                       "Prefer non-interactive flags. The command runs under a sandbox policy.",
        "parameters": {"type": "object", "properties": {
            "command": {"type": "string", "description": "The command line to run"},
            "workdir": {"type": "string", "description": "Working directory (default: workspace root)"},
            "timeout_ms": {"type": "integer", "description": "Kill after this many ms"}},
            "required": ["command"]}}},
    {"type": "function", "function": {
        "name": "apply_patch",
        "description": "Create, update, move, or delete files using the patch envelope:\n"
                       "*** Begin Patch\\n*** Add File: p\\n+line\\n*** Update File: p\\n@@ locator\\n"
                       " ctx\\n-old\\n+new\\n*** Delete File: p\\n*** End Patch",
        "parameters": {"type": "object", "properties": {
            "input": {"type": "string", "description": "The full patch envelope text"}},
            "required": ["input"]}}},
    {"type": "function", "function": {
        "name": "read_file",
        "description": "Read a text file from the workspace (1-indexed line window).",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"},
            "offset": {"type": "integer", "description": "First line to read (default 1)"},
            "limit": {"type": "integer", "description": "Max lines (default 400)"}},
            "required": ["path"]}}},
    {"type": "function", "function": {
        "name": "list_dir",
        "description": "List files under a directory (relative paths).",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string", "description": "Directory (default workspace root)"},
            "depth": {"type": "integer", "description": "Max depth, default 2"}},
            "required": []}}},
    {"type": "function", "function": {
        "name": "update_plan",
        "description": "Maintain a visible step-by-step plan. Send the full plan each time.",
        "parameters": {"type": "object", "properties": {
            "plan": {"type": "array", "items": {"type": "object", "properties": {
                "step": {"type": "string"},
                "status": {"type": "string", "enum": ["pending", "in_progress", "completed"]}},
                "required": ["step", "status"]}}},
            "required": ["plan"]}}},
    {"type": "function", "function": {
        "name": "view_image",
        "description": "Attach a local image file to the conversation so you can see it.",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"}}, "required": ["path"]}}},
]

WEB_SEARCH_SCHEMA = {"type": "function", "function": {
    "name": "web_search",
    "description": "Search the web and return the top results (title, url, snippet).",
    "parameters": {"type": "object", "properties": {
        "query": {"type": "string"}}, "required": ["query"]}}}


def _truncate(s: str, limit: int = MAX_OUTPUT) -> str:
    if len(s) <= limit:
        return s
    return s[:limit] + f"\n…[truncated {len(s) - limit} chars]"


class ToolExecutor:
    """Executes tool calls. ui_ask(reason, preview) -> bool asks the human."""

    def __init__(self, cfg, sandbox, approvals, session, ui_ask=None, ui_notify=print,
                 mcp=None):
        self.cfg = cfg
        self.sandbox = sandbox
        self.approvals = approvals
        self.session = session
        self.ui_ask = ui_ask
        self.ui_notify = ui_notify
        self.mcp = mcp
        self.plan: list[dict] = []
        self.pending_images: list[str] = []
        self.last_changed_files: list[str] = []

    # ------------------------------------------------------------------
    def schemas(self) -> list[dict]:
        out = list(TOOL_SCHEMAS)
        if self.cfg.get("web_search", "cached") != "disabled":
            out.append(WEB_SEARCH_SCHEMA)
        if self.mcp:
            out.extend(self.mcp.tool_schemas())
        return out

    def execute(self, name: str, args: dict) -> str:
        try:
            if name == "shell":
                return self._shell(args)
            if name == "apply_patch":
                return self._apply_patch(args)
            if name == "read_file":
                return self._read_file(args)
            if name == "list_dir":
                return self._list_dir(args)
            if name == "update_plan":
                return self._update_plan(args)
            if name == "view_image":
                return self._view_image(args)
            if name == "web_search":
                return self._web_search(args)
            if name.startswith("mcp__") and self.mcp:
                _, server, tool = name.split("__", 2)
                dec = self.approvals.decide_mcp(server, tool,
                                                self.mcp.is_destructive(server, tool))
                ok, why = self._gate(dec, f"MCP call {server}/{tool}", json.dumps(args)[:400])
                if not ok:
                    return why
                return _truncate(self.mcp.call(server, tool, args))
            return f"error: unknown tool '{name}'"
        except Exception as e:
            return f"error: {type(e).__name__}: {e}"

    # ------------------------------------------------------------------
    def _gate(self, decision, action: str, preview: str) -> tuple[bool, str]:
        if decision.verdict == ALLOW:
            return True, ""
        if decision.verdict == DENY:
            return False, f"denied: {decision.reason}"
        # ASK
        if self.ui_ask is None:
            return False, (f"denied (non-interactive, would need approval): {decision.reason}")
        if self.ui_ask(action, decision.reason, preview):
            return True, ""
        return False, "denied by user"

    # ------------------------------------------------------------------
    def _shell(self, args: dict) -> str:
        command = args.get("command", "")
        if isinstance(command, list):
            command = " ".join(str(c) for c in command)
        workdir = args.get("workdir") or str(self.cfg.cwd)
        timeout = (args.get("timeout_ms") or self.cfg.get("shell_timeout_ms", 60000)) / 1000

        dec = self.approvals.decide_shell(command)
        ok, why = self._gate(dec, "run command", command)
        self.session.append({"type": "command", "command": command,
                             "approved": ok, "reason": dec.reason})
        if not ok:
            return why
        self.ui_notify(f"$ {command}")
        try:
            r = subprocess.run(command, shell=True, cwd=workdir, timeout=timeout,
                               capture_output=True, text=True, errors="replace")
        except subprocess.TimeoutExpired:
            return f"error: command timed out after {timeout:.0f}s"
        out = (r.stdout or "") + (("\n[stderr]\n" + r.stderr) if r.stderr else "")
        result = f"exit code: {r.returncode}\n{_truncate(out)}"
        shown = out.strip()
        if shown:
            self.ui_notify(_truncate(shown, 2000))
        # on-failure policy: surface failures for optional escalation
        if r.returncode != 0 and self.approvals.policy == "on-failure" and self.ui_ask:
            self.ui_notify(f"(command failed with exit {r.returncode})")
        return result

    def _resolve_write(self, rel: str) -> Path:
        p = Path(rel)
        if not p.is_absolute():
            p = self.cfg.cwd / p
        return p

    def _apply_patch(self, args: dict) -> str:
        text = args.get("input") or args.get("patch") or ""
        ops = ap.parse(text)
        paths = [self._resolve_write(x) for x in ap.collect_paths(ops)]
        dec = self.approvals.decide_patch(paths)
        ok, why = self._gate(dec, "edit files",
                             "\n".join(f"  {op.kind}: {op.path}" for op in ops))
        if not ok:
            self.session.append({"type": "patch", "approved": False, "reason": dec.reason})
            return why
        batch = self.session.new_backup_batch()

        def backup(p: Path):
            try:
                rel = p.resolve().relative_to(self.cfg.cwd.resolve())
            except ValueError:
                rel = Path(p.name)
            dst = batch / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            if p.exists():
                dst.write_bytes(p.read_bytes())
            else:
                (dst.parent / (dst.name + ".ABSENT")).write_text("")

        results = []
        changed = []
        for op in ops:
            reason = self.sandbox.check_write(self._resolve_write(op.path))
            if reason and dec.verdict == ALLOW and not self.cfg.bypass_all \
               and self.sandbox.mode != "danger-full-access":
                results.append(f"skipped {op.path}: {reason}")
                continue
            results.append(ap.apply_op(op, self._resolve_write, backup))
            changed.append(op.path)
        self.last_changed_files = changed
        self.session.append({"type": "patch", "approved": True, "files": changed,
                             "backup": str(batch)})
        summary = "\n".join(results)
        self.ui_notify("applied patch:\n" + summary)
        return f"Patch applied successfully:\n{summary}"

    def _read_file(self, args: dict) -> str:
        p = Path(args["path"])
        if not p.is_absolute():
            p = self.cfg.cwd / p
        if not p.exists():
            return f"error: no such file: {args['path']}"
        offset = max(1, int(args.get("offset") or 1))
        limit = int(args.get("limit") or 400)
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        window = lines[offset - 1:offset - 1 + limit]
        body = "\n".join(f"{i + offset:>5} {l}" for i, l in enumerate(window))
        return _truncate(f"{p} ({len(lines)} lines total)\n{body}")

    def _list_dir(self, args: dict) -> str:
        root = Path(args.get("path") or self.cfg.cwd)
        if not root.is_absolute():
            root = self.cfg.cwd / root
        depth = int(args.get("depth") or 2)
        out, count = [], 0
        skip = {".git", "node_modules", "__pycache__", ".venv", "venv", ".codexclone"}

        def walk(d: Path, level: int):
            nonlocal count
            if level > depth or count > 500:
                return
            try:
                entries = sorted(d.iterdir(), key=lambda e: (e.is_file(), e.name.lower()))
            except PermissionError:
                return
            for e in entries:
                if e.name in skip:
                    continue
                count += 1
                if count > 500:
                    out.append("…")
                    return
                rel = e.relative_to(root)
                out.append(f"{rel}/" if e.is_dir() else str(rel))
                if e.is_dir():
                    walk(e, level + 1)

        walk(root, 1)
        return _truncate("\n".join(out) or "(empty)")

    def _update_plan(self, args: dict) -> str:
        self.plan = args.get("plan") or []
        marks = {"pending": "[ ]", "in_progress": "[~]", "completed": "[x]"}
        rendered = "\n".join(f"  {marks.get(s.get('status'), '[ ]')} {s.get('step')}"
                             for s in self.plan)
        self.ui_notify("plan:\n" + rendered)
        self.session.append({"type": "plan", "plan": self.plan})
        return "Plan updated."

    def _view_image(self, args: dict) -> str:
        p = Path(args["path"])
        if not p.is_absolute():
            p = self.cfg.cwd / p
        if not p.exists():
            return f"error: no such image: {args['path']}"
        ext = p.suffix.lower().lstrip(".") or "png"
        b64 = base64.b64encode(p.read_bytes()).decode()
        self.pending_images.append(f"data:image/{ext};base64,{b64}")
        return f"Image {p.name} attached; it will be visible in the next message."

    def _web_search(self, args: dict) -> str:
        mode = self.cfg.get("web_search", "cached")
        if mode == "disabled":
            return "error: web_search is disabled by configuration"
        q = urllib.parse.quote_plus(args.get("query", ""))
        url = f"https://html.duckduckgo.com/html/?q={q}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 codexclone"})
        try:
            html = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace")
        except Exception as e:
            return f"error: web search failed ({e})"
        results = []
        for m in re.finditer(
                r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>.*?'
                r'(?:class="result__snippet"[^>]*>(.*?)</a>)?', html, re.S):
            href, title, snippet = m.group(1), m.group(2), m.group(3) or ""
            title = re.sub(r"<[^>]+>", "", title).strip()
            snippet = re.sub(r"<[^>]+>", "", snippet).strip()
            if "uddg=" in href:
                href = urllib.parse.unquote(href.split("uddg=")[-1].split("&")[0])
            results.append(f"- {title}\n  {href}\n  {snippet[:200]}")
            if len(results) >= 5:
                break
        self.session.append({"type": "web_search", "query": args.get("query", "")})
        return "\n".join(results) or "no results"
