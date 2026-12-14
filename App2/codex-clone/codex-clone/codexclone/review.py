"""/review presets: base branch, uncommitted changes, a commit, or custom prompt."""
from __future__ import annotations

import subprocess


def _git(cwd, *args) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else f"(git error: {r.stderr.strip()})"


def gather_diff(cwd, preset: str, ref: str = "") -> tuple[str, str]:
    """Returns (description, diff_text)."""
    if preset == "branch":
        base = ref or "main"
        merge_base = _git(cwd, "merge-base", "HEAD", base).strip()
        if merge_base.startswith("(git error"):
            merge_base = base
        return (f"changes vs branch {base}", _git(cwd, "diff", merge_base))
    if preset == "uncommitted":
        staged = _git(cwd, "diff", "--cached")
        unstaged = _git(cwd, "diff")
        untracked = _git(cwd, "ls-files", "--others", "--exclude-standard")
        parts = []
        if staged.strip():
            parts.append("# staged\n" + staged)
        if unstaged.strip():
            parts.append("# unstaged\n" + unstaged)
        if untracked.strip():
            parts.append("# untracked files\n" + untracked)
        return ("uncommitted changes", "\n".join(parts))
    if preset == "commit":
        sha = ref or "HEAD"
        return (f"commit {sha}", _git(cwd, "show", sha))
    return ("custom review", _git(cwd, "diff"))


REVIEW_SYSTEM = """You are a rigorous code reviewer. Read the diff and report \
prioritized, actionable findings. For each finding give: severity (P0 blocking, \
P1 should-fix, P2 nit), file:line, the problem, and a concrete fix. Do not \
modify anything. End with a one-paragraph overall assessment. If the diff is \
empty, say so."""


def run_review(cfg, preset: str, ref: str = "", custom_instructions: str = "",
               stream_cb=None) -> str:
    from .providers import ModelClient
    desc, diff = gather_diff(cfg.cwd, preset, ref)
    if len(diff) > 150000:
        diff = diff[:150000] + "\n…[diff truncated]"
    client = ModelClient(cfg.base_url(), cfg.api_key())
    model = cfg.get("review_model") or cfg.model
    user = f"Review these {desc}.\n"
    if custom_instructions:
        user += f"Reviewer focus: {custom_instructions}\n"
    user += f"\n```diff\n{diff}\n```"
    reply = client.chat(model, [
        {"role": "system", "content": REVIEW_SYSTEM},
        {"role": "user", "content": user}], stream_cb=stream_cb)
    return reply["content"] or ""
