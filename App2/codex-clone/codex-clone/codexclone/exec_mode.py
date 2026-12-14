"""codexclone exec — non-interactive automation mode (like `codex exec`)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from . import runtime, sessions as sess


def run(cfg, prompt: str, json_mode: bool = False, output_last: str = "",
        resume_target: str = "", resume_last: bool = False) -> int:
    session = None
    if resume_last:
        session = sess.last_session(cfg.cwd) or sess.last_session(None, all_dirs=True)
        if session is None:
            print("error: no session to resume", file=sys.stderr)
            return 1
    elif resume_target:
        session = sess.resolve(resume_target)

    def emit(event: dict):
        if json_mode:
            print(json.dumps(event, ensure_ascii=False), flush=True)

    def notify(msg: str):
        if not json_mode:
            print(msg, flush=True)

    stream_cb = None
    if not json_mode:
        stream_cb = lambda piece: (sys.stdout.write(piece), sys.stdout.flush())

    agent = runtime.build_agent(
        cfg, session=session,
        ui_ask=None,               # non-interactive: escalations auto-deny
        ui_stream=stream_cb,
        ui_notify=notify,
        event_cb=emit)
    emit({"type": "session.created", "session_id": agent.session.id,
          "model": cfg.model, "cwd": str(cfg.cwd)})

    user_content = _content_with_images(cfg, prompt)
    try:
        final = agent.run_turn(user_content)
    except KeyboardInterrupt:
        emit({"type": "error", "message": "interrupted"})
        return 130
    if not json_mode:
        print()  # newline after stream
    if output_last:
        Path(output_last).write_text(final or "", encoding="utf-8")
    if agent.executor.mcp:
        agent.executor.mcp.close()
    return 0 if not final.startswith("[model error]") else 1


def _content_with_images(cfg, prompt: str):
    import base64
    if not cfg.images:
        return prompt
    parts = [{"type": "text", "text": prompt}]
    for img in cfg.images:
        p = Path(img)
        if not p.exists():
            print(f"warning: image not found: {img}", file=sys.stderr)
            continue
        ext = p.suffix.lower().lstrip(".") or "png"
        b64 = base64.b64encode(p.read_bytes()).decode()
        parts.append({"type": "image_url",
                      "image_url": {"url": f"data:image/{ext};base64,{b64}"}})
    return parts
