"""Codex apply_patch envelope: parser + applier with fuzzy context matching.

Format:
    *** Begin Patch
    *** Add File: path/to/new.py
    +line one
    *** Update File: path/to/existing.py
    *** Move to: path/to/renamed.py        (optional)
    @@ optional locator line
     context line
    -removed line
    +added line
    *** Delete File: path/to/old.py
    *** End Patch
"""
from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path


class PatchError(ValueError):
    pass


@dataclass
class Hunk:
    locator: str = ""
    lines: list[tuple[str, str]] = field(default_factory=list)  # (op, text) op in ' -+'


@dataclass
class FileOp:
    kind: str                 # add | delete | update
    path: str
    move_to: str = ""
    content: list[str] = field(default_factory=list)  # for add
    hunks: list[Hunk] = field(default_factory=list)   # for update


def parse(text: str) -> list[FileOp]:
    lines = text.splitlines()
    try:
        start = next(i for i, l in enumerate(lines) if l.strip() == "*** Begin Patch")
    except StopIteration:
        raise PatchError("missing '*** Begin Patch'")
    ops: list[FileOp] = []
    cur: FileOp | None = None
    hunk: Hunk | None = None
    i = start + 1
    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if s == "*** End Patch":
            return ops
        if s.startswith("*** Add File: "):
            cur = FileOp("add", s[len("*** Add File: "):].strip())
            ops.append(cur)
            hunk = None
        elif s.startswith("*** Delete File: "):
            cur = FileOp("delete", s[len("*** Delete File: "):].strip())
            ops.append(cur)
            hunk = None
        elif s.startswith("*** Update File: "):
            cur = FileOp("update", s[len("*** Update File: "):].strip())
            ops.append(cur)
            hunk = None
        elif s.startswith("*** Move to: "):
            if not cur or cur.kind != "update":
                raise PatchError("'*** Move to' outside an Update File section")
            cur.move_to = s[len("*** Move to: "):].strip()
        elif s.startswith("@@"):
            if not cur or cur.kind != "update":
                raise PatchError("hunk header outside an Update File section")
            hunk = Hunk(locator=s[2:].strip())
            cur.hunks.append(hunk)
        elif cur is not None:
            if cur.kind == "add":
                if line.startswith("+"):
                    cur.content.append(line[1:])
                elif s == "":
                    cur.content.append("")
                else:
                    raise PatchError(f"Add File lines must start with '+': {line!r}")
            elif cur.kind == "update":
                if hunk is None:
                    hunk = Hunk()
                    cur.hunks.append(hunk)
                if line.startswith("+"):
                    hunk.lines.append(("+", line[1:]))
                elif line.startswith("-"):
                    hunk.lines.append(("-", line[1:]))
                elif line.startswith(" "):
                    hunk.lines.append((" ", line[1:]))
                elif s == "":
                    hunk.lines.append((" ", ""))
                else:
                    raise PatchError(f"unexpected line in update hunk: {line!r}")
        i += 1
    raise PatchError("missing '*** End Patch'")


def _find_subseq(hay: list[str], needle: list[str], start: int) -> int:
    if not needle:
        return start
    n = len(needle)
    for i in range(start, len(hay) - n + 1):
        if hay[i:i + n] == needle:
            return i
    stripped_needle = [x.strip() for x in needle]
    for i in range(start, len(hay) - n + 1):
        if [x.strip() for x in hay[i:i + n]] == stripped_needle:
            return i
    return -1


def apply_op(op: FileOp, resolve, backup) -> str:
    """resolve(path)->Path (guarded); backup(Path)->None before modification."""
    if op.kind == "add":
        p = resolve(op.path)
        p.parent.mkdir(parents=True, exist_ok=True)
        backup(p)  # records an .ABSENT marker for new files so /undo can revert
        p.write_text("\n".join(op.content) + ("\n" if op.content else ""), encoding="utf-8")
        return f"A {op.path}"
    if op.kind == "delete":
        p = resolve(op.path)
        if not p.exists():
            raise PatchError(f"cannot delete missing file: {op.path}")
        backup(p)
        p.unlink()
        return f"D {op.path}"
    # update
    p = resolve(op.path)
    if not p.exists():
        raise PatchError(f"cannot update missing file: {op.path}")
    backup(p)
    text = p.read_text(encoding="utf-8")
    had_trailing_nl = text.endswith("\n")
    file_lines = text.split("\n")
    if had_trailing_nl:
        file_lines = file_lines[:-1]
    cursor = 0
    for hunk in op.hunks:
        old = [t for o, t in hunk.lines if o in (" ", "-")]
        new = [t for o, t in hunk.lines if o in (" ", "+")]
        if hunk.locator:
            loc = _find_subseq(file_lines, [hunk.locator], cursor)
            if loc == -1:
                loc = next((i for i in range(cursor, len(file_lines))
                            if hunk.locator.strip() in file_lines[i]), -1)
            if loc != -1:
                cursor = loc
        idx = _find_subseq(file_lines, old, cursor)
        if idx == -1 and cursor:
            idx = _find_subseq(file_lines, old, 0)
        if idx == -1:
            preview = "\n".join(old[:3])
            raise PatchError(f"context not found in {op.path}:\n{preview}")
        file_lines[idx:idx + len(old)] = new
        cursor = idx + len(new)
    out = "\n".join(file_lines) + ("\n" if had_trailing_nl or file_lines else "")
    if op.move_to:
        dest = resolve(op.move_to)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(out, encoding="utf-8")
        p.unlink()
        return f"R {op.path} -> {op.move_to}"
    p.write_text(out, encoding="utf-8")
    return f"M {op.path}"


def collect_paths(ops: list[FileOp]) -> list[str]:
    paths = []
    for op in ops:
        paths.append(op.path)
        if op.move_to:
            paths.append(op.move_to)
    return paths
