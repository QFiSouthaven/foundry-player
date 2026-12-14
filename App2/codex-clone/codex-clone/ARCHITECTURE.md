# Codex Clone — Architectural Blueprint

## Phase 1: Core Architecture Breakdown

| Layer | Module | Primary Function | Immediate Dependencies |
|---|---|---|---|
| Frontend (UI/UX) | `tui.py` — Interactive REPL | Chat loop, streaming render, slash commands, approval prompts, `!` passthrough, `@` file resolution | `agent.py`, `sessions.py`, `config.py` |
| Frontend (UI/UX) | `exec_mode.py` — Headless runner | One-shot / CI runs, `--json` JSONL event stream, auto-deny approvals | `agent.py`, `sessions.py` |
| Frontend (UI/UX) | `cli.py` — Command dispatcher | Parses all subcommands/flags (resume, fork, mcp, doctor, login…) and routes | every module below |
| Backend (Logic) | `agent.py` — Agent core | Turn loop: prompt → model → tool calls → results → repeat until final message; auto-compaction | `providers.py`, `tools.py`, `approvals.py` |
| Backend (Logic) | `providers.py` — LLM gateway | OpenAI-compatible Chat Completions client (streaming SSE + fallback); any base_url: OpenAI, Ollama, OpenRouter | stdlib HTTP only |
| Backend (Logic) | `tools.py` — Tool registry | shell, apply_patch, read_file, list_dir, update_plan, view_image, web_search, MCP tool proxying | `sandbox.py`, `apply_patch.py`, `mcp_client.py` |
| Backend (Logic) | `apply_patch.py` — Patch engine | Parses Codex patch envelope; applies Add/Update/Delete/Move with fuzzy context; writes undo backups | `sandbox.py` (path guard) |
| Backend (Logic) | `sandbox.py` + `approvals.py` — Safety core | Sandbox modes, writable-root/protected-path guard, command classifier, execpolicy rules, 4 approval policies, auto-review | `config.py` |
| Backend (Logic) | `review.py`, `agents_md.py`, `doctor.py`, `mcp_server.py` | /review presets over git diffs; AGENTS.md chain + /init; diagnostics; run *as* an MCP server | `agent.py`, `providers.py` |
| Data (Storage/State) | `config.py` | `config.toml` + profiles + `-c` overrides + feature flags + auth store | stdlib `tomllib` |
| Data (Storage/State) | `sessions.py` | JSONL transcripts, index (name/pin/archive/temp), resume/fork/delete, compaction state, undo backups | filesystem |
| Data (Storage/State) | `mcp_client.py` | MCP server registry (in config) + live stdio JSON-RPC connections | subprocess |

## Phase 2: User Journey & Data Flow

1. User runs `codexclone "fix the failing test"` (or `exec`, or `resume`).
2. `cli.py` merges config: defaults → `config.toml` → `--profile` → `-c` overrides → flags; resolves API key (env var → auth store); resolves workspace roots (cwd + `--add-dir` + tmp).
3. `sessions.py` creates (or reloads) a JSONL session; `agents_md.py` collects AGENTS.md chain; system prompt assembled with environment info, sandbox mode, and instructions.
4. The prompt enters `agent.py`, which sends the message list + tool schemas to `providers.py` → HTTP POST to the configured `base_url` `/chat/completions` (streamed).
5. Model replies with either a final message (→ step 9) or tool calls.
6. Each tool call passes through `approvals.py`: execpolicy rules → sandbox classification (safe / needs-write / needs-network / outside-workspace) → approval policy decision (allow / ask / deny). "Ask" prompts the user in the TUI; auto-denies in exec mode; optionally routed through the auto-review model.
7. Approved calls execute in `tools.py` (shell subprocess, patch application with pre-write backups, file reads, web search, MCP call). Every action is appended to the session JSONL.
8. Tool results return to `agent.py`, which loops back to step 4 (with auto-compaction if context exceeds threshold) until the model emits a final message or max-turns hits.
9. Final message streams to the user; session index updates (title, timestamps, token counts); TUI awaits next input — slash commands mutate state (model, permissions, fork, undo, review…) without leaving the loop.
10. Later, `codexclone resume --last` rebuilds messages from the JSONL and continues with full prior context; `fork`/`side` copy it; `apply` replays its last patch onto another worktree.

## Phase 3: Visual System Blueprint

```mermaid
graph TD
    subgraph UI["Frontend — UI/UX"]
        U[User terminal]
        TUI[Interactive REPL tui.py]
        EXEC[Headless exec_mode.py]
        CLI[cli.py dispatcher]
    end

    subgraph SRV["Backend — Logic/Processing"]
        AG[Agent loop agent.py]
        PROV[LLM gateway providers.py]
        APPR[Approvals + auto-review]
        SBX[Sandbox policy sandbox.py]
        TOOLS[Tool registry tools.py]
        PATCH[Patch engine apply_patch.py]
        REV[Review runner review.py]
        MCPC[MCP client]
    end

    subgraph DATA["Data — Storage/State"]
        CFG[(config.toml + auth + flags)]
        SESS[(sessions JSONL + index)]
        BAK[(undo backups)]
        AMD[(AGENTS.md chain)]
        WS[(workspace files)]
    end

    subgraph EXT["External services"]
        LLM[[Any OpenAI-compatible API - OpenAI / Ollama / OpenRouter]]
        MCPS[[MCP servers stdio]]
        WEB[[Web search]]
    end

    U -->|command + prompt| CLI
    CLI -->|interactive| TUI
    CLI -->|scripted / CI| EXEC
    CFG -->|merged settings| CLI
    AMD -->|instructions| AG
    TUI -->|user turn| AG
    EXEC -->|user turn| AG
    AG -->|messages + tool schemas| PROV
    PROV -->|HTTPS chat completions| LLM
    LLM -->|final msg or tool calls| PROV
    PROV -->|streamed reply| AG
    AG -->|proposed action| APPR
    APPR -->|classify| SBX
    APPR -->|approval prompt| TUI
    APPR -->|approved call| TOOLS
    TOOLS -->|apply_patch| PATCH
    TOOLS -->|shell / read| WS
    TOOLS -->|tools/call| MCPS
    TOOLS -->|query| WEB
    PATCH -->|writes + backups| WS
    PATCH -->|pre-edit copies| BAK
    TOOLS -->|results| AG
    AG -->|every event| SESS
    SESS -->|resume / fork context| AG
    REV -->|git diff prompt| AG
    AG -->|final answer| TUI
    AG -->|JSONL events| EXEC
```
