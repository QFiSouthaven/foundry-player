"""
Foundry Supervisor Advanced — Direct integration with all three systems
========================================================================

This version imports the Harness and Conductor directly (no subprocess),
giving us:
  - Shared Toolbox instance (one memory ledger, one workspace)
  - Real-time progress tracking
  - Cross-system state sharing
  - Faster execution (no Python startup per task)

Usage:
  python supervisor_advanced.py --task "your task"
  python supervisor_advanced.py --task "your task" --system codex
  python supervisor_advanced.py --queue
  python supervisor_advanced.py --status
  python supervisor_advanced.py --demo  (run a sample workflow)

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
# Harness runner (App5) — direct import
# ---------------------------------------------------------------------------

def run_harness_direct(cfg, task):
    """Run a task through the Harness using direct import (no subprocess)."""
    print(f"\n[Harness] Running: {task[:80]}...")

    # Add harness to path
    sys.path.insert(0, str(APP5_DIR))

    try:
        from harness import Agent, load_config as harness_load_config
        from toolbox import Toolbox

        # Build harness config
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

        # Create agent
        agent = Agent(harness_cfg, auto_yes=True, quiet=False)
        agent.box.memory_dir = Path(cfg["memory_dir"])
        agent.box.ledger_path = LEDGER_PATH

        # Run task
        result = agent.run(task)

        return {
            "system": "harness",
            "success": True,
            "output": result[:2000],
        }

    except Exception as e:
        return {
            "system": "harness",
            "success": False,
            "output": f"[ERROR: {e}]",
        }


# ---------------------------------------------------------------------------
# Conductor runner (App4) — direct import
# ---------------------------------------------------------------------------

def run_conductor_direct(cfg, task, criteria=None):
    """Run a task through the Conductor using direct import (no subprocess)."""
    print(f"\n[Conductor] Queuing mission: {task[:80]}...")

    # Add conductor to path
    sys.path.insert(0, str(APP4_DIR))

    try:
        from conductor import submit_mission, run_mission, prepare

        # Prepare conductor
        c_cfg, harness_mod, toolbox_mod = prepare({
            "harness_dir": str(APP5_DIR),
            "endpoint": cfg["endpoint"],
            "api_key": cfg["api_key"],
            "model": cfg["model"],
            "temperature": cfg["temperature"],
            "max_steps": cfg["max_steps"],
            "request_timeout_sec": cfg["request_timeout_sec"],
            "poll_seconds": 20,
            "heal_cycles": 2,
            "allow_shell": False,
            "workspace": cfg["workspace"],
            "memory_dir": cfg["memory_dir"],
        })

        # Create mission
        mission = {
            "name": f"supervisor-{datetime.now().strftime('%Y%m%d-%H%M%S')}",
            "goal": task,
            "context": "",
            "criteria": criteria or [],
            "heal_cycles": 2,
            "max_steps": cfg["max_steps"],
        }

        # Run mission
        result = run_mission(mission, c_cfg, harness_mod, toolbox_mod, quiet=False)

        return {
            "system": "conductor",
            "success": True,
            "output": result[:2000],
        }

    except Exception as e:
        return {
            "system": "conductor",
            "success": False,
            "output": f"[ERROR: {e}]",
        }


# ---------------------------------------------------------------------------
# Codex Clone runner — subprocess (needs its own env)
# ---------------------------------------------------------------------------

def run_codex_clone(cfg, task):
    """Run a task through Codex Clone (subprocess, needs its own env)."""
    print(f"\n[Codex Clone] Running: {task[:80]}...")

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
                result = run_harness_direct(cfg, task)
            elif system == "conductor":
                result = run_conductor_direct(cfg, task)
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
# Demo workflow
# ---------------------------------------------------------------------------

def run_demo(cfg):
    """Run a sample all-day workflow to prove the system works."""
    print("\n" + "="*60)
    print("DEMO: All-Day Autonomous Workflow")
    print("="*60)

    # Step 1: Quick task via Harness
    print("\n[Step 1] Harness: Fetch HN and save to headlines.md")
    result1 = run_harness_direct(cfg, "Fetch https://news.ycombinator.com and save the top 5 headlines to headlines.md")
    print(f"  Result: {'OK' if result1['success'] else 'FAIL'}")

    # Step 2: Batch task via Conductor
    print("\n[Step 2] Conductor: Research AI news with verification")
    result2 = run_conductor_direct(cfg, "Research the latest AI news and write a brief to ai-brief.md", criteria=[
        {"check": "file_exists", "path": "ai-brief.md"},
        {"check": "file_min_bytes", "path": "ai-brief.md", "bytes": 100},
    ])
    print(f"  Result: {'OK' if result2['success'] else 'FAIL'}")

    # Step 3: Deep coding via Codex Clone
    print("\n[Step 3] Codex Clone: Create a Python script")
    result3 = run_codex_clone(cfg, "Create a Python script called hello.py that prints 'Hello from Codex Clone'")
    print(f"  Result: {'OK' if result3['success'] else 'FAIL'}")

    # Step 4: Memory recall
    print("\n[Step 4] Memory: What did we do?")
    memory = recall_memory("")
    print(f"  Memory entries: {len(json.loads(memory))}")

    print("\n" + "="*60)
    print("DEMO COMPLETE")
    print("="*60)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Foundry Supervisor Advanced")
    parser.add_argument("--task", help="Run a single task")
    parser.add_argument("--queue", action="store_true", help="Process all queued tasks")
    parser.add_argument("--status", action="store_true", help="Show queue + memory status")
    parser.add_argument("--system", choices=["harness", "conductor", "codex"], help="Force system for --task")
    parser.add_argument("--config", help="Path to config file")
    parser.add_argument("--demo", action="store_true", help="Run a sample workflow")

    args = parser.parse_args()

    cfg = load_config()
    if args.config:
        cfg_path = Path(args.config)
        if cfg_path.exists():
            user_cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            cfg.update(user_cfg)

    if args.demo:
        run_demo(cfg)

    elif args.task:
        system = args.system or classify_task(args.task)
        if system == "harness":
            result = run_harness_direct(cfg, args.task)
        elif system == "conductor":
            result = run_conductor_direct(cfg, args.task)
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
