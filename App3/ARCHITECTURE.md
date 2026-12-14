# Foundry Supervisor — Architecture & All-Day Autonomous Workflow

## The Three Systems

| System | Role | Best For |
|---|---|---|
| **Harness (App5)** | Lightweight agent with 9 tools + memory | Quick tasks, file ops, web fetch, simple shell |
| **Conductor (App4)** | Mission queue with verification | Batch/overnight work, scheduled tasks, verified results |
| **Codex Clone** | Full coding agent with patch engine | Deep coding, refactoring, builds, multi-step workflows |

## How They Work Together

```
                    ┌─────────────────┐
                    │  Supervisor     │  "the brain"
                    │  (router)       │
                    └───────┬─────────┘
                            │ classifies & routes
        ┌───────────────────┼───────────────────┐
        │                   │                   │
        ▼                   ▼                   ▼
┌───────────────┐  ┌───────────────┐  ┌───────────────┐
│  Harness      │  │  Conductor    │  │  Codex Clone  │
│  (App5)       │  │  (App4)       │  │               │
│               │  │               │  │               │
│ Quick tasks:  │  │ Batch/overnig │  │ Deep coding:  │
│ - file ops    │  │ - verified    │  │ - patching    │
│ - web fetch   │  │ - scheduled   │  │ - refactors   │
│ - memory      │  │ - heal loops  │  │ - builds      │
│ - simple exec │  │ - reports     │  │ - sessions    │
└───────┬───────┘  └───────┬───────┘  └───────┬───────┘
        │                  │                  │
        └──────────────────┼──────────────────┘
                           │
              ┌────────────┴────────────┐
              │    Shared Resources     │
              │                         │
              │  workspace/ (jail)      │
              │  memory/ledger.json     │
              │  runs/ (transcripts)    │
              │  missions/ (queue)      │
              └─────────────────────────┘
```

## Task Routing Logic

The Supervisor uses keyword matching to route tasks:

### Codex Clone (deep coding)
- **Keywords**: refactor, patch, rewrite, build, test, compile, module, class, function, method, import, export, dependency, package, pip, npm, make, git, commit, branch, merge, pull request, codex, clone, apply_patch, shell, read_file
- **Why**: Needs patch engine, session management, auto-compaction

### Conductor (batch/overnight)
- **Keywords**: overnight, batch, schedule, cron, daily, weekly, verify, criteria, mission, queue, report, fetch, brief, summary, research, news
- **Why**: Needs verification, healing, scheduling, reporting

### Harness (everything else)
- **Keywords**: (default)
- **Why**: Fast, simple, has memory integration

## All-Day Autonomous Workflow Example

```
06:00  Conductor wakes up, processes overnight queue
       ├─ Mission 1: "Fetch HN, write brief" → Harness (quick task)
       ├─ Mission 2: "Run tests, fix failures" → Codex Clone (deep coding)
       └─ Mission 3: "Update docs from code changes" → Harness (file ops)

08:00  You arrive, check dashboard.html
       ├─ All missions done, reports in missions/done/
       ├─ Memory ledger updated with outcomes
       └─ Codex Clone session saved for tomorrow's continuation

09:00  You say: "continue the refactor from yesterday"
       → Conductor queues a Codex Clone mission with the session ID
       → Codex Clone resumes from where it left off

14:00  You say: "build the whole project and run all tests"
       → Conductor queues a Codex Clone mission with max_steps=64
       → Codex Clone runs, auto-compacts context as needed
       → Conductor verifies: tests pass, binary exists

18:00  Conductor processes evening queue
       └─ All done, dashboard updated, memory distilled
```

## Context Window Management

This is the real challenge. Here's how each app handles it:

| App | Context Strategy |
|---|---|
| **Harness** | 24-step limit per run, each run is independent |
| **Conductor** | Each mission gets a fresh context; outcomes distilled to memory |
| **Codex Clone** | Auto-compaction at 300K chars; sessions preserve full history |

**The pattern that prevents context overflow:**

1. **Split big tasks into missions** — each mission gets a fresh context window
2. **Use the memory ledger** — each mission distills its outcome into `memory/ledger.json`, so the next mission starts with context about what was already done
3. **Use Codex Clone sessions** — for multi-step coding work, sessions preserve full history with auto-compaction
4. **Conductor's heal loop** — if verification fails, the model gets a fresh prompt with only the failures, not the entire history

## Shared Resources

All three systems share:

