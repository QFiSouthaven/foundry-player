"""Sandbox policy layer: path guards, command classification, execpolicy rules.

Mirrors Codex's sandbox modes (read-only / workspace-write / danger-full-access)
and protected paths. Enforcement is policy-level (not OS-kernel) — see FEATURES.md.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import minitoml, config as cfgmod

PROTECTED_DIRS = {".git", ".codex", ".codexclone", ".agents"}

SAFE_PATTERNS = [
    r"^(ls|dir|pwd|whoami|date|env|printenv|echo|which|type|file|stat|du|df|wc|head|tail|cat|less|more|tree)\b",
    r"^(grep|egrep|fgrep|rg|ag|find|fd|locate|sort|uniq|cut|awk|sed -n|diff|cmp|md5sum|sha\d*sum)\b",
    r"^git (status|log|diff|show|branch|remote -v|rev-parse|describe|blame|shortlog|stash list|tag)\b",
    r"^git (status|log|diff|show|branch)$",
    r"^(python3?|node|ruby|go|cargo|rustc|java|dotnet|php) (--version|-V|-v|version)$",
    r"^(pip3?|npm|yarn|pnpm) (list|ls|--version|-v)\b",
    r"^(uname|hostname|uptime|nproc|free|ps)\b",
]

NETWORK_PATTERNS = [
    r"\b(curl|wget|http|https|nc|ncat|netcat|telnet|ssh|scp|sftp|rsync .*::|ping|dig|nslookup|host)\b",
    r"\bgit (push|pull|fetch|clone|remote add)\b",
    r"\b(pip3?|pipx) install\b", r"\bnpm (install|i|add|ci|publish)\b",
    r"\b(yarn|pnpm) (add|install)\b", r"\b(apt|apt-get|dnf|yum|pacman|brew|choco|winget)\b(?! *--version)",
    r"\b(docker|podman) (pull|push|login)\b", r"\bgh \b",
]

DANGER_PATTERNS = [
    r"\brm\s+(-\w*[rf]\w*\s+)+([/~]|\*)", r"\bdd\s+if=", r"\bmkfs\b", r"\bshutdown\b|\breboot\b",
    r":\(\)\s*\{.*\};:", r"\bchmod\s+-R\s+777\s+/", r"\bformat\s+[a-z]:",
]

_URL_RE = re.compile(r"https?://([a-zA-Z0-9.-]+)")


class ExecPolicy:
    """Rule files: [[rules]] pattern = "^git push", action = "prompt"  (allow|prompt|block)."""

    def __init__(self, rule_files: list[Path] | None = None):
        self.rules: list[tuple[re.Pattern, str]] = []
        files = list(rule_files or [])
        default = cfgmod.home() / "execpolicy.toml"
        if default.exists():
            files.insert(0, default)
        for f in files:
            try:
                data = minitoml.loads(Path(f).read_text(encoding="utf-8"))
                for r in data.get("rules") or []:
                    pat, act = r.get("pattern"), (r.get("action") or "prompt").lower()
                    if pat and act in ("allow", "prompt", "block"):
                        self.rules.append((re.compile(pat), act))
            except Exception as e:
                print(f"warning: bad execpolicy file {f}: {e}")

    def check(self, command: str) -> str | None:
        for pat, act in self.rules:
            if pat.search(command):
                return act
        return None


class Sandbox:
    def __init__(self, mode: str, roots: list[Path], network_access: bool,
                 domains: dict | None = None, execpolicy: ExecPolicy | None = None):
        assert mode in ("read-only", "workspace-write", "danger-full-access"), mode
        self.mode = mode
        self.roots = [Path(r).resolve() for r in roots]
        self.network_access = network_access
        self.domains = domains or {}
        self.execpolicy = execpolicy or ExecPolicy()

    # ---- filesystem ------------------------------------------------------
    def path_in_workspace(self, p: Path) -> bool:
        rp = Path(p).resolve()
        return any(rp == r or r in rp.parents for r in self.roots)

    def path_protected(self, p: Path) -> bool:
        rp = Path(p).resolve()
        return any(part in PROTECTED_DIRS for part in rp.parts)

    def check_write(self, p: Path) -> str | None:
        """None if writable; else a human-readable denial reason."""
        if self.mode == "danger-full-access":
            return None
        if self.mode == "read-only":
            return "sandbox is read-only"
        if not self.path_in_workspace(p):
            return f"path outside workspace roots: {p}"
        if self.path_protected(p):
            return f"protected path (.git/.codexclone/.agents are read-only): {p}"
        return None

    # ---- commands --------------------------------------------------------
    def classify_command(self, command: str) -> set[str]:
        caps: set[str] = set()
        cmd = command.strip()
        for pat in DANGER_PATTERNS:
            if re.search(pat, cmd):
                caps.add("danger")
        for pat in NETWORK_PATTERNS:
            if re.search(pat, cmd):
                caps.add("network")
        for token in re.findall(r"(?:^|\s)(/[\w./-]+|[A-Za-z]:\\[^\s\"']+)", cmd):
            try:
                if not self.path_in_workspace(Path(token)):
                    caps.add("outside-workspace")
            except Exception:
                pass
        if not caps:
            for pat in SAFE_PATTERNS:
                if re.match(pat, cmd):
                    caps.add("safe")
                    break
        return caps

    def check_network_target(self, command: str) -> str | None:
        """Apply domain allow/deny policy to URLs found in a command."""
        if not self.domains:
            return None
        for host in _URL_RE.findall(command):
            verdict = self._domain_verdict(host)
            if verdict == "deny":
                return f"domain '{host}' is denied by network policy"
            if verdict is None:
                return f"domain '{host}' is not on the allowlist"
        return None

    def _domain_verdict(self, host: str) -> str | None:
        best = None
        for rule, action in self.domains.items():
            if rule == "*":
                if action == "allow":
                    best = best or "allow"
                continue
            if rule.startswith("**."):
                base = rule[3:]
                if host == base or host.endswith("." + base):
                    if action == "deny":
                        return "deny"
                    best = "allow"
            elif rule.startswith("*."):
                base = rule[2:]
                if host.endswith("." + base) and host != base:
                    if action == "deny":
                        return "deny"
                    best = "allow"
            elif host == rule:
                if action == "deny":
                    return "deny"
                best = "allow"
        return best
