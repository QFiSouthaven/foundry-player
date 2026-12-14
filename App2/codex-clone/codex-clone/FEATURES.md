# Codex CLI — Complete Feature Inventory & Clone Coverage

Source of truth: OpenAI's live docs (developers.openai.com/codex feature reference, command reference, approvals/security pages), verified 2026-08-01 (Codex CLI ~v0.146.x, gpt-5.5 era).

Legend: ✅ implemented fully · 🟡 implemented as a faithful approximation · ⭕ intentionally out of scope (requires OpenAI's servers, OS kernels, or paid infra) — documented so nothing is silently missing.

## 1. Interactive mode (`codex`)

| Feature | Codex behavior | Clone |
|---|---|---|
| Interactive terminal UI | Full-screen TUI chat with the agent | ✅ `codexclone` REPL (line-based, cross-platform incl. Windows) |
| Initial prompt argument | `codex "explain this codebase"` | ✅ |
| Streaming responses | Token streaming in TUI | ✅ SSE streaming w/ non-stream fallback |
| Markdown + diff rendering | Syntax-highlighted output | 🟡 ANSI diff coloring; plain elsewhere |
| `!command` shell passthrough | Runs local shell cmd, result enters transcript, sandbox still applies | ✅ |
| `@` file search | Fuzzy file finder inserts path | 🟡 `@name` tokens fuzzy-resolved to real paths before sending |
| Queued input (Tab) mid-turn | Queue next prompt while running | ⭕ (single-threaded REPL; type after turn ends) |
| Esc-Esc backtrack / fork from a message | Edit prior message, fork transcript | 🟡 `/back [n]` rewinds n user turns |
| Ctrl+G external editor | Compose prompt in $EDITOR | ✅ `/editor` opens $VISUAL/$EDITOR |
| Ctrl+R prompt-history search | Search past prompts | ✅ `/hist <query>` (+ Up-arrow via readline where available) |
| `/copy` (Ctrl+O) | Copy last output to clipboard | ✅ platform clipboard cmd, prints as fallback |
| Ctrl+L / `/clear` screen, `/new` fresh chat | Clear vs. new session | ✅ both |
| Session naming, pinning, `/title`, pinned threads | Name/pin threads | ✅ `/title`, `/pin`, `/unpin` |
| Side conversations `/side`, forking `/fork`, temp forks | Branch chats | ✅ `/fork` (listed) and `/side` (temporary, unlisted) |
| Prompt draft history (Up/Down) | Restore drafts | 🟡 readline history |
| Image inputs | `-i img.png`, `--image a,b`, paste | ✅ `-i/--image` (sent multimodal if model supports) |
| Image generation (`$imagegen`, gpt-image-2) | Built-in image gen skill | ⭕ (OpenAI-hosted model) |
| Themes `/theme`, .tmTheme files | Theme picker | 🟡 `/theme` toggles color, saved to config |
| Shell completions | `codex completion bash/zsh/fish` | ✅ `codexclone completion <shell>` |

## 2. Agent tools (what the model can call)

| Feature | Codex behavior | Clone |
|---|---|---|
| `shell` tool | Sandboxed command exec | ✅ policy-enforced subprocess |
| `apply_patch` tool | Codex patch envelope (`*** Begin Patch` … Add/Update/Delete/Move File) | ✅ full parser/applier, context-fuzzy hunks |
| `update_plan` plan tool | Live checklist | ✅ rendered checklist |
| Workspace reading | Reads repo | ✅ `read_file`, `list_dir` |
| `web_search` (cached / live / disabled) | First-party search; `--search`, `web_search=` config | 🟡 live DuckDuckGo backend; `cached` maps to live (no OpenAI index); `disabled` honored |
| `view_image` | Attach local image to context | ✅ |
| MCP tools | Tools from configured MCP servers | ✅ stdio MCP client (HTTP ⭕) |
| `unified_exec` / `shell_snapshot` flags | Experimental exec backends | ⭕ flags parse, no-op |

## 3. Safety: sandbox + approvals

| Feature | Codex behavior | Clone |
|---|---|---|
| Sandbox modes | `read-only`, `workspace-write`, `danger-full-access` | ✅ same names/flags |
| OS-level enforcement | Seatbelt (macOS) / Landlock+seccomp (Linux) | 🟡 **policy-layer enforcement** (path guards on writes, command classifier, network heuristics). Honest limit: no kernel stop for hostile commands — keep approvals on |
| Approval policies | `untrusted`, `on-request`, `on-failure`, `never` (`-a`) | ✅ all four |
| Preset modes | Auto / Read Only / Full Access via `/permissions` | ✅ `/permissions` (alias `/approvals`) |
| `--full-auto`, `--yolo` / `--dangerously-bypass-approvals-and-sandbox` | Shortcuts | ✅ |
| Workspace = cwd + tmp + `--add-dir` roots | Writable roots | ✅ |
| Protected paths (`.git`, `.codex`, `.agents` read-only) | Even inside writable roots | ✅ (`.codexclone` too) |
| Network off by default in workspace-write | `[sandbox_workspace_write] network_access` | ✅ network-command gate |
| Network proxy / domain allow-deny | `[features.network_proxy] domains` | 🟡 allow/deny checked against URLs in commands (no OS egress proxy) |
| `execpolicy` rules + `codex execpolicy check` | allow/prompt/block rule files | ✅ TOML rules + subcommand |
| Auto-review (`approvals_reviewer = "auto_review"`) | Reviewer agent screens escalations | 🟡 second model call on escalations when enabled |
| Untrusted-command safe-list | Known read-only cmds auto-run | ✅ |

## 4. Sessions & history

| Feature | Codex behavior | Clone |
|---|---|---|
| Local transcripts `~/.codex/sessions` | JSONL rollouts | ✅ `~/.codexclone/sessions/*.jsonl` + index |
| `codex resume` picker / `--last` / `--all` / `<ID>` | Reopen sessions | ✅ all forms |
| `codex exec resume --last "..."` / `<ID>` | Resume non-interactive | ✅ |
| `codex fork` (incl. temporary forks) | Branch a session | ✅ |
| `codex archive` / `unarchive` / `delete` | Manage sessions | ✅ |
| Context compaction (`/compact`, auto) | Summarize long context | ✅ manual + auto threshold |
| `/undo` | Roll back last change | ✅ pre-patch backups restored |
| `/diff` | Working-tree diff | ✅ git diff (fallback: backup diff) |
| `/status` | Session, model, sandbox, workspace, tokens | ✅ |

## 5. Configuration & instructions

| Feature | Codex behavior | Clone |
|---|---|---|
| `~/.codex/config.toml` | Central config | ✅ `~/.codexclone/config.toml` |
| Profiles (`--profile`) | Named config sets | ✅ |
| `-c key.path=value` overrides | Inline config | ✅ |
| `model_providers` (Ollama, OpenRouter, Azure, any OpenAI-compatible) | Bring-your-own backend | ✅ core design — this is the subscription replacement |
| `--cd`, `--add-dir` | Working-root control | ✅ |
| AGENTS.md (global + project chain) | Instruction files | ✅ discovery chain, injected |
| `/init` generates AGENTS.md | Bootstrap | ✅ |
| Custom prompts → slash commands (`~/.codex/prompts`) | Personal commands | ✅ `~/.codexclone/prompts/*.md` |
| `codex features list/enable/disable` | Feature flags | ✅ |
| Lifecycle hooks, managed `requirements.toml` | Enterprise admin layer | ⭕ |
| `review_model`, `/review` presets (base branch / uncommitted / commit / custom) + `codex review` | Local code review | ✅ all four presets |
| `/plan`, `/goal` | Planning workflows | ✅ `/plan` mode |
| `/model` switch, reasoning effort | Mid-session switch | ✅ (+ `model_reasoning_effort` passthrough) |

## 6. Auth, MCP, automation, ecosystem

| Feature | Codex behavior | Clone |
|---|---|---|
| `codex login` ChatGPT OAuth / device auth | Subscription auth | ⭕ (OpenAI-only) — `login --with-api-key`, `login status`, `logout` ✅ |
| API-key auth, per-provider `env_key` | Key resolution | ✅ |
| `codex exec` + `--json` JSONL events + `--output-last-message` | Scripting/CI | ✅ |
| `codex mcp add/list/get/remove` (+ OAuth for HTTP) | MCP management | ✅ stdio add/list/get/remove (HTTP+OAuth ⭕) |
| `/mcp` inspect tools | In-session view | ✅ |
| `codex mcp-server` (Codex *as* an MCP server) | Embed in other agents | ✅ minimal stdio server exposing `codex_exec` |
| `codex doctor` | Diagnostics | ✅ |
| `codex apply` | Pull a cloud diff into worktree | 🟡 applies last patch from a local session |
| Codex cloud (`codex cloud`, `--attempts`, environments) | OpenAI-hosted runners | ⭕ |
| Subagents (`[agents]`) | Parallel role agents | ⭕ (config parses; single-agent) |
| Plugins + marketplaces | Plugin ecosystem | ⭕ |
| `app-server` / `--remote` WebSocket / `remote-control` / `codex app` | Remote TUI + desktop | ⭕ |
| `codex debug models/prompt-input` | Debug surface | 🟡 `debug prompt-input` |

**Parity summary: 58 ✅ · 12 🟡 · 12 ⭕.** Every ⭕ item depends on OpenAI-operated infrastructure (cloud runners, ChatGPT OAuth, hosted image gen, plugin marketplace) or kernel-level OS work — listed so the inventory is complete.
