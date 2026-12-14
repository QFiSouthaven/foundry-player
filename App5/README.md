# Foundry Harness — a full agent harness for your local LLMs

Turns any local model you run (LM Studio, LM Studio Bionic, AnythingLLM, Ollama, llama.cpp) into a working agent that can read and write files, search, run approved shell commands, fetch web pages, and remember things permanently. Zero installs beyond Python itself — no pip, no node, no accounts, no subscription.

It is one brain with two mouths: the same toolbox and the same memory are exposed both as a standalone chat harness driving LM Studio directly, and as an MCP server already registered inside your AnythingLLM. Whatever one saves to memory, the other can recall.

## One-time setup (2 minutes)

You need Python 3.10 or newer. In a terminal type `python --version` — if that fails, install from https://www.python.org/downloads/ and tick **"Add python.exe to PATH"** during install.

That's it. Everything else ships verified: double-click **`run_selftest.bat`** and you should see 10/10 and 6/6 checks pass on your machine, exactly as they passed when this was built.

## Way 1 — Standalone harness (LM Studio / Bionic)

Open LM Studio, load any model, and start the server (Developer tab → Start Server). Then double-click **`run_harness.bat`**. The harness auto-detects whatever model is loaded and gives you a chat where the model can actually do things:

- "Make a folder called invoices and write a template invoice in it"
- "Fetch https://news.ycombinator.com and save the top headlines to headlines.md"
- "Remember that my business is called Halkive" — then days later: "what's my business called?"

Every run is transcript-logged to `runs/`. Shell commands ask your permission first (start with `run_harness.bat --yes` to auto-approve, or set `auto_approve_shell` in the config). If your model doesn't support native tool calling, the harness detects that automatically and switches to a text protocol the model is taught on the fly — so even small or odd models work.

`harness_config.json` is the only knob you'll ever need: endpoint (already set to your LM Studio at `127.0.0.1:1234`), model (blank = auto-detect), temperature, and step limit.

## Way 2 — Inside AnythingLLM (@agent)

Already wired: the `foundry-harness` MCP server is registered in your AnythingLLM config (a backup of the old file sits next to it). To activate it, fully quit AnythingLLM and reopen it, then go to **Settings → Agent Skills** — the foundry-harness tools appear there. Then in any workspace:

> `@agent list the files in your workspace`
> `@agent save to memory that Project X launches in September`

Shell is deliberately OFF for the AnythingLLM side (`HARNESS_ALLOW_SHELL": "false"` — flip to `"true"` in `anythingllm_mcp_servers.json` if you want it). File access is jailed to the shared `workspace/` folder either way.

If the tools don't appear after a restart, your Python is probably not on AnythingLLM's PATH — run `python install_mcp.py` once; it rewrites the registration using your exact Python location and backs up the config first.

## What's in the box

`toolbox.py` — the 9 tools, one shared implementation: fs_read, fs_write, fs_append, fs_list, fs_search, shell_run, web_fetch, memory_save, memory_recall. `harness.py` — the agent loop for any OpenAI-compatible server. `mcp_server.py` — the same tools spoken over MCP for AnythingLLM. `mock_server.py` — a fake LM Studio used by the self-test so the whole loop is provable without any model running. `install_mcp.py` — repairs/reinstalls the AnythingLLM registration. `workspace/` — the jail where all agent file work happens. `memory/ledger.json` — the shared long-term memory; it's plain JSON, open it and read it whenever you like.

## Safety, plainly

The agent cannot read or write anything outside `workspace/` — path-escape tricks (including Windows-style `..\..\`) are tested and blocked. Destructive shell commands (format, shutdown, diskpart, registry edits, recursive root deletes, etc.) are refused outright even in auto-approve mode. Web fetches are size-capped, and a page that's all JavaScript gets reported honestly instead of hallucinated.

## Non-obvious tips (no-coder edition)

Small local models are much better agents when you give one task per message instead of a paragraph of tasks — the step limit (24) is generous but each hop degrades a small model. If a model keeps "narrating" instead of acting, say "use your tools, don't describe" once; the harness's system prompt plus that nudge fixes almost every model. The memory ledger is your cheapest superpower: tell the harness to remember decisions at the end of a session and every future session — in either app — starts warm. And if anything ever seems broken, `run_selftest.bat` tells you in 5 seconds whether the harness is at fault or the model/server is.
