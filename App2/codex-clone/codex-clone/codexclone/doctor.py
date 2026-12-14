"""codexclone doctor — environment / config / auth diagnostics."""
from __future__ import annotations

import os
import platform
import shutil
import sys

from . import config as cfgmod, sessions as sess


def run(cfg) -> int:
    ok = True

    def line(label, good, detail=""):
        nonlocal ok
        mark = "✔" if good else "✘"
        if not good:
            ok = False
        print(f"  {mark} {label:<28} {detail}")

    print("codexclone doctor\n")
    line("python", sys.version_info >= (3, 9), platform.python_version())
    line("platform", True, f"{platform.system()} {platform.release()}")
    line("config file", True, str(cfgmod.config_path()) +
         ("" if cfgmod.config_path().exists() else " (not created yet — defaults active)"))
    try:
        p = cfg.provider()
        line("model provider", True, f"{cfg.get('model_provider')} → {p.get('base_url')}")
        key = cfg.api_key()
        needs_key = bool(p.get("env_key"))
        line("api key", (not needs_key) or bool(key),
             "present" if key else
             (f"missing — set {p.get('env_key')} or run: codexclone login --with-api-key"
              if needs_key else "not required (local provider)"))
    except SystemExit as e:
        line("model provider", False, str(e))
    line("model", True, cfg.model)
    line("git", shutil.which("git") is not None,
         shutil.which("git") or "not found (needed for /diff, /review, /init)")
    rows = sess.list_sessions(all_dirs=True, include_archived=True)
    line("sessions", True, f"{len(rows)} stored in {cfgmod.home() / 'sessions'}")
    mcps = cfg.get("mcp_servers") or {}
    line("mcp servers", True, ", ".join(mcps) if mcps else "none configured")
    line("sandbox mode", True, cfg.get("sandbox_mode"))
    line("approval policy", True, cfg.get("approval_policy"))
    feats = cfg.get("features") or {}
    line("features", True, ", ".join(f"{k}={v}" for k, v in feats.items()))
    print("\n" + ("all good" if ok else "issues found — see ✘ above"))
    return 0 if ok else 1
