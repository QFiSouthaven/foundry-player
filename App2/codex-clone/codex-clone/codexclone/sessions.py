"""Session store: JSONL transcripts + index with name/pin/archive/temp flags."""
from __future__ import annotations

import json
import shutil
import time
import uuid
from pathlib import Path

from . import config as cfgmod


def _sessions_dir() -> Path:
    d = cfgmod.home() / "sessions"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _index_path() -> Path:
    return _sessions_dir() / "index.json"


def load_index() -> dict:
    try:
        return json.loads(_index_path().read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_index(idx: dict):
    _index_path().write_text(json.dumps(idx, indent=2), encoding="utf-8")


class Session:
    def __init__(self, sid: str, path: Path):
        self.id = sid
        self.path = path
        self._backup_seq = 0

    # ---- events ----------------------------------------------------------
    def append(self, event: dict):
        event = dict(event)
        event.setdefault("ts", time.time())
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")
        idx = load_index()
        meta = idx.setdefault(self.id, {})
        meta["updated"] = time.time()
        if event.get("type") == "user_message":
            txt = event.get("content", "")
            if isinstance(txt, list):
                txt = " ".join(p.get("text", "") for p in txt if isinstance(p, dict))
            meta.setdefault("name", (txt or "")[:60])
            meta["last_message"] = (txt or "")[:120]
        save_index(idx)

    def events(self) -> list[dict]:
        out = []
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    try:
                        out.append(json.loads(line))
                    except Exception:
                        pass
        return out

    def messages(self) -> list[dict]:
        """Rebuild OpenAI chat messages (honoring the last compaction point)."""
        evs = self.events()
        last_compact = max((i for i, e in enumerate(evs) if e.get("type") == "compact"),
                           default=None)
        msgs: list[dict] = []
        if last_compact is not None:
            msgs.append({"role": "user", "content":
                         "[Conversation so far, compacted summary]\n" + evs[last_compact].get("summary", "")})
            evs = evs[last_compact + 1:]
        for e in evs:
            t = e.get("type")
            if t == "user_message":
                msgs.append({"role": "user", "content": e.get("content", "")})
            elif t == "assistant_message":
                msgs.append({"role": "assistant", "content": e.get("content", "")})
            elif t == "tool_calls":
                msgs.append({"role": "assistant", "content": e.get("content") or None,
                             "tool_calls": e.get("tool_calls", [])})
            elif t == "tool_result":
                msgs.append({"role": "tool", "tool_call_id": e.get("tool_call_id", ""),
                             "content": e.get("content", "")})
        return msgs

    # ---- undo backups ----------------------------------------------------
    def backup_dir(self) -> Path:
        d = self.path.with_suffix(".backups")
        d.mkdir(exist_ok=True)
        return d

    def new_backup_batch(self) -> Path:
        self._backup_seq += 1
        existing = [int(p.name) for p in self.backup_dir().iterdir()
                    if p.is_dir() and p.name.isdigit()]
        n = (max(existing) + 1) if existing else 1
        d = self.backup_dir() / str(n)
        d.mkdir(parents=True, exist_ok=True)
        return d

    def latest_backup_batch(self) -> Path | None:
        existing = sorted((int(p.name) for p in self.backup_dir().iterdir()
                           if p.is_dir() and p.name.isdigit()), reverse=True)
        return (self.backup_dir() / str(existing[0])) if existing else None


# ---- store operations -----------------------------------------------------

def create(cwd: Path, model: str, temp: bool = False) -> Session:
    sid = str(uuid.uuid4())
    path = _sessions_dir() / f"{sid}.jsonl"
    s = Session(sid, path)
    s.append({"type": "session_meta", "id": sid, "cwd": str(cwd), "model": model})
    idx = load_index()
    idx[sid] = {"cwd": str(cwd), "model": model, "created": time.time(),
                "updated": time.time(), "archived": False, "pinned": False, "temp": temp}
    save_index(idx)
    return s


def resolve(target: str) -> Session:
    idx = load_index()
    matches = [sid for sid in idx if sid.startswith(target)]
    if not matches:
        raise SystemExit(f"error: no session matching '{target}'")
    if len(matches) > 1:
        raise SystemExit(f"error: ambiguous session id '{target}' ({len(matches)} matches)")
    sid = matches[0]
    return Session(sid, _sessions_dir() / f"{sid}.jsonl")


def list_sessions(all_dirs: bool = False, cwd: Path | None = None,
                  include_archived: bool = False, include_temp: bool = False) -> list[dict]:
    idx = load_index()
    rows = []
    for sid, meta in idx.items():
        if meta.get("archived") and not include_archived:
            continue
        if meta.get("temp") and not include_temp:
            continue
        if not all_dirs and cwd is not None and meta.get("cwd") != str(cwd):
            continue
        rows.append({"id": sid, **meta})
    rows.sort(key=lambda r: (not r.get("pinned", False), -(r.get("updated") or 0)))
    return rows


def last_session(cwd: Path | None, all_dirs: bool = False) -> Session | None:
    rows = list_sessions(all_dirs=all_dirs, cwd=cwd)
    rows.sort(key=lambda r: -(r.get("updated") or 0))
    return resolve(rows[0]["id"]) if rows else None


def fork(target: str, temp: bool = False) -> Session:
    src = resolve(target)
    sid = str(uuid.uuid4())
    dst_path = _sessions_dir() / f"{sid}.jsonl"
    shutil.copyfile(src.path, dst_path)
    idx = load_index()
    meta = dict(idx.get(src.id, {}))
    meta.update({"created": time.time(), "updated": time.time(),
                 "temp": temp, "pinned": False,
                 "name": ("(side) " if temp else "(fork) ") + str(meta.get("name", ""))})
    idx[sid] = meta
    save_index(idx)
    return Session(sid, dst_path)


def set_flag(target: str, **flags):
    s = resolve(target)
    idx = load_index()
    idx.setdefault(s.id, {}).update(flags)
    save_index(idx)


def delete(target: str):
    s = resolve(target)
    idx = load_index()
    idx.pop(s.id, None)
    save_index(idx)
    if s.path.exists():
        s.path.unlink()
    bdir = s.path.with_suffix(".backups")
    if bdir.exists():
        shutil.rmtree(bdir, ignore_errors=True)
