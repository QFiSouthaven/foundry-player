"""AGENTS.md discovery (global -> git root -> cwd chain) and /init bootstrap."""
from __future__ import annotations

import subprocess
from pathlib import Path

from . import config as cfgmod


def git_root(cwd: Path) -> Path | None:
    try:
        r = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=cwd,
                           capture_output=True, text=True, timeout=5)
        if r.returncode == 0:
            return Path(r.stdout.strip())
    except Exception:
        pass
    return None


def discover(cwd: Path) -> list[tuple[Path, str]]:
    """Return [(path, content)] from global to most specific."""
    candidates: list[Path] = [cfgmod.home() / "AGENTS.md"]
    root = git_root(cwd)
    chain: list[Path] = []
    node = cwd.resolve()
    stop = (root or node).parent
    while node != node.parent and node != stop:
        chain.append(node / "AGENTS.md")
        node = node.parent
    if root:
        chain.append(root / "AGENTS.md")
    candidates.extend(reversed(chain))  # outermost first
    seen, out = set(), []
    for p in candidates:
        rp = p.resolve()
        if rp in seen or not p.exists():
            continue
        seen.add(rp)
        try:
            out.append((p, p.read_text(encoding="utf-8")))
        except Exception:
            pass
    return out


def combined_instructions(cwd: Path) -> str:
    parts = []
    for p, content in discover(cwd):
        parts.append(f"<!-- from {p} -->\n{content.strip()}")
    return "\n\n".join(parts)


INIT_PROMPT = """Inspect this repository (list the tree, read key manifests like \
pyproject.toml / package.json / go.mod / README) and then create an AGENTS.md file \
at the repository root using apply_patch. AGENTS.md should concisely tell an AI \
coding agent: what the project is, how to build/run it, how to run tests and lint, \
code style conventions, and any gotchas. Keep it under 60 lines."""
