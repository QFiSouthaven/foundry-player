"""
Foundry Harness - AnythingLLM MCP installer / repairer
=======================================================
Registers (or repairs) the foundry-harness MCP server in AnythingLLM's config,
using YOUR exact Python path so it always launches. Safe: backs up the config
first and merges - it never removes other servers you may add later.

Run:  python install_mcp.py
Then fully quit and reopen AnythingLLM, go to Settings -> Agent Skills,
and you should see 'foundry-harness' tools listed.
"""

import json
import os
import shutil
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent


def find_config():
    candidates = []
    appdata = os.environ.get("APPDATA")
    if appdata:
        candidates.append(Path(appdata) / "anythingllm-desktop" / "storage" / "plugins" / "anythingllm_mcp_servers.json")
    home = Path.home()
    candidates += [
        home / "Library" / "Application Support" / "anythingllm-desktop" / "storage" / "plugins" / "anythingllm_mcp_servers.json",
        home / ".config" / "anythingllm-desktop" / "storage" / "plugins" / "anythingllm_mcp_servers.json",
    ]
    for c in candidates:
        if c.exists():
            return c
    return None


def main():
    cfg_path = find_config()
    if len(sys.argv) > 1:
        cfg_path = Path(sys.argv[1])
    if cfg_path is None or not cfg_path.exists():
        print("Could not find anythingllm_mcp_servers.json automatically.")
        print("Open AnythingLLM once (Settings -> Agent Skills) so it creates the file, then rerun.")
        print("Or pass the path directly:  python install_mcp.py <path-to-json>")
        sys.exit(1)

    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("mcpServers", {})

    backup = cfg_path.with_suffix(".json.bak-" + time.strftime("%Y%m%d%H%M%S"))
    shutil.copy2(cfg_path, backup)

    data["mcpServers"]["foundry-harness"] = {
        "command": sys.executable,
        "args": [str(SCRIPT_DIR / "mcp_server.py")],
        "env": {
            "HARNESS_WORKSPACE": str(SCRIPT_DIR / "workspace"),
            "HARNESS_MEMORY_DIR": str(SCRIPT_DIR / "memory"),
            "HARNESS_ALLOW_SHELL": "false",
        },
    }
    cfg_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print("Installed 'foundry-harness' MCP server into:")
    print(f"  {cfg_path}")
    print(f"  (backup saved: {backup.name})")
    print(f"  python used : {sys.executable}")
    print()
    print("Next: fully quit AnythingLLM, reopen it, Settings -> Agent Skills.")
    print("Then in any workspace chat: '@agent list the files in your workspace'")


if __name__ == "__main__":
    main()
