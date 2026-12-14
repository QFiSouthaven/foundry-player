"""
Foundry Supervisor — Orchestrates Harness (App5), Conductor (App4), and Codex Clone
===============================================================================

A single brain with three mouths:
  - Harness: quick tasks (file ops, web fetch, memory, simple shell)
  - Conductor: batch/overnight missions with verification
  - Codex Clone: deep coding work (patching, refactoring, builds)

All three share:
  - The same LLM endpoint (LM Studio / Ollama / OpenRouter)
  - The same workspace folder
  - The same memory ledger

Usage:
  python supervisor.py --task "fetch HN and save to headlines.md"
  python supervisor.py --task "refactor the auth module in codex-clone"
  python supervisor.py --task "run all tests and fix failures"
  python supervisor.py --queue  (process all queued tasks)
  python supervisor.py --status (show queue + memory summary)

"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent
BASE_DIR = SCRIPT_DIR.parent  # "Stuff" folder
APP5_DIR = BASE_DIR / "App5"  # Harness
APP4_DIR = BASE_DIR / "App4"  # Conductor
CODEX_DIR = Path(r"C:\Dev\codex-clone\codex-clone")

# Shared resources
WORKSPACE_DIR = APP5_DIR / "workspace"
MEMORY_DIR = APP5_DIR / "memory"
LEDGER_PATH = MEMORY_DIR / "ledger.json"

# Task queue
QUEUE_DIR = SCRIPT_DIR / "queue"
DONE_DIR = SCRIPT_DIR / "done"
FAILED_DIR = SCRIPT_DIR / "failed"

# Config
CONFIG_PATH = SCRIPT_DIR / "supervisor_config.json"
DEFAULT_CONFIG = {
    "endpoint": "http://127.0.0.1:1234/v1",
    "api_key": "",
    "model": "",
    "temperature": 0.2,
    "max_steps": 32,
    "request_timeout_sec": 600,
    "auto_approve_shell": True,
    "workspace": str(WORKSPACE_DIR),
    "memory_dir": str(MEMORY_DIR),
    "codex_clone_dir": str(CODEX_DIR),
    "conductor_dir": str(APP4_DIR),
    "harness_dir": str(APP5_DIR),
}


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        try:
            user_cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            cfg.update({k: v for k, v in user_cfg.items() if k in DEFAULT_CONFIG})
        except json.JSONDecodeError:
            pass
    return cfg


# ---------------------------------------------------------------------------
# Memory ledger
# ---------------------------------------------------------------------------

def load_ledger():
    if LEDGER_PATH.exists():
        try:
            data = json.loads(LEDGER_PATH.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
        except (json.JSONDecodeError, OSError):
            pass
    return []


def save_to_memory(key, content, tags=""):
    ledger = load_ledger()
    entry = {
        "key": key,
        "content": content,
        "tags": tags,
        "timestamp": datetime.now().isoformat(),
    }
    ledger.append(entry)
    LEDGER_PATH.write_text(json.dumps(ledger, indent=2, ensure_ascii=False), encoding="utf-8")
    return f"OK: saved memory '{key}'"


def recall_memory(query):
    ledger = load_ledger()
    if not query:
        return json.dumps(ledger[-20:], indent=2, ensure_ascii=False) if ledger else "(empty)"
    query_l = query.lower()
    hits = []
    for entry in ledger:
        if query_l in entry.get("key", "").lower() or query_l in entry.get("content", "").lower():
            hits.append(f"[{entry.get('timestamp', '?')}] {entry['key']}: {entry['content'][:200]}")
    return "\n".join(hits[-20:]) if hits else "No matches found."


# ---------------------------------------------------------------------------
# Task routing
# ---------------------------------------------------------------------------

def classify_task(task_text):
    """Decide which system handles this task."""
    low = task_text.lower()

    # Codex Clone: deep coding, patching, refactoring, builds
    coding_keywords = [
        "refactor", "patch", "rewrite", "build", "test", "compile",
        "module", "class", "function", "method", "import", "export",
        "dependency", "package", "install", "pip", "npm", "make",
        "git", "commit", "branch", "merge", "pull request",
        "codex", "clone", "apply_patch", "shell", "read_file",
    ]
    if any(kw in low for kw in coding_keywords):
        return "codex"

    # Conductor: batch, overnight, scheduled, verified
    batch_keywords = [
        "overnight", "batch", "schedule", "cron", "daily", "weekly",
        "verify", "criteria", "mission", "queue", "report",
        "fetch", "brief", "summary", "research", "news",
    ]
    if any(kw in low for kw in batch_keywords):
        return "conductor"

    # Harness: everything else (quick tasks)
    return "harness"


# ---------------------------------------------------------------------------
# Harness runner (App5)
# ---------------------------------------------------------------------------

def run_harness(cfg, task):
    """Run a task through the Harness (App5)."""
    print(f"\n[Harness] Running: {task[:80]}...")

    # Build harness config override
    harness_cfg = {
        "endpoint": cfg["endpoint"],
        "api_key": cfg["api_key"],
        "model": cfg["model"],
        "temperature": cfg["temperature"],
        "max_steps": cfg["max_steps"],
        "request_timeout_sec": cfg["request_timeout_sec"],
        "auto_approve_shell": cfg["auto_approve_shell"],
        "workspace": cfg["workspace"],
    }

    # Write temp config
    temp_cfg = APP5_DIR / "supervisor_temp_config.json"
    temp_cfg.write_text(json.dumps(harness_cfg, indent=2), encoding="utf-8")

    # Run harness
    cmd = [
        sys.executable,
        str(APP5_DIR / "harness.py"),
        "--config", str(temp_cfg),
        "--yes",
        "--task", task,
    ]

    try:
        result = subprocess.run(
            cmd,
            cwd=str(APP5_DIR),
            capture_output=True,
            text=True,
            timeout=cfg["request_timeout_sec"],
        )
        output = result.stdout + result.stderr
        success = result.returncode == 0
    except subprocess.TimeoutExpired:
        output = "[TIMEOUT]"
        success = False
    except Exception as e:
        output = f"[ERROR: {e}]"
        success = False

    # Clean up
    if temp_cfg.exists():
        temp_cfg.unlink()

    # Save to memory
    save_to_memory(
        f"harness/{datetime.now().strftime('%Y%m%d-%H%M%S')}",
        f"Task: {task}\nResult: {output[:500]}",
        "harness,task"
    )

    return {
        "system": "harness",
        "success": success,
        "output": output[:2000],
    }


# ---------------------------------------------------------------------------
# Conductor runner (App4)
# ---------------------------------------------------------------------------

def run_conductor(cfg, task, criteria=None):
    """Run a task through the Conductor (App4) as a mission."""
    print(f"\n[Conductor] Queuing mission: {task[:80]}...")

    # Build mission JSON
    mission = {
        "name": f"supervisor-{datetime.now().strftime('%Y%m%d-%H%M%S')}",
        "goal": task,
        "context": "",
        "criteria": [],
        "heal_cycles": 2,
        "max_steps": cfg["max_steps"],
    }

    # Add criteria if provided
    if criteria:
        for c in criteria:
            mission["criteria"].append(c)

    # Write mission to inbox
    inbox_dir = APP4_DIR / "missions" / "inbox"
    inbox_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    mission_file = inbox_dir / f"{stamp}__{mission['name']}.json"
    mission_file.write_text(json.dumps(mission, indent=2), encoding="utf-8")

    # Run conductor once
    cmd = [
        sys.executable,
        str(APP4_DIR / "conductor.py"),
        "--once",
    ]

    try:
        result = subprocess.run(
            cmd,
            cwd=str(APP4_DIR),
            capture_output=True,
            text=True,
            timeout=cfg["request_timeout_sec"],
        )
        output = result.stdout + result.stderr
        success = result.returncode == 0
    except subprocess.TimeoutExpired:
        output = "[TIMEOUT]"
        success = False
    except Exception as e:
        output = f"[ERROR: {e}]"
        success = False

    # Save to memory
    save_to_memory(
        f"conductor/{datetime.now().strftime('%Y%m%d-%H%M%S')}",
        f"Mission: {task}\nResult: {output[:500]}",
        "conductor,mission"
    )

    return {
        "system": "conductor",
        "success": success,
        "output": output[:2000],
    }


# ---------------------------------------------------------------------------
# Codex Clone runner
# ---------------------------------------------------------------------------

def run_codex_clone(cfg, task):
    """Run a task through Codex Clone."""
    print(f"\n[Codex Clone] Running: {task[:80]}...")

    # Build codex config
    codex_cfg = {
        "model": cfg["model"],
        "model_provider": "ollama" if "ollama" in cfg["endpoint"] else "openai",
        "sandbox_mode": "workspace-write",
        "approval_policy": "never",
    }

    # Write codex config
    codex_config_dir = Path.home() / ".codexclone"
    codex_config_dir.mkdir(parents=True, exist_ok=True)
    config_file = codex_config_dir / "config.toml"

    # Read existing config if present
    existing = ""
    if config_file.exists():
        existing = config_file.read_text(encoding="utf-8")

    # Append our settings
    with open(config_file, "a", encoding="utf-8") as f:
        f.write(f"\nmodel = \"{cfg['model']}\"\n")
        f.write(f"model_provider = \"{codex_cfg['model_provider']}\"\n")
        f.write(f"sandbox_mode = \"{codex_cfg['sandbox_mode']}\"\n")
        f.write(f"approval_policy = \"{codex_cfg['approval_policy']}\"\n")

    # Run codex clone in exec mode
    cmd = [
        sys.executable,
        "-m", "codexclone",
        "exec",
        "--yolo",
        "--cd", cfg["workspace"],
        task,
    ]

    try:
        result = subprocess.run(
            cmd,
            cwd=str(CODEX_DIR),
            capture_output=True,
            text=True,
            timeout=cfg["request_timeout_sec"],
        )
        output = result.stdout + result.stderr
        success = result.returncode == 0
    except subprocess.TimeoutExpired:
        output = "[TIMEOUT]"
        success = False
    except Exception as e:
        output = f"[ERROR: {e}]"
        success = False

    # Save to memory
    save_to_memory(
        f"codex/{datetime.now().strftime('%Y%m%d-%H%M%S')}",
        f"Task: {task}\nResult: {output[:500]}",
        "codex,task"
    )

    return {
        "system": "codex",
        "success": success,
        "output": output[:2000],
    }


# ---------------------------------------------------------------------------
# Task queue
# ---------------------------------------------------------------------------

def queue_task(task, system=None):
    """Add a task to the queue."""
    QUEUE_DIR.mkdir(parents=True, exist_ok=True)

    task_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    task_file = QUEUE_DIR / f"{task_id}.json"

    task_data = {
        "id": task_id,
        "task": task,
        "system": system or classify_task(task),
        "status": "pending",
        "created": datetime.now().isoformat(),
    }

    task_file.write_text(json.dumps(task_data, indent=2), encoding="utf-8")
    return f"Queued: {task_id} ({task_data['system']})"


def process_queue(cfg):
    """Process all pending tasks in the queue."""
    if not QUEUE_DIR.exists():
        return "No queue directory found."

    tasks = sorted(QUEUE_DIR.glob("*.json"))
    if not tasks:
        return "Queue is empty."

    results = []
    for task_file in tasks:
        try:
            task_data = json.loads(task_file.read_text(encoding="utf-8"))
            task = task_data["task"]
            system = task_data.get("system", classify_task(task))

            # Run the task
            if system == "harness":
                result = run_harness(cfg, task)
            elif system == "conductor":
                result = run_conductor(cfg, task)
            elif system == "codex":
                result = run_codex_clone(cfg, task)
            else:
                result = {"system": system, "success": False, "output": f"Unknown system: {system}"}

            # Move to done/failed
            if result["success"]:
                done_dir = DONE_DIR / system
                done_dir.mkdir(parents=True, exist_ok=True)
                result_file = done_dir / f"{task_file.stem}.json"
                result_file.write_text(json.dumps(result, indent=2), encoding="utf-8")
            else:
                failed_dir = FAILED_DIR / system
                failed_dir.mkdir(parents=True, exist_ok=True)
                result_file = failed_dir / f"{task_file.stem}.json"
                result_file.write_text(json.dumps(result, indent=2), encoding="utf-8")

            # Remove from queue
            task_file.unlink()

            results.append(f"[{system.upper()}] {task[:60]}... -> {'OK' if result['success'] else 'FAIL'}")

        except Exception as e:
            results.append(f"[ERROR] {task_file.stem}: {e}")

    return "\n".join(results) if results else "No tasks processed."


# ---------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------

def show_status(cfg):
    """Show queue status and memory summary."""
    lines = []

    # Queue status
    if QUEUE_DIR.exists():
        pending = list(QUEUE_DIR.glob("*.json"))
        lines.append(f"Queue: {len(pending)} pending tasks")
        for p in pending[:5]:
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                lines.append(f"  - [{data.get('system', '?')}] {data['task'][:60]}...")
            except:
                lines.append(f"  - {p.name}")
    else:
        lines.append("Queue: empty")

    # Memory summary
    ledger = load_ledger()
    lines.append(f"\nMemory: {len(ledger)} entries")
    if ledger:
        lines.append("Recent entries:")
        for entry in ledger[-5:]:
            lines.append(f"  - [{entry.get('timestamp', '?')}] {entry['key']}: {entry['content'][:80]}...")

    # System status
    lines.append(f"\nConfig:")
    lines.append(f"  Endpoint: {cfg['endpoint']}")
    lines.append(f"  Model: {cfg['model'] or 'auto-detect'}")
    lines.append(f"  Workspace: {cfg['workspace']}")
    lines.append(f"  Max steps: {cfg['max_steps']}")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Foundry Supervisor")
    parser.add_argument("--task", help="Run a single task")
    parser.add_argument("--queue", action="store_true", help="Process all queued tasks")
    parser.add_argument("--status", action="store_true", help="Show queue + memory status")
    parser.add_argument("--system", choices=["harness", "conductor", "codex"], help="Force system for --task")
    parser.add_argument("--config", help="Path to config file")

    args = parser.parse_args()

    cfg = load_config()
    if args.config:
        cfg_path = Path(args.config)
        if cfg_path.exists():
            user_cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            cfg.update(user_cfg)

    if args.task:
        system = args.system or classify_task(args.task)
        if system == "harness":
            result = run_harness(cfg, args.task)
        elif system == "conductor":
            result = run_conductor(cfg, args.task)
        elif system == "codex":
            result = run_codex_clone(cfg, args.task)
        else:
            print(f"Unknown system: {system}")
            return 1

        print(f"\nResult ({result['system']}): {'OK' if result['success'] else 'FAIL'}")
        print(result["output"][:1000])

    elif args.queue:
        print(process_queue(cfg))

    elif args.status:
        print(show_status(cfg))

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
