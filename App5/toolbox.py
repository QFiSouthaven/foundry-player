"""
Foundry Harness - Shared Toolbox
=================================
Single source of truth for every tool the harness AND the MCP server expose.
Pure Python standard library. No pip installs. Python 3.10+.

Safety model:
  - All file operations are jailed inside the workspace folder.
  - Shell commands pass a blocklist and (optionally) a human approver.
  - Web fetches are size-capped and stripped to readable text.
  - Memory is a plain JSON ledger you can open and read yourself.
"""

import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import urllib.error
from pathlib import Path

# ---------------------------------------------------------------------------
# Tool specifications (OpenAI-style JSON Schema). Used by harness + MCP server.
# ---------------------------------------------------------------------------

TOOL_SPECS = [
    {
        "name": "fs_read",
        "description": "Read a text file inside the workspace. Returns the file content (capped at 60,000 characters).",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path relative to the workspace, e.g. 'notes/plan.md'"}
            },
            "required": ["path"],
        },
    },
    {
        "name": "fs_write",
        "description": "Create or overwrite a text file inside the workspace. Creates parent folders automatically.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path relative to the workspace"},
                "content": {"type": "string", "description": "Full text content to write"},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "fs_append",
        "description": "Append text to the end of a file inside the workspace (creates the file if missing).",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "File path relative to the workspace"},
                "content": {"type": "string", "description": "Text to append"},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "fs_list",
        "description": "List files and folders inside a workspace directory (recursive, capped at 200 entries).",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Directory relative to the workspace. Use '.' for the workspace root."}
            },
            "required": ["path"],
        },
    },
    {
        "name": "fs_search",
        "description": "Search workspace files by name pattern and/or a text snippet inside them. Returns matching paths with line hits.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Text to look for inside files (case-insensitive). May be empty."},
                "name_contains": {"type": "string", "description": "Only search files whose name contains this. May be empty."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "shell_run",
        "description": "Run a shell command in the workspace folder. Use for: running scripts, converting files, git, installing things. Output is captured. Dangerous commands are blocked.",
        "parameters": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "The exact command to run, e.g. 'python script.py' or 'dir'"}
            },
            "required": ["command"],
        },
    },
    {
        "name": "web_fetch",
        "description": "Fetch a web page (http/https) and return its readable text (scripts/styles stripped, capped at 20,000 characters).",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Full URL starting with http:// or https://"}
            },
            "required": ["url"],
        },
    },
    {
        "name": "memory_save",
        "description": "Save a fact, decision, or lesson to persistent memory so it survives across sessions and is shared with other agents using this workspace.",
        "parameters": {
            "type": "object",
            "properties": {
                "key": {"type": "string", "description": "Short title for the memory, e.g. 'user prefers dark UI'"},
                "content": {"type": "string", "description": "The detail to remember"},
                "tags": {"type": "string", "description": "Comma-separated tags, e.g. 'preferences,ui'"},
            },
            "required": ["key", "content"],
        },
    },
    {
        "name": "memory_recall",
        "description": "Search persistent memory for anything related to a topic. Returns the top matching memories.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Topic or keywords to look up"}
            },
            "required": ["query"],
        },
    },
]

# Commands that are never allowed, no matter what.
SHELL_BLOCKLIST = [
    r"\bformat\b",
    r"\bshutdown\b",
    r"\brestart-computer\b",
    r"\bdiskpart\b",
    r"\bmkfs\b",
    r"\bdd\s+if=",
    r"\breg\s+(delete|add)\b",
    r"\bbcdedit\b",
    r"\bcipher\s+/w\b",
    r"rm\s+(-[a-z]*r[a-z]*f|-[a-z]*f[a-z]*r)[a-z]*\s+([/~]|[a-z]:\\)\s*$",
    r"rm\s+(-[a-z]*r[a-z]*f|-[a-z]*f[a-z]*r)[a-z]*\s+([/~]\s|[a-z]:\\\s)",
    r"del\s+.*\s/s\b.*\\(windows|users)\b",
    r"rmdir\s+/s\b.*\\(windows|users)\b",
    r":\(\)\s*\{",
    r"\bnet\s+user\b",
    r"\bschtasks\b.*\bdelete\b",
    r"\bvssadmin\b.*\bdelete\b",
]

MAX_READ_CHARS = 60_000
MAX_SHELL_CHARS = 15_000
MAX_FETCH_BYTES = 900_000
MAX_FETCH_CHARS = 20_000
SHELL_TIMEOUT_SEC = 180