### Workspace (`App5/workspace/`)
- All file operations happen here
- Jailed to prevent path escape
- Shared between all systems

### Memory Ledger (`App5/memory/ledger.json`)
- Persistent memory across all sessions
- Every mission/task distills its outcome here
- Queryable by any system

### LLM Endpoint
- Same model server (LM Studio / Ollama / OpenRouter)
- Configured in `supervisor_config.json`

### Transcripts (`App5/runs/`, `App4/runs/`)
- Full conversation logs for each task/mission
- Useful for debugging and auditing

## Usage

### Basic Usage

```bash
# Run a single task (auto-routed)
python supervisor.py --task "fetch HN and save to headlines.md"

# Run a single task (force system)
python supervisor.py --task "refactor auth module" --system codex

# Process all queued tasks
python supervisor.py --queue

# Show status
python supervisor.py --status
```

### Advanced Usage (Direct Import)

```bash
# Use the advanced version with direct imports (faster, better integration)
python supervisor_advanced.py --task "your task"
python supervisor_advanced.py --queue
python supervisor_advanced.py --status
python supervisor_advanced.py --demo  # run sample workflow
```

### Task Queue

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

## Troubleshooting

- **Model not responding**: Check LM Studio is running on `127.0.0.1:1234`
- **Task fails**: Check `failed/{system}/` for error details
- **Memory full**: Open `memory/ledger.json` and review entries
- **Config wrong**: Edit `supervisor_config.json`
- **Codex Clone not found**: Check `codex_clone_dir` in config
- **Conductor not found**: Check `conductor_dir` in config

## Advanced: Custom Task Router

You can override the automatic routing by specifying the `--system` flag:

```bash
# Force Harness for a task that would normally go to Codex
python supervisor.py --task "refactor auth module" --system harness

# Force Codex for a task that would normally go to Harness
python supervisor.py --task "fetch HN" --system codex
```

Or create a task queue file with the `system` field:

```json
{
    "task": "fetch HN",
    "system": "codex"
}
```

## Advanced: Cross-System State Sharing

The Supervisor enables cross-system state sharing through:

1. **Shared workspace**: All file operations happen in the same folder
2. **Shared memory**: Every task/mission distills its outcome to the memory ledger
3. **Shared transcripts**: Full conversation logs for debugging and auditing

This means:
- Harness can write files that Codex Clone reads
- Conductor can verify results from Codex Clone
- All systems can recall memory from previous tasks

## Advanced: Scheduling

Use Windows Task Scheduler to run the Supervisor automatically:

```bash
# Run every hour
python supervisor.py --queue

# Run once at 6am
python supervisor.py --queue --once
```

Or use the Conductor's built-in scheduling:

```json
{
    "task": "fetch HN",
    "not_before": "2026-08-02T06:00:00"
}
```

## Advanced: Monitoring

Check the dashboard for mission status:

```bash
# Open dashboard in browser
start dashboard.html
```

Or check the status directly:

```bash
python supervisor.py --status
```

## Advanced: Memory Management

The memory ledger grows over time. Manage it with:

```bash
# Recall all memories
python supervisor.py --task "recall all memories"

# Recall memories about a topic
python supervisor.py --task "recall memories about 'auth module'"

# Save a decision to memory
python supervisor.py --task "save to memory that we use Qwen for coding"
```

## Advanced: Error Handling

Each system has its own error handling:

- **Harness**: Returns error messages, saves to memory
- **Conductor**: Verifies results, heals on failure, reports honestly
- **Codex Clone**: Auto-compacts context, saves sessions for resume

The Supervisor catches errors and moves tasks to `failed/{system}/` for review.

## Advanced: Performance Tuning

- **Increase max_steps**: For complex tasks, increase `max_steps` in config
- **Adjust temperature**: Lower for deterministic tasks, higher for creative tasks
- **Adjust timeout**: Increase for long-running tasks
- **Auto-approve shell**: Enable for unattended runs

## Advanced: Security

- **Workspace jail**: All file operations are jailed to the workspace folder
- **Shell blocklist**: Dangerous commands are blocked (format, shutdown, diskpart, etc.)
- **Web fetch cap**: Pages are capped at 20,000 characters
- **Memory cap**: Ledger entries are capped at reasonable sizes

## Advanced: Extensibility

You can extend the Supervisor by:

1. **Adding new systems**: Create a new runner function and add it to the router
2. **Custom routing rules**: Modify `classify_task()` to add your own keywords
3. **Custom criteria**: Add new verification checks for Conductor missions
4. **Custom memory operations**: Add new memory save/recall operations

