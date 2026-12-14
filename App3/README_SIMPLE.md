# Foundry Supervisor — Quick Start

## What It Does

The Supervisor acts as a "brain" that routes tasks to the right specialist:

| System | Best For | Example Tasks |
|---|---|---|
| **Harness (App5)** | Quick tasks, file ops, memory | "Fetch HN and save to headlines.md" |
| **Conductor (App4)** | Batch/overnight, verified work | "Research AI news, write brief with criteria" |
| **Codex Clone** | Deep coding, refactoring, builds | "Refactor auth module, run tests, fix failures" |

## Quick Start

```bash
# Run a single task (auto-routed)
python supervisor.py --task "fetch HN and save to headlines.md"

# Run a single task (force system)
python supervisor.py --task "refactor auth module" --system codex

# Process all queued tasks
python supervisor.py --queue

# Show status
python supervisor.py --status

# Run a demo workflow
python supervisor_advanced.py --demo
```

## Task Routing

The Supervisor uses keyword matching to route tasks:

- **Codex Clone**: refactor, patch, build, test, compile, module, class, function, import, export, dependency, package, pip, npm, make, git, commit, branch, merge
- **Conductor**: overnight, batch, schedule, cron, daily, weekly, verify, criteria, mission, queue, report, fetch, brief, summary, research, news
- **Harness**: everything else (file ops, web fetch, memory, simple shell)

## File Structure

```
supervisor/
├── supervisor.py          # Basic orchestrator (subprocess)
├── supervisor_advanced.py # Advanced orchestrator (direct import)
├── supervisor_config.json # Configuration
├── run_supervisor.bat     # Windows launcher (basic)
├── run_supervisor_advanced.bat # Windows launcher (advanced)
├── README.md              # This file
├── ARCHITECTURE.md        # Architecture docs
├── queue/                 # Pending tasks (JSON files)
├── done/                  # Successful results (by system)
│   ├── harness/
│   ├── conductor/
│   └── codex/
└── failed/                # Failed results (by system)
    ├── harness/
    ├── conductor/
    └── codex/
```

## Configuration

Edit `supervisor_config.json`:

```json
{
    "endpoint": "http://127.0.0.1:1234/v1",
    "api_key": "",
    "model": "qwen3.6-35b-a3b-uncensored-genesis-hermes-v6",
    "temperature": 0.2,
    "max_steps": 32,
    "request_timeout_sec": 600,
    "auto_approve_shell": true,
    "workspace": "C:\\Dev\\Claude\\Projects\\Stuff\\App5\\workspace",
    "memory_dir": "C:\\Dev\\Claude\\Projects\\Stuff\\App5\\memory",
    "codex_clone_dir": "C:\\Dev\\codex-clone\\codex-clone",
    "conductor_dir": "C:\\Dev\\Claude\\Projects\\Stuff\\App4",
    "harness_dir": "C:\\Dev\\Claude\\Projects\\Stuff\\App5"
}
```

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

## Troubleshooting

- **Model not responding**: Check LM Studio is running on `127.0.0.1:1234`
- **Task fails**: Check `failed/{system}/` for error details
- **Memory full**: Open `memory/ledger.json` and review entries
- **Config wrong**: Edit `supervisor_config.json`
- **Codex Clone not found**: Check `codex_clone_dir` in config
- **Conductor not found**: Check `conductor_dir` in config