class Toolbox:
    """Executes tools. Every result is a plain string (errors start with 'ERROR:')."""

    def __init__(self, workspace, memory_dir=None, allow_shell=True, shell_approver=None):
        self.workspace = Path(workspace).resolve()
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.memory_dir = Path(memory_dir).resolve() if memory_dir else self.workspace.parent / "memory"
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        self.ledger_path = self.memory_dir / "ledger.json"
        self.allow_shell = allow_shell
        self.shell_approver = shell_approver  # callable(command) -> bool, or None

    # -- plumbing -----------------------------------------------------------

    def _resolve(self, rel_path):
        """Jail a path inside the workspace. Raises ValueError on escape attempts."""
        # Normalize Windows-style separators so traversal is caught on every OS.
        p = Path(str(rel_path).replace("\\", "/"))
        if p.is_absolute():
            candidate = p.resolve()
        else:
            candidate = (self.workspace / p).resolve()
        try:
            candidate.relative_to(self.workspace)
        except ValueError:
            raise ValueError(
                f"path '{rel_path}' is outside the workspace. All file access is jailed to: {self.workspace}"
            )
        return candidate

    def call(self, name, args):
        """Dispatch a tool call. Always returns a string."""
        try:
            handler = getattr(self, f"tool_{name}", None)
            if handler is None:
                return f"ERROR: unknown tool '{name}'. Available: " + ", ".join(s["name"] for s in TOOL_SPECS)
            if not isinstance(args, dict):
                return "ERROR: tool arguments must be a JSON object."
            return handler(**args)
        except TypeError as e:
            return f"ERROR: bad arguments for '{name}': {e}"
        except ValueError as e:
            return f"ERROR: {e}"
        except Exception as e:  # noqa: BLE001 - surface everything to the model
            return f"ERROR: {type(e).__name__}: {e}"

    # -- file tools ---------------------------------------------------------

    def tool_fs_read(self, path):
        p = self._resolve(path)
        if not p.exists():
            return f"ERROR: file not found: {path}"
        if p.is_dir():
            return f"ERROR: '{path}' is a directory. Use fs_list."
        text = p.read_text(encoding="utf-8", errors="replace")
        if len(text) > MAX_READ_CHARS:
            return text[:MAX_READ_CHARS] + f"\n...[truncated, file has {len(text)} chars total]"
        return text if text else "(file is empty)"

    def tool_fs_write(self, path, content):
        p = self._resolve(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return f"OK: wrote {len(content)} chars to {path}"

    def tool_fs_append(self, path, content):
        p = self._resolve(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write(content)
        return f"OK: appended {len(content)} chars to {path}"

    def tool_fs_list(self, path="."):
        p = self._resolve(path)
        if not p.exists():
            return f"ERROR: directory not found: {path}"
        if p.is_file():
            return f"{path}  (file, {p.stat().st_size} bytes)"
        lines = []
        for item in sorted(p.rglob("*")):
            rel = item.relative_to(self.workspace)
            if any(part.startswith(".") for part in rel.parts):
                continue
            kind = "dir " if item.is_dir() else "file"
            size = "" if item.is_dir() else f"  {item.stat().st_size} bytes"
            lines.append(f"[{kind}] {rel}{size}")
            if len(lines) >= 200:
                lines.append("...[capped at 200 entries]")
                break
        return "\n".join(lines) if lines else "(empty directory)"

    def tool_fs_search(self, query, name_contains=""):
        query_l = (query or "").lower()
        name_l = (name_contains or "").lower()
        hits = []
        for item in self.workspace.rglob("*"):
            if not item.is_file():
                continue
            rel = item.relative_to(self.workspace)
            if any(part.startswith(".") for part in rel.parts):
                continue
            if name_l and name_l not in item.name.lower():
                continue
            if not query_l:
                hits.append(str(rel))
            else:
                try:
                    text = item.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                for i, line in enumerate(text.splitlines(), 1):
                    if query_l in line.lower():
                        hits.append(f"{rel}:{i}: {line.strip()[:160]}")
                        if len(hits) >= 40:
                            break
            if len(hits) >= 40:
                hits.append("...[capped at 40 hits]")
                break
        return "\n".join(hits) if hits else "No matches found."

    # -- shell --------------------------------------------------------------

    def tool_shell_run(self, command):
        if not self.allow_shell:
            return ("ERROR: shell access is disabled in this context. "
                    "Enable it in the config (auto_approve_shell / HARNESS_ALLOW_SHELL) if you need it.")
        low = command.lower()
        for pattern in SHELL_BLOCKLIST:
            if re.search(pattern, low):
                return f"ERROR: command blocked by safety rules (matched '{pattern}'). Not executed."
        if self.shell_approver is not None:
            if not self.shell_approver(command):
                return "ERROR: the human declined to run this command. Try a different approach or ask them."
        try:
            proc = subprocess.run(
                command,
                shell=True,
                cwd=str(self.workspace),
                capture_output=True,
                text=True,
                errors="replace",
                timeout=SHELL_TIMEOUT_SEC,
            )
        except subprocess.TimeoutExpired:
            return f"ERROR: command timed out after {SHELL_TIMEOUT_SEC}s."
        out = (proc.stdout or "") + (("\n[stderr]\n" + proc.stderr) if proc.stderr else "")
        out = out.strip() or "(no output)"
        if len(out) > MAX_SHELL_CHARS:
            out = out[:MAX_SHELL_CHARS] + "\n...[output truncated]"
        return f"[exit code {proc.returncode}]\n{out}"

    # -- web ----------------------------------------------------------------

    def tool_web_fetch(self, url):
        if not re.match(r"^https?://", url or ""):
            return "ERROR: url must start with http:// or https://"
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) FoundryHarness/1.0",
            "Accept": "text/html,application/xhtml+xml,application/json,text/plain,*/*",
        })
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read(MAX_FETCH_BYTES)
        except urllib.error.HTTPError as e:
            return f"ERROR: HTTP {e.code} fetching {url}"
        except Exception as e:  # noqa: BLE001
            return f"ERROR: fetch failed: {type(e).__name__}: {e}"
        text = raw.decode("utf-8", errors="replace")
        # If it looks like HTML, strip it down to readable text.
        if "<html" in text[:2000].lower() or "<!doctype" in text[:200].lower():
            text = re.sub(r"(?is)<(script|style|noscript|svg|head)[^>]*>.*?</\1>", " ", text)
            text = re.sub(r"(?s)<[^>]+>", " ", text)
            text = re.sub(r"&nbsp;", " ", text)
            text = re.sub(r"&amp;", "&", text)
            text = re.sub(r"&lt;", "<", text)
            text = re.sub(r"&gt;", ">", text)
            text = re.sub(r"[ \t]+", " ", text)
            text = re.sub(r"\n\s*\n+", "\n\n", text)
        text = text.strip()
        if not text:
            return ("PAGE APPEARS CLIENT-RENDERED (empty after stripping). "
                    "The real content loads via JavaScript. Try a different URL, an API, or an RSS feed.")
        if len(text) > MAX_FETCH_CHARS:
            text = text[:MAX_FETCH_CHARS] + "\n...[truncated]"
        return text

    # -- memory -------------------------------------------------------------

    def _load_ledger(self):
        if self.ledger_path.exists():
            try:
                data = json.loads(self.ledger_path.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    return data
            except (json.JSONDecodeError, OSError):
                pass
        return []

    def tool_memory_save(self, key, content, tags=""):
        ledger = self._load_ledger()
        ledger.append({
            "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
            "key": key,
            "tags": [t.strip() for t in (tags or "").split(",") if t.strip()],
            "content": content,
        })
        self.ledger_path.write_text(json.dumps(ledger, indent=2, ensure_ascii=False), encoding="utf-8")
        return f"OK: memory saved ('{key}'). Ledger now holds {len(ledger)} memories."

    def tool_memory_recall(self, query):
        ledger = self._load_ledger()
        if not ledger:
            return "Memory is empty. Nothing saved yet."
        words = [w for w in re.split(r"\W+", (query or "").lower()) if len(w) > 2]
        scored = []
        for entry in ledger:
            hay = (entry.get("key", "") + " " + " ".join(entry.get("tags", [])) + " " + entry.get("content", "")).lower()
            score = sum(hay.count(w) for w in words)
            if score > 0 or not words:
                scored.append((score, entry))
        scored.sort(key=lambda x: -x[0])
        top = [e for _, e in scored[:5]]
        if not top:
            return f"No memories matched '{query}'. Ledger holds {len(ledger)} memories total."
        out = []
        for e in top:
            tags = (" [" + ", ".join(e["tags"]) + "]") if e.get("tags") else ""
            out.append(f"({e.get('ts','?')}) {e.get('key','')}{tags}\n  {e.get('content','')}")
        return "\n\n".join(out)


def openai_tools():
    """TOOL_SPECS in the OpenAI chat-completions 'tools' format."""
    return [{"type": "function", "function": spec} for spec in TOOL_SPECS]


def mcp_tools():
    """TOOL_SPECS in the MCP tools/list format."""
    return [{"name": s["name"], "description": s["description"], "inputSchema": s["parameters"]} for s in TOOL_SPECS]