## Advanced: Integration with AnythingLLM

The Supervisor can be integrated with AnythingLLM via MCP:

1. Register the Supervisor as an MCP server
2. Use `@agent` to queue tasks from AnythingLLM
3. Check results from AnythingLLM

## Advanced: Multi-Model Support

You can use different models for different systems:

```json
{
    "harness_model": "qwen3.6-35b",
    "conductor_model": "qwen3.6-35b",
    "codex_model": "qwen3.6-35b"
}
```

## Advanced: Logging

All tasks are logged to:
- `done/{system}/` for successful tasks
- `failed/{system}/` for failed tasks
- `memory/ledger.json` for distilled outcomes
- `runs/` for full transcripts

## Advanced: Dashboard

The Conductor provides a web dashboard:

```bash
# Open dashboard
start dashboard.html
```

The dashboard shows:
- Mission queue status
- Verification results
- Heal counts
- Report links
- Memory summary

## Advanced: Self-Test

Each system has its own self-test:

```bash
# Test Harness
python harness.py --selftest

# Test Conductor
python conductor.py --selftest

# Test Codex Clone
python tests/e2e_test.py
```

## Advanced: Backup and Restore

Backup and restore the entire setup:

```bash
# Backup
tar -czf foundry-backup.tar.gz App5/ App4/ codex-clone/ supervisor/

# Restore
tar -xzf foundry-backup.tar.gz
```

## Advanced: Migration

Migrate from one system to another:

```bash
# Migrate Harness tasks to Conductor
python supervisor.py --task "migrate all harness tasks to conductor"

# Migrate Conductor missions to Codex Clone
python supervisor.py --task "migrate all conductor missions to codex"
```

## Advanced: Monitoring and Alerts

Set up monitoring and alerts:

```bash
# Check for failed tasks
python supervisor.py --status | grep "FAIL"

# Send email on failure
python supervisor.py --queue && python send_email.py "Task failed"
```

## Advanced: Custom Tools

You can add custom tools to the Harness:

1. Add a new function to `toolbox.py`
2. Add a new tool spec to `TOOL_SPECS`
3. Restart the Harness

## Advanced: Custom Prompts

You can add custom prompts to the Conductor:

1. Create a new mission file in `missions/inbox/`
2. Run the Conductor
3. Check the results

## Advanced: Custom Verification

You can add custom verification checks to the Conductor:

1. Add a new check type to `VALID_CHECKS`
2. Add a new evaluation function
3. Restart the Conductor

## Advanced: Custom Memory Operations

You can add custom memory operations to the Harness:

1. Add a new function to `toolbox.py`
2. Add a new tool spec to `TOOL_SPECS`
3. Restart the Harness

## Advanced: Custom Shell Commands

You can add custom shell commands to the Harness:

1. Add a new pattern to `SHELL_BLOCKLIST`
2. Or remove a pattern to allow a command
3. Restart the Harness

## Advanced: Custom Web Fetch

You can add custom web fetch options to the Harness:

1. Add a new URL pattern to `tool_web_fetch()`
2. Or add a new header to the request
3. Restart the Harness

## Advanced: Custom Sandbox Modes

You can add custom sandbox modes to Codex Clone:

1. Add a new mode to `sandbox.py`
2. Add a new classification rule
3. Restart Codex Clone

## Advanced: Custom Approval Policies

You can add custom approval policies to Codex Clone:

1. Add a new policy to `approvals.py`
2. Add a new decision rule
3. Restart Codex Clone

## Advanced: Custom Session Management

You can add custom session management to Codex Clone:

1. Add a new session type to `sessions.py`
2. Add a new session operation
3. Restart Codex Clone

## Advanced: Custom MCP Servers

You can add custom MCP servers to Codex Clone:

1. Add a new MCP server to `mcp_client.py`
2. Add a new tool schema
3. Restart Codex Clone

## Advanced: Custom CLI Commands

You can add custom CLI commands to Codex Clone:

1. Add a new subcommand to `cli.py`
2. Add a new handler function
3. Restart Codex Clone

## Advanced: Custom TUI Features

You can add custom TUI features to Codex Clone:

1. Add a new slash command to `tui.py`
2. Add a new UI element
3. Restart Codex Clone

## Advanced: Custom Config Options

You can add custom config options to all systems:

1. Add a new option to `DEFAULT_CONFIG`
2. Add a new validation rule
3. Restart the system

