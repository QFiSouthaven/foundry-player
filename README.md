# Foundry

A zero-dependency, pure-stdlib Python suite of local-LLM agent tools. One shared brain (LM Studio / Ollama via an OpenAI-compatible API), several mouths: a deep coding agent, a task router, a verified mission runner, a quick agent harness with GUI and MCP server, and a lead-generation pipeline. No pip installs, no accounts, no subscription — just Python 3.10+ and a local model server.

Registered in the **Live4Ever tool belt** as **`foundry-player`** (`tools/foundry-player.tool.json`; belt launch: `run.bat --gui`).

## The apps

| App | Name | What it does |
|---|---|---|
| **App2** | [Codex Clone](App2/codex-clone/codex-clone/README.md) | Zero-dependency clone of the OpenAI Codex CLI: a terminal coding agent that reads your repo, edits files, runs commands, and verifies its work. Sandbox modes, approvals, sessions, MCP. Works with any OpenAI-compatible endpoint (Ollama, OpenRouter, API key). |
| **App3** | [Supervisor](App3/README.md) | The routing "brain": classifies a natural-language task by keywords and sends it to the right specialist (Harness / Conductor / Codex Clone). Also manages the task queue and the shared memory ledger. |
| **App4** | [Conductor](App4/README.md) | Batch/overnight mission runner. Missions drop into `App4/missions/inbox/`, run through the Harness agent loop, and are machine-verified against acceptance criteria (`file_exists`, `file_contains`, `file_min_bytes`, `answer_contains`) with bounded heal cycles. Dashboard in `dashboard.html`. |
| **App5** | [Harness](App5/README.md) | The quick agent runtime: 9-tool toolbox (fs read/write/append/list/search, shell, web fetch, memory save/recall) driving any local model. Standalone chat, Tkinter GUI, and an MCP server — all sharing one memory ledger. |
| **App6** | [Client Finder](App6/client-finder/README.md) | Autonomous find → build → test → sell lead-generation pipeline: discovers opportunities, generates project builds, tests them, and drafts outreach. Data lives as JSON under `App6/client-finder/data/pipeline/`. |

Shared long-term memory: `App5/memory/ledger.json` (plain JSON, readable by every app and by AnythingLLM).

## Using `run.bat` (the single entry point)

```
run.bat --gui              Launch the graphical interface (no terminal)
run.bat --quick "task"     Run a task directly via the Harness (fastest)
run.bat --task "task"      Auto-route to the best system via the Supervisor
run.bat --queue            Process all queued tasks
run.bat --status           Show queue + memory summary
run.bat --selftest         Run the full system self-test (harness + conductor + MCP)
```

Routing: quick tasks (file ops, web fetch) → `--quick`; batch/verified missions and deep coding → `--task`.

`start-harness.bat "task"` is a thin wrapper around `run.bat --quick %*` (the launcher referenced in `update-notes.txt`).

## Requirement: LM Studio on port 1234

The Harness (and everything that reuses it, including the Conductor) talks to **LM Studio at `http://127.0.0.1:1234/v1`** (see `App5/harness_config.json`). Start LM Studio, load a model, and start the server (Developer tab → Start Server) before running anything. The `model` field is blank (`""`) — the harness auto-detects whatever model is loaded via `detect_model`. To pin a specific model, set `model` to its exact LM Studio name.

## MCP servers

- `App5/mcp_server.py` — **foundry-harness**: the 9 Harness tools spoken over MCP (stdio) for AnythingLLM `@agent`. Repair registration with `python App5/install_mcp.py`.
- `App4/mcp_server.py` — **foundry-conductor**: mission queue tools (submit/list/result) over MCP. Repair with `python App4/install_mcp.py`.
- `App2/codex-clone/codex-clone/codexclone/mcp_server.py` — exposes the Codex Clone itself as an MCP tool (`mcp-server.bat`).

## Known quirks

- **App6 was misfiled (fixed 2026-12-09).** The real ~1,500-line client-finder code lived under `App5\Leads\App6\client-finder` while `App6\client-finder` was an empty directory shell. Nothing imported the misfiled path (no `.py` file anywhere references it; only historical `App5\runs\*.json` transcripts and App6's own `data\pipeline\builds.json` mention old absolute paths under the original `C:\Dev\player` root), so the code was moved into `App6\client-finder`. Left behind at the old location: the empty directory skeleton and the original one-line `scripts\pipeline\__init__.py` (the shell's empty `__init__.py` was kept, per no-overwrite policy).
- **`start-harness.bat` was missing** (referenced in `update-notes.txt`); it has been recreated as a thin wrapper over `run.bat --quick`.
- **Stray `use` file** (a help line captured by a redirect typo) was moved to `_junk\use`.
- **Stale absolute paths**: `App5\runs\*.json` transcripts and `App6/client-finder/data/pipeline/builds.json` contain paths from the original install root `C:\Dev\player`. They are historical records, not live references.
- `App5\workspace\` holds historical scratch files (`run_unified*`, `patch_harness.py`, …) from earlier iterations — left untouched.
