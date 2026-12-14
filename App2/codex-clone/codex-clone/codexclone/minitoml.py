"""Tiny TOML subset reader/writer used when stdlib tomllib is unavailable (<3.11).

Supports: [table], [table.sub], key = "str" | 'str' | int | float | bool |
[array, ...] | { inline = "table" }. Comments (#) and blank lines ignored.
This covers everything codexclone's own config files use.
"""
from __future__ import annotations

try:  # Python 3.11+
    import tomllib as _tomllib  # type: ignore
except Exception:  # pragma: no cover
    _tomllib = None


def _parse_value(s: str):
    s = s.strip()
    if not s:
        return ""
    if s.startswith('"""') and s.endswith('"""') and len(s) >= 6:
        return s[3:-3]
    if s[0] == '"' and s.endswith('"'):
        out, i, body = [], 0, s[1:-1]
        while i < len(body):
            c = body[i]
            if c == "\\" and i + 1 < len(body):
                n = body[i + 1]
                out.append({"n": "\n", "t": "\t", '"': '"', "\\": "\\", "r": "\r"}.get(n, n))
                i += 2
            else:
                out.append(c)
                i += 1
        return "".join(out)
    if s[0] == "'" and s.endswith("'"):
        return s[1:-1]
    if s == "true":
        return True
    if s == "false":
        return False
    if s.startswith("[") and s.endswith("]"):
        return [_parse_value(p) for p in _split_top(s[1:-1], ",") if p.strip()]
    if s.startswith("{") and s.endswith("}"):
        d = {}
        for part in _split_top(s[1:-1], ","):
            if "=" in part:
                k, v = part.split("=", 1)
                d[k.strip().strip('"').strip("'")] = _parse_value(v)
        return d
    try:
        return int(s)
    except ValueError:
        pass
    try:
        return float(s)
    except ValueError:
        pass
    return s  # bare string fallback (lenient)


def _split_top(s: str, sep: str):
    parts, depth, cur, q = [], 0, [], None
    for ch in s:
        if q:
            cur.append(ch)
            if ch == q:
                q = None
            continue
        if ch in "\"'":
            q = ch
            cur.append(ch)
        elif ch in "[{":
            depth += 1
            cur.append(ch)
        elif ch in "]}":
            depth -= 1
            cur.append(ch)
        elif ch == sep and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    if cur:
        parts.append("".join(cur))
    return parts


def loads(text: str) -> dict:
    if _tomllib is not None:
        try:
            return _tomllib.loads(text)
        except Exception:
            pass  # fall through to lenient parser
    root: dict = {}
    cur = root
    array_mode = False
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        raw = lines[i]
        i += 1
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[[") and line.endswith("]]"):
            path = [p.strip().strip('"').strip("'") for p in line[2:-2].split(".")]
            node = root
            for p in path[:-1]:
                node = node.setdefault(p, {})
            arr = node.setdefault(path[-1], [])
            cur = {}
            arr.append(cur)
            continue
        if line.startswith("[") and line.endswith("]"):
            path = [p.strip().strip('"').strip("'") for p in line[1:-1].split(".")]
            node = root
            for p in path:
                nxt = node.get(p)
                if not isinstance(nxt, dict):
                    nxt = {}
                    node[p] = nxt
                node = nxt
            cur = node
            continue
        if "=" in line:
            k, v = line.split("=", 1)
            v = v.strip()
            # multi-line array continuation
            while v.count("[") > v.count("]") and i < len(lines):
                v += " " + lines[i].strip()
                i += 1
            # strip trailing comment outside quotes
            v = _strip_comment(v)
            cur[k.strip().strip('"').strip("'")] = _parse_value(v)
    return root


def _strip_comment(s: str) -> str:
    q = None
    for idx, ch in enumerate(s):
        if q:
            if ch == q:
                q = None
        elif ch in "\"'":
            q = ch
        elif ch == "#":
            return s[:idx].rstrip()
    return s


def _fmt(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, list):
        return "[" + ", ".join(_fmt(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{ " + ", ".join(f"{k} = {_fmt(x)}" for k, x in v.items()) + " }"
    s = str(v).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{s}"'


def dumps(d: dict) -> str:
    """Serialize nested dicts of scalars/lists back to TOML."""
    top, tables = [], []

    def walk(prefix: str, obj: dict):
        scalars = {k: v for k, v in obj.items() if not isinstance(v, dict)}
        subs = {k: v for k, v in obj.items() if isinstance(v, dict)}
        if prefix:
            tables.append(f"[{prefix}]")
            for k, v in scalars.items():
                tables.append(f"{k} = {_fmt(v)}")
            tables.append("")
        else:
            for k, v in scalars.items():
                top.append(f"{k} = {_fmt(v)}")
        for k, v in subs.items():
            walk(f"{prefix}.{k}" if prefix else k, v)

    walk("", d)
    return "\n".join(top + [""] + tables).strip() + "\n"