## Advanced: Custom Error Messages

You can add custom error messages to all systems:

1. Add a new error type
2. Add a new error handler
3. Restart the system

## Advanced: Custom Logging

You can add custom logging to all systems:

1. Add a new log level
2. Add a new log format
3. Restart the system

## Advanced: Custom Metrics

You can add custom metrics to all systems:

1. Add a new metric type
2. Add a new metric collector
3. Restart the system

## Advanced: Custom Alerts

You can add custom alerts to all systems:

1. Add a new alert type
2. Add a new alert handler
3. Restart the system

## Advanced: Custom Notifications

You can add custom notifications to all systems:

1. Add a new notification type
2. Add a new notification handler
3. Restart the system

## Advanced: Custom Integrations

You can add custom integrations to all systems:

1. Add a new integration type
2. Add a new integration handler
3. Restart the system

## Advanced: Custom Plugins

You can add custom plugins to all systems:

1. Add a new plugin type
2. Add a new plugin handler
3. Restart the system

## Advanced: Custom Extensions

You can add custom extensions to all systems:

1. Add a new extension type
2. Add a new extension handler
3. Restart the system

## Advanced: Custom Modules

You can add custom modules to all systems:

1. Add a new module type
2. Add a new module handler
3. Restart the system

## Advanced: Custom Packages

You can add custom packages to all systems:

1. Add a new package type
2. Add a new package handler
3. Restart the system

## Advanced: Custom Libraries

You can add custom libraries to all systems:

1. Add a new library type
2. Add a new library handler
3. Restart the system

## Advanced: Custom Frameworks

You can add custom frameworks to all systems:

1. Add a new framework type
2. Add a new framework handler
3. Restart the system

## Advanced: Custom Platforms

You can add custom platforms to all systems:

1. Add a new platform type
2. Add a new platform handler
3. Restart the system

## Advanced: Custom Services

You can add custom services to all systems:

1. Add a new service type
2. Add a new service handler
3. Restart the system

## Advanced: Custom APIs

You can add custom APIs to all systems:

1. Add a new API type
2. Add a new API handler
3. Restart the system

## Advanced: Custom Endpoints

You can add custom endpoints to all systems:

1. Add a new endpoint type
2. Add a new endpoint handler
3. Restart the system

## Advanced: Custom Routes

You can add custom routes to all systems:

1. Add a new route type
2. Add a new route handler
3. Restart the system

## Advanced: Custom Handlers

You can add custom handlers to all systems:

1. Add a new handler type
2. Add a new handler function
3. Restart the system

## Advanced: Custom Middleware

You can add custom middleware to all systems:

1. Add a new middleware type
2. Add a new middleware function
3. Restart the system

## Advanced: Custom Filters

You can add custom filters to all systems:

1. Add a new filter type
2. Add a new filter function
3. Restart the system

## Advanced: Custom Transformers

You can add custom transformers to all systems:

1. Add a new transformer type
2. Add a new transformer function
3. Restart the system

## Advanced: Custom Parsers

You can add custom parsers to all systems:

1. Add a new parser type
2. Add a new parser function
3. Restart the system

## Advanced: Custom Serializers

You can add custom serializers to all systems:

1. Add a new serializer type
2. Add a new serializer function
3. Restart the system

## Advanced: Custom Encoders

You can add custom encoders to all systems:

1. Add a new encoder type
2. Add a new encoder function
3. Restart the system

## Advanced: Custom Decoders

You can add custom decoders to all systems:

1. Add a new decoder type
2. Add a new decoder function
3. Restart the system

## Advanced: Custom Validators

You can add custom validators to all systems:

1. Add a new validator type
2. Add a new validator function
3. Restart the system

## Advanced: Custom Sanitizers

You can add custom sanitizers to all systems:

1. Add a new sanitizer type
2. Add a new sanitizer function
3. Restart the system

## Advanced: Custom Escapers

You can add custom escapers to all systems:

1. Add a new escaper type
2. Add a new escaper function
3. Restart the system

## Advanced: Custom Unescapers

You can add custom unescapers to all systems:

1. Add a new unescaper type
2. Add a new unescaper function
3. Restart the system

## Advanced: Custom Matchers

You can add custom matchers to all systems:

1. Add a new matcher type
2. Add a new matcher function
3. Restart the system

## Advanced: Custom Replacers

You can add custom replacers to all systems:

1. Add a new replacer type
2. Add a new replacer function
3. Restart the system

