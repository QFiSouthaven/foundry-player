# codexclone

An open, **zero-dependency** clone of the OpenAI Codex CLI: a terminal coding agent that reads your repo, edits files, runs commands, and verifies its work — with Codex's sandbox modes, approval policies, sessions, MCP support, and slash commands.

Because it speaks to **any OpenAI-compatible endpoint**, it keeps working after your subscription ends: point it at your own API key, OpenRouter, or a **free local model via Ollama**.

See `FEATURES.md` for the complete Codex feature inventory and exactly what this clone covers. See `ARCHITECTURE.md` for the system blueprint.

## Install

Requires Python 3.9+ (no other dependencies).

```bash
cd codex-clone
pip install -e .
codexclone doctor        # check your setup
```

## Windows: double-click launchers (no terminal needed)

Every workflow has a `.bat` you can double-click. `start.bat` auto-installs on first run; all the others reuse it, so there is nothing to set up.

| Launcher | What it does |
|---|---|
| `start.bat` | Chat with the agent (the main entry point) |
| `resume-last.bat` | Continue your most recent session |
| `resume.bat` | Pick an older session from a list |
| `do-task.bat` | Type one task, agent does it and exits |
| `review-my-changes.bat` | Code-review uncommitted changes (needs git) |
| `settings.bat` | Open the config file (switch model/provider) |
| `setup-api-key.bat` | Store an API key (skip if using Ollama) |
| `remove-api-key.bat` | Delete the stored key |
| `doctor.bat` | Diagnose problems |
| `run-tests.bat` | Verify the install with the built-in test suite |
| `mcp-server.bat` | Let other apps use codexclone as a tool |
| `reinstall.bat` | Repair a broken install |
| `uninstall.bat` | Remove codexclone |
| `help.bat` | This list + the full command reference |

## Pick a backend (one of these)

**Free, local (recommended once your subscription lapses)** — install [Ollama](https://ollama.com), then:

```bash
ollama pull qwen2.5-coder:14b     # or any tool-calling coding model
codexclone -c model_provider=ollama -m qwen2.5-coder:14b
```

**OpenAI API key (pay-per-use, no subscription):**

```bash
codexclone login --with-api-key   # paste your key; or set OPENAI_API_KEY
codexclone -m gpt-5.5
```

**OpenRouter (one key, many models):**

```bash
set OPENROUTER_API_KEY=...        # export on macOS/Linux
codexclone -c model_provider=openrouter -m anthropic/claude-sonnet-4.5
```

Make a choice permanent in `~/.codexclone/config.toml`:

```toml
model = "qwen2.5-coder:14b"
model_provider = "ollama"

[profiles.cloud]
model = "gpt-5.5"
model_provider = "openai"
```

Then `codexclone -p cloud` switches profiles.

## Use it

```bash
codexclone                          # interactive session in this repo
codexclone "explain this codebase"  # with an initial prompt
codexclone exec "fix the failing test"          # non-interactive / CI
codexclone exec --json "add a Makefile"         # JSONL event stream
codexclone exec resume --last "now add tests"   # continue a run
codexclone resume                   # session picker  (--last / <ID> / --all)
codexclone review uncommitted       # code review before you commit
```

Inside a session: `/help` lists everything — `/model`, `/permissions`, `/status`, `/diff`, `/undo`, `/compact`, `/init`, `/review`, `/plan`, `/mcp`, `/fork`, `/side`, `/back`, `/title`, `/pin`, `/copy`, `/editor`, `/theme`, plus `!cmd` to run shell yourself and `@file` fuzzy references. Drop `.md` files in `~/.codexclone/prompts/` to create your own slash commands.

## Safety model

Same two dials as Codex:

- `--sandbox read-only | workspace-write | danger-full-access`
- `--ask-for-approval untrusted | on-request | on-failure | never`
- Presets: `/permissions read-only|auto|full-access`, `--full-auto`, `--yolo`

Writes are hard-blocked outside your workspace roots (cwd + `--add-dir` + temp), `.git`/`.codexclone`/`.agents` are always read-only, network-touching commands need approval unless enabled, and `~/.codexclone/execpolicy.toml` rules can allow/prompt/block specific commands. **Honest limitation:** unlike Codex there is no OS-kernel sandbox — enforcement is at the policy layer, so keep approvals on for untrusted repos.

## MCP

```bash
codexclone mcp add github -- npx -y @modelcontextprotocol/server-github
codexclone mcp list
codexclone mcp-server     # run codexclone AS an MCP server for other agents
```

## Tests

```bash
python3 tests/e2e_test.py   # 34 end-to-end checks against a scripted mock model
```
