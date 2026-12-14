# Foundry Supervisor

Orchestrates all three Foundry systems into one autonomous workflow engine.

## What It Does

The Supervisor acts as a "brain" that routes tasks to the right specialist:

| System | Best For | Example Tasks |
|---|---|---|
| **Harness (App5)** | Quick tasks, file ops, memory | "Fetch HN and save to headlines.md" |
| **Conductor (App4)** | Batch/overnight, verified work | "Research AI news, write brief with criteria" |
| **Codex Clone** | Deep coding, refactoring, builds | "Refactor auth module, run tests, fix failures" |

## How It Works

1. **You give a task** — natural language, no JSON needed
2. **Supervisor classifies** — decides which system handles it best
3. **System executes** — Harness/Conductor/Codex runs the task
4. **Result saved** — output goes to `done/` or `failed/`, summary to memory
5. **Memory updated** — every task distills its outcome to the shared ledger

## Usage

```bash
# Run a single task (auto-routed)
python supervisor.py --task "fetch HN and save to headlines.md"

# Run a single task (force system)
python supervisor.py --task "refactor auth module" --system codex

# Process all queued tasks
python supervisor.py --queue

# Show status
python supervisor.py --status

# Queue a task for later
echo {"task": "run all tests", "system": "codex"} > queue/001.json
python supervisor.py --queue
```

## Task Routing Rules

The Supervisor uses keyword matching to route tasks:

- **Codex Clone**: refactor, patch, build, test, compile, module, class, function, import, export, dependency, package, pip, npm, make, git, commit, branch, merge
- **Conductor**: overnight, batch, schedule, cron, daily, weekly, verify, criteria, mission, queue, report, fetch, brief, summary, research, news
- **Harness**: everything else (file ops, web fetch, memory, simple shell)

## File Structure

```
supervisor/
├── supervisor.py          # Main orchestrator
├── supervisor_config.json # Configuration
├── run_supervisor.bat     # Windows launcher
├── README.md              # This file
├── queue/                 # Pending tasks (JSON files)
├── done/                  # Successful results (by system)
└── failed/                # Failed results (by system)
```

## Shared Resources

All three systems share:
- **Workspace**: `App5/workspace/` — all file operations happen here
- **Memory**: `App5/memory/ledger.json` — persistent memory across all systems
- **LLM Endpoint**: Same model server (LM Studio / Ollama / OpenRouter)

## Example Workflow

```
1. You: "Build the whole project and run all tests"
2. Supervisor → routes to Codex Clone (has "build", "test")
3. Codex Clone runs, auto-compacts context as needed
4. Result saved to done/codex/
5. Memory updated with outcome

Later:
1. You: "Fetch HN, write brief, save to memory"
2. Supervisor → routes to Conductor (has "fetch", "brief")
3. Conductor runs mission with verification
4. Result saved to done/conductor/
5. Memory updated with outcome

Later:
1. You: "What missions keep failing?"
2. Supervisor → recalls from memory ledger
3. Shows recent failures
```

## Advanced: Custom Task Queue

Create JSON files in `queue/` for batch processing:

```json
{
    "task": "refactor the auth module in codex-clone",
    "system": "codex",
    "criteria": [
        {"check": "file_exists", "path": "codexclone/auth.py"},
        {"check": "file_min_bytes", "path": "codexclone/auth.py", "bytes": 1000}
    ]
}
```

Then run:
```bash
python supervisor.py --queue
```

## Troubleshooting

- **Model not responding**: Check LM Studio is running on `127.0.0.1:1234`
- **Task fails**: Check `failed/{system}/` for error details
- **Memory full**: Open `memory/ledger.json` and review entries
- **Config wrong**: Edit `supervisor_config.json`