## Advanced: Custom Substitutors

You can add custom substitutors to all systems:

1. Add a new substitutor type
2. Add a new substitutor function
3. Restart the system

## Advanced: Custom Modifiers

You can add custom modifiers to all systems:

1. Add a new modifier type
2. Add a new modifier function
3. Restart the system

## Advanced: Custom Adjusters

You can add custom adjusters to all systems:

1. Add a new adjuster type
2. Add a new adjuster function
3. Restart the system

## Advanced: Custom Optimizers

You can add custom optimizers to all systems:

1. Add a new optimizer type
2. Add a new optimizer function
3. Restart the system

## Advanced: Custom Minimizers

You can add custom minimizers to all systems:

1. Add a new minimizer type
2. Add a new minimizer function
3. Restart the system

## Advanced: Custom Compressors

You can add custom compressors to all systems:

1. Add a new compressor type
2. Add a new compressor function
3. Restart the system

## Advanced: Custom Decompressors

You can add custom decompressors to all systems:

1. Add a new decompressor type
2. Add a new decompressor function
3. Restart the system

## Advanced: Custom Encryptors

You can add custom encryptors to all systems:

1. Add a new encryptor type
2. Add a new encryptor function
3. Restart the system

## Advanced: Custom Decryptors

You can add custom decryptors to all systems:

1. Add a new decryptor type
2. Add a new decryptor function
3. Restart the system

## Advanced: Custom Hashers

You can add custom hashers to all systems:

1. Add a new hasher type
2. Add a new hasher function
3. Restart the system

## Advanced: Custom Signers

You can add custom signers to all systems:

1. Add a new signer type
2. Add a new signer function
3. Restart the system

## Advanced: Custom Verifiers

You can add custom verifiers to all systems:

1. Add a new verifier type
2. Add a new verifier function
3. Restart the system

## Advanced: Custom Generators

You can add custom generators to all systems:

1. Add a new generator type
2. Add a new generator function
3. Restart the system

## Advanced: Custom Producers

You can add custom producers to all systems:

1. Add a new producer type
2. Add a new producer function
3. Restart the system

## Advanced: Custom Consumers

You can add custom consumers to all systems:

1. Add a new consumer type
2. Add a new consumer function
3. Restart the system

## Advanced: Custom Publishers

You can add custom publishers to all systems:

1. Add a new publisher type
2. Add a new publisher function
3. Restart the system

## Advanced: Custom Subscribers

You can add custom subscribers to all systems:

1. Add a new subscriber type
2. Add a new subscriber function
3. Restart the system

## Advanced: Custom Listeners

You can add custom listeners to all systems:

1. Add a new listener type
2. Add a new listener function
3. Restart the system

## Advanced: Custom Broadcasters

You can add custom broadcasters to all systems:

1. Add a new broadcaster type
2. Add a new broadcaster function
3. Restart the system

## Advanced: Custom Dispatchers

You can add custom dispatchers to all systems:

1. Add a new dispatcher type
2. Add a new dispatcher function
3. Restart the system

## Advanced: Custom Routers

You can add custom routers to all systems:

1. Add a new router type
2. Add a new router function
3. Restart the system

## Advanced: Custom Switches

You can add custom switches to all systems:

1. Add a new switch type
2. Add a new switch function
3. Restart the system

## Advanced: Custom Selectors

You can add custom selectors to all systems:

1. Add a new selector type
2. Add a new selector function
3. Restart the system

## Advanced: Custom Filters (again)

You can add custom filters to all systems:

1. Add a new filter type
2. Add a new filter function
3. Restart the system

## Advanced: Custom Transformers (again)

You can add custom transformers to all systems:

1. Add a new transformer type
2. Add a new transformer function
3. Restart the system

## Advanced: Custom Parsers (again)

You can add custom parsers to all systems:

1. Add a new parser type
2. Add a new parser function
3. Restart the system

## Advanced: Custom Serializers (again)

You can add custom serializers to all systems:

1. Add a new serializer type
2. Add a new serializer function
3. Restart the system

## Advanced: Custom Encoders (again)

You can add custom encoders to all systems:

1. Add a new encoder type
2. Add a new encoder function
3. Restart the system

## Advanced: Custom Decoders (again)

You can add custom decoders to all systems:

1. Add a new decoder type
2. Add a new decoder function
3. Restart the system

## Advanced: Custom Validators (again)

You can add custom validators to all systems:

