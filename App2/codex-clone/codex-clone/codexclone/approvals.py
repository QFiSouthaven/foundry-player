"""Approval engine: Codex's four policies + preset modes + optional auto-review."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

ALLOW, ASK, DENY = "allow", "ask", "deny"

PRESETS = {
    # /permissions presets, mirroring Codex
    "read-only": {"sandbox_mode": "read-only", "approval_policy": "on-request"},
    "auto": {"sandbox_mode": "workspace-write", "approval_policy": "on-request"},
    "full-access": {"sandbox_mode": "danger-full-access", "approval_policy": "never"},
}


@dataclass
class Decision:
    verdict: str  # allow | ask | deny
    reason: str = ""


class ApprovalEngine:
    def __init__(self, policy: str, sandbox, bypass_all: bool = False,
                 reviewer: str = "user", review_fn=None):
        assert policy in ("untrusted", "on-request", "on-failure", "never"), policy
        self.policy = policy
        self.sandbox = sandbox
        self.bypass_all = bypass_all
        self.reviewer = reviewer
        self.review_fn = review_fn  # callable(action_desc) -> bool | None

    # ------------------------------------------------------------------
    def decide_shell(self, command: str) -> Decision:
        if self.bypass_all:
            return Decision(ALLOW, "--yolo bypass")
        ep = self.sandbox.execpolicy.check(command)
        if ep == "block":
            return Decision(DENY, "blocked by execpolicy rule")
        if ep == "allow":
            return Decision(ALLOW, "allowed by execpolicy rule")
        forced_ask = ep == "prompt"

        caps = self.sandbox.classify_command(command)
        if "danger" in caps:
            return self._escalate(f"dangerous command: {command}", hard=True)
        if self.sandbox.mode == "danger-full-access":
            return Decision(ALLOW, "full-access sandbox")
        if "safe" in caps and not forced_ask:
            return Decision(ALLOW, "read-only safe command")
        if self.sandbox.mode == "read-only":
            return self._escalate("command execution in read-only mode")
        # workspace-write
        if "network" in caps and not self.sandbox.network_access:
            return self._escalate(f"network access required: {command}")
        if "network" in caps and self.sandbox.network_access:
            nd = self.sandbox.check_network_target(command)
            if nd:
                return self._escalate(nd)
        if "outside-workspace" in caps:
            return self._escalate(f"touches paths outside workspace: {command}")
        if forced_ask or self.policy == "untrusted":
            return self._escalate(f"untrusted command: {command}")
        return Decision(ALLOW, "within workspace-write sandbox")

    def decide_patch(self, paths: list[Path]) -> Decision:
        if self.bypass_all:
            return Decision(ALLOW, "--yolo bypass")
        for p in paths:
            reason = self.sandbox.check_write(Path(p))
            if reason:
                return self._escalate(f"file edit needs approval — {reason}")
        if self.policy == "untrusted":
            return self._escalate("file edits (untrusted approval policy)")
        return Decision(ALLOW, "writes within workspace")

    def decide_mcp(self, server: str, tool: str, destructive: bool) -> Decision:
        if destructive:
            return self._escalate(f"destructive MCP tool {server}/{tool}", hard=True)
        if self.policy == "untrusted":
            return self._escalate(f"MCP tool call {server}/{tool}")
        return Decision(ALLOW, "MCP tool")

    # ------------------------------------------------------------------
    def _escalate(self, reason: str, hard: bool = False) -> Decision:
        # Optional auto-review: a second model screens the escalation.
        if self.reviewer == "auto_review" and self.review_fn and not hard:
            try:
                verdict = self.review_fn(reason)
                if verdict is True:
                    return Decision(ALLOW, f"auto-review approved: {reason}")
                if verdict is False:
                    return Decision(DENY, f"auto-review rejected: {reason}")
            except Exception:
                pass
        if self.policy == "never":
            return Decision(DENY, f"{reason} (approval policy: never)")
        return Decision(ASK, reason)