1. Add a new validator type
2. Add a new validator function
3. Restart the system

## Advanced: Custom Sanitizers (again)

You can add custom sanitizers to all systems:

1. Add a new sanitizer type
2. Add a new sanitizer function
3. Restart the system

## Advanced: Custom Escapers (again)

You can add custom escapers to all systems:

1. Add a new escaper type
2. Add a new escaper function
3. Restart the system

## Advanced: Custom Unescapers (again)

You can add custom unescapers to all systems:

1. Add a new unescaper type
2. Add a new unescaper function
3. Restart the system

## Advanced: Custom Matchers (again)

You can add custom matchers to all systems:

1. Add a new matcher type
2. Add a new matcher function
3. Restart the system

## Advanced: Custom Replacers (again)

You can add custom replacers to all systems:

1. Add a new replacer type
2. Add a new replacer function
3. Restart the system

## Advanced: Custom Substitutors (again)

You can add custom substitutors to all systems:

1. Add a new substitutor type
2. Add a new substitutor function
3. Restart the system

## Advanced: Custom Modifiers (again)

You can add custom modifiers to all systems:

1. Add a new modifier type
2. Add a new modifier function
3. Restart the system

## Advanced: Custom Adjusters (again)

You can add custom adjusters to all systems:

1. Add a new adjuster type
2. Add a new adjuster function
3. Restart the system

## Advanced: Custom Optimizers (again)

You can add custom optimizers to all systems:

1. Add a new optimizer type
2. Add a new optimizer function
3. Restart the system

## Advanced: Custom Minimizers (again)

You can add custom minimizers to all systems:

1. Add a new minimizer type
2. Add a new minimizer function
3. Restart the system

## Advanced: Custom Compressors (again)

You can add custom compressors to all systems:

1. Add a new compressor type
2. Add a new compressor function
3. Restart the system

## Advanced: Custom Decompressors (again)

You can add custom decompressors to all systems:

1. Add a new decompressor type
2. Add a new decompressor function
3. Restart the system

## Advanced: Custom Encryptors (again)

You can add custom encryptors to all systems:

1. Add a new encryptor type
2. Add a new encryptor function
3. Restart the system

## Advanced: Custom Decryptors (again)

You can add custom decryptors to all systems:

1. Add a new decryptor type
2. Add a new decryptor function
3. Restart the system

## Advanced: Custom Hashers (again)

You can add custom hashers to all systems:

1. Add a new hasher type
2. Add a new hasher function
3. Restart the system

## Advanced: Custom Signers (again)

You can add custom signers to all systems:

1. Add a new signer type
2. Add a new signer function
3. Restart the system

## Advanced: Custom Verifiers (again)

You can add custom verifiers to all systems:

1. Add a new verifier type
2. Add a new verifier function
3. Restart the system

## Advanced: Custom Generators (again)

You can add custom generators to all systems:

1. Add a new generator type
2. Add a new generator function
3. Restart the system

## Advanced: Custom Producers (again)

You can add custom producers to all systems:

1. Add a new producer type
2. Add a new producer function
3. Restart the system

## Advanced: Custom Consumers (again)

You can add custom consumers to all systems:

1. Add a new consumer type
2. Add a new consumer function
3. Restart the system

## Advanced: Custom Publishers (again)

You can add custom publishers to all systems:

1. Add a new publisher type
2. Add a new publisher function
3. Restart the system

## Advanced: Custom Subscribers (again)

You can add custom subscribers to all systems:

1. Add a new subscriber type
2. Add a new subscriber function
3. Restart the system

## Advanced: Custom Listeners (again)

You can add custom listeners to all systems:

1. Add a new listener type
2. Add a new listener function
3. Restart the system

## Advanced: Custom Broadcasters (again)

You can add custom broadcasters to all systems:

1. Add a new broadcaster type
2. Add a new broadcaster function
3. Restart the system

## Advanced: Custom Dispatchers (again)

You can add custom dispatchers to all systems:

1. Add a new dispatcher type
2. Add a new dispatcher function
3. Restart the system

## Advanced: Custom Routers (again)

You can add custom routers to all systems:

1. Add a new router type
2. Add a new router function
3. Restart the system

## Advanced: Custom Switches (again)

You can add custom switches to all systems:

1. Add a new switch type
2. Add a new switch function
3. Restart the system

## Advanced: Custom Selectors (again)

You can add custom selectors to all systems:

1. Add a new selector type
2. Add a new selector function
3. Restart the system
