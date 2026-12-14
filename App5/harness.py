"""
Foundry Harness - Local LLM Agent Runtime
==========================================
Turns ANY OpenAI-compatible local server (LM Studio, LM Studio Bionic,
AnythingLLM, Ollama, llama.cpp, etc.) into a tool-using agent with:

  - file read/write/search (jailed to a workspace folder)
  - shell commands (with human approval + blocklist)
  - web fetch
  - persistent memory shared with the AnythingLLM MCP server

Works two ways:
  1. Models WITH native tool-calling (Qwen, Llama 3.x, Mistral...):
     uses the real OpenAI 'tools' API.
  2. Models WITHOUT tool-calling: falls back automatically to a text
     protocol the model is taught in its system prompt.

Usage:
  python harness.py                     -> interactive chat (REPL)
  python harness.py --task "..."        -> run one task and exit
  python harness.py --selftest          -> full end-to-end self test (no LLM needed)
  python harness.py --yes               -> auto-approve shell commands

Pure standard library. Python 3.10+.
"""

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from toolbox import Toolbox, openai_tools

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG = {
    "endpoint": "http://127.0.0.1:1234/v1",
    "api_key": "",
    "model": "",
    "temperature": 0.4,
    "max_steps": 24,
    "request_timeout_sec": 600,
    "auto_approve_shell": False,
    "workspace": "",
}

TOOL_BLOCK_RE = re.compile(r"```(?:tool|json)\s*\n(\{.*?\})\s*\n?```", re.DOTALL)


# ---------------------------------------------------------------------------
# Console helpers (Windows-safe printing)
# ---------------------------------------------------------------------------

def _configure_console():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def say(text=""):
    print(text, flush=True)


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

def load_config(path=None):
    cfg = dict(DEFAULT_CONFIG)
    cfg_path = Path(path) if path else SCRIPT_DIR / "harness_config.json"
    if cfg_path.exists():
        try:
            user_cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            cfg.update({k: v for k, v in user_cfg.items() if k in DEFAULT_CONFIG})
        except json.JSONDecodeError as e:
            say(f"WARNING: {cfg_path.name} is not valid JSON ({e}). Using defaults.")
    return cfg


# ---------------------------------------------------------------------------
# OpenAI-compatible client (urllib only)
# ---------------------------------------------------------------------------

class ToolsUnsupported(Exception):
    pass


class ServerDown(Exception):
    pass


def _request(url, payload=None, api_key="", timeout=600):
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")[:2000]
        if payload is not None and "tools" in payload and (e.code in (400, 404, 422) and "tool" in body.lower()):
            raise ToolsUnsupported(body)
        raise RuntimeError(f"HTTP {e.code} from {url}: {body}")
    except urllib.error.URLError as e:
        raise ServerDown(
            f"Could not reach {url} ({e.reason}). Is your local server running?\n"
            "  - LM Studio: open it, go to the Developer tab, click 'Start Server'.\n"
            "  - Make sure a model is loaded."
        )


def detect_model(cfg):
    if cfg["model"]:
        return cfg["model"]
    info = _request(cfg["endpoint"].rstrip("/") + "/models",
                    api_key=cfg["api_key"], timeout=30)
    models = info.get("data", [])
    if not models:
        raise RuntimeError("The server has no models loaded. Load one in LM Studio first.")
    return models[0]["id"]


def chat_completion(cfg, messages, tools=None):
    payload = {
        "model": cfg["model"],
        "messages": messages,
        "temperature": cfg["temperature"],
        "stream": False,
    }
    if tools:
        payload["tools"] = tools
    resp = _request(cfg["endpoint"].rstrip("/") + "/chat/completions",
                    payload, cfg["api_key"], cfg["request_timeout_sec"])
    try:
        return resp["choices"][0]["message"]
    except (KeyError, IndexError):
        raise RuntimeError(f"Unexpected server response: {json.dumps(resp)[:800]}")


# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------

def build_system_prompt(workspace, native_tools):
    base = f"""You are Foundry, a capable local agent. You get real work done using tools.

Your workspace folder (all file paths are relative to it): {workspace}

RULES:
- Work step by step. Use tools to act; never pretend you did something.
- After using tools, give the human a short honest summary of what you actually did.
- If a tool returns ERROR, read the error and try a different approach (max 3 attempts).
- Never invent file contents or web results. If you don't know, say so.
- Keep final answers concise.

ECOSYSTEM PRIMER — You are part of Foundry, one brain with three mouths that share this workspace and memory:
- **Harness** (this app): quick tasks — file ops, web fetch, memory, simple shell. Use your tools directly for anything small.
- **Conductor**: batch/overnight missions with machine verification. For multi-step work where you want acceptance criteria checked automatically (e.g., "fetch news and write a brief that must be >400 bytes"), the Conductor is better — it runs you, then verifies your output against file_exists/file_contains/file_min_bytes checks, and heals on failure.
- **Codex Clone**: deep coding work — refactoring, patching, builds, tests. For code-heavy tasks across a repo.

You don't need to route manually; the Supervisor (run_supervisor.bat) does that by keyword. But if you're asked about batch/verified or deep-coding work, mention it."""
    if native_tools:
        return base
    return base + """

TOOL PROTOCOL (this server has no native tool API, so use this exact format):
To use a tool, reply with ONLY a fenced block like this and nothing else:

```tool
{"tool": "fs_write", "args": {"path": "example.txt", "content": "hello"}}
```

Available tools and their args:
- fs_read {path} | fs_write {path, content} | fs_append {path, content}
- fs_list {path} | fs_search {query, name_contains}
- shell_run {command} | web_fetch {url}
- memory_save {key, content, tags} | memory_recall {query}

After each tool block you will receive a TOOL RESULT message. Continue until done,
then reply with your final answer as plain text (no tool block)."""


# ---------------------------------------------------------------------------
# Agent loop
# ---------------------------------------------------------------------------

class Agent:
    def __init__(self, cfg, auto_yes=False, quiet=False):
        self.cfg = cfg
        self.quiet = quiet
        workspace = Path(cfg["workspace"]) if cfg["workspace"] else SCRIPT_DIR / "workspace"
        approver = None if (auto_yes or cfg["auto_approve_shell"]) else self._ask_shell_approval
        self.box = Toolbox(workspace, memory_dir=SCRIPT_DIR / "memory",
                           allow_shell=True, shell_approver=approver)
        self.native_tools = True   # optimistic; downgraded on first ToolsUnsupported
        self.messages = []
        self.runs_dir = SCRIPT_DIR / "runs"
        self.runs_dir.mkdir(exist_ok=True)
        self._recent_calls = []

    # -- human interaction --------------------------------------------------

    def _ask_shell_approval(self, command):
        say(f"\n  [approval needed] The model wants to run:\n      {command}")
        try:
            answer = input("  Allow? [y/N] ").strip().lower()
        except EOFError:
            return False
        return answer in ("y", "yes")

    def _log(self, text):
        if not self.quiet:
            say(text)

    # -- core loop ----------------------------------------------------------

    def reset(self):
        self.messages = [{"role": "system",
                          "content": build_system_prompt(self.box.workspace, self.native_tools)}]

    def run(self, user_input):
        if not self.messages:
            self.reset()
        self.messages.append({"role": "user", "content": user_input})
        final = None
        for step in range(1, self.cfg["max_steps"] + 1):
            msg = self._call_model()
            tool_calls = msg.get("tool_calls") or []
            content = msg.get("content") or ""

            if tool_calls:
                self.messages.append({"role": "assistant",
                                      "content": content,
                                      "tool_calls": tool_calls})
                for tc in tool_calls:
                    name = tc.get("function", {}).get("name", "?")
                    raw_args = tc.get("function", {}).get("arguments", "{}")
                    try:
                        args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
                    except json.JSONDecodeError:
                        args = None
                    self._log(f"  [step {step}] tool: {name} {self._brief(args)}")
                    result = (self.box.call(name, args) if args is not None
                              else "ERROR: tool arguments were not valid JSON.")
                    self._note_repeat(name, args)
                    self.messages.append({"role": "tool",
                                          "tool_call_id": tc.get("id", f"call_{step}"),
                                          "content": result})
                continue

            block = TOOL_BLOCK_RE.search(content)
            parsed = self._parse_text_tool(block.group(1)) if block else None
            if parsed:
                name, args = parsed
                self._log(f"  [step {step}] tool: {name} {self._brief(args)}")
                result = self.box.call(name, args)
                self._note_repeat(name, args)
                self.messages.append({"role": "assistant", "content": content})
                self.messages.append({"role": "user",
                                      "content": f"TOOL RESULT ({name}):\n{result}"})
                continue

            # No tool use -> final answer
            self.messages.append({"role": "assistant", "content": content})
            final = content
            break

        if final is None:
            final = ("[Reached the step limit before finishing. Partial work is saved in the "
                     "workspace; ask me to continue.]")
            self.messages.append({"role": "assistant", "content": final})
        self._save_transcript()
        return final

    def _call_model(self):
        while True:
            try:
                tools = openai_tools() if self.native_tools else None
                return chat_completion(self.cfg, self.messages, tools)
            except ToolsUnsupported:
                self._log("  [info] Server rejected native tools - switching to text tool protocol.")
                self.native_tools = False
                if self.messages and self.messages[0]["role"] == "system":
                    self.messages[0]["content"] = build_system_prompt(self.box.workspace, False)
                continue

    def _parse_text_tool(self, raw):
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            return None
        if isinstance(obj, dict) and "tool" in obj:
            return obj["tool"], obj.get("args", {}) or {}
        return None

    def _note_repeat(self, name, args):
        sig = f"{name}:{json.dumps(args, sort_keys=True, default=str)}"
        self._recent_calls.append(sig)
        self._recent_calls = self._recent_calls[-4:]
        if len(self._recent_calls) == 4 and len(set(self._recent_calls)) == 1:
            self.messages.append({"role": "user", "content":
                "SYSTEM NOTE: you have repeated the exact same tool call 4 times. "
                "Stop, change approach, or explain what is blocking you."})

    @staticmethod
    def _brief(args):
        if not isinstance(args, dict):
            return ""
        s = json.dumps({k: (v[:60] + "..." if isinstance(v, str) and len(v) > 60 else v)
                        for k, v in args.items()}, ensure_ascii=False)
        return s[:200]

    def _save_transcript(self):
        stamp = time.strftime("%Y%m%d-%H%M%S")
        path = self.runs_dir / f"run-{stamp}.json"
        try:
            path.write_text(json.dumps(self.messages, indent=2, ensure_ascii=False),
                            encoding="utf-8")
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Self test (spins up the mock server; proves the whole loop works, no LLM needed)
# ---------------------------------------------------------------------------

def selftest():
    import shutil
    import threading
    from mock_server import make_mock_server

    say("Foundry Harness self-test")
    say("=" * 40)
    results = []

    def check(label, ok, detail=""):
        results.append(ok)
        say(f"  [{'PASS' if ok else 'FAIL'}] {label}" + (f" - {detail}" if detail and not ok else ""))

    # Unique per-run temp dir; stale ones from crashed runs are swept best-effort.
    for stale in SCRIPT_DIR.glob("selftest_tmp*"):
        shutil.rmtree(stale, ignore_errors=True)
    tmp = SCRIPT_DIR / f"selftest_tmp_{int(time.time())}"
    tmp.mkdir(exist_ok=True)

    server, port = make_mock_server()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        # --- Scenario A: native tool-calling round trip -------------------
        cfg = dict(DEFAULT_CONFIG)
        cfg.update({"endpoint": f"http://127.0.0.1:{port}/v1", "model": "mock-native",
                    "workspace": str(tmp / "ws_native")})
        agent = Agent(cfg, auto_yes=True, quiet=True)
        agent.box.memory_dir = tmp / "memory"
        agent.box.memory_dir.mkdir(parents=True, exist_ok=True)
        agent.box.ledger_path = agent.box.memory_dir / "ledger.json"
        final = agent.run("Create hello.txt for the self test.")
        hello = tmp / "ws_native" / "hello.txt"
        check("native tool-calling: model wrote a file via fs_write",
              hello.exists() and hello.read_text(encoding="utf-8") == "hello from selftest",
              f"file exists={hello.exists()}")
        check("native tool-calling: model read the file back and finished",
              "SELFTEST-OK" in final, final[:120])

        # --- Scenario B: text-protocol fallback ---------------------------
        cfg2 = dict(cfg)
        cfg2.update({"model": "mock-text", "workspace": str(tmp / "ws_text")})
        agent2 = Agent(cfg2, auto_yes=True, quiet=True)
        agent2.native_tools = False
        final2 = agent2.run("Create fallback.txt for the self test.")
        fb = tmp / "ws_text" / "fallback.txt"
        check("text protocol fallback: file written by fenced tool block",
              fb.exists() and fb.read_text(encoding="utf-8") == "fallback works",
              f"file exists={fb.exists()}")
        check("text protocol fallback: final answer delivered",
              "SELFTEST-OK" in final2, final2[:120])

        # --- Scenario C: workspace jail -----------------------------------
        box = Toolbox(tmp / "ws_jail", memory_dir=tmp / "memory")
        r = box.call("fs_read", {"path": "../../outside.txt"})
        check("workspace jail blocks path escape", r.startswith("ERROR:"), r[:120])
        r = box.call("fs_write", {"path": "..\\..\\outside.txt", "content": "x"})
        check("workspace jail blocks windows-style escape", r.startswith("ERROR:"), r[:120])

        # --- Scenario D: shell blocklist ----------------------------------
        r = box.call("shell_run", {"command": "format c:"})
        check("shell blocklist stops 'format c:'", r.startswith("ERROR:"), r[:120])
        r = box.call("shell_run", {"command": "echo harness-shell-ok"})
        check("shell allows safe commands", "harness-shell-ok" in r, r[:120])

        # --- Scenario E: memory round trip --------------------------------
        r = box.call("memory_save", {"key": "favorite color", "content": "the user likes teal",
                                     "tags": "preferences"})
        ok_save = r.startswith("OK:")
        r2 = box.call("memory_recall", {"query": "what color does the user like"})
        check("memory save + recall round trip", ok_save and "teal" in r2, r2[:120])

        # --- Scenario F: web fetch (against mock) --------------------------
        r = box.call("web_fetch", {"url": f"http://127.0.0.1:{port}/page"})
        check("web_fetch strips HTML to readable text",
              "Local page for harness test" in r and "<html" not in r, r[:120])

    finally:
        server.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)

    say("=" * 40)
    passed, total = sum(results), len(results)
    say(f"Result: {passed}/{total} checks passed.")
    if passed == total:
        say("ALL SYSTEMS GO. The harness is fully operational.")
        return 0
    say("Some checks failed - see above.")
    return 1


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    _configure_console()
    ap = argparse.ArgumentParser(description="Foundry Harness - local LLM agent runtime")
    ap.add_argument("--task", help="run a single task and exit")
    ap.add_argument("--config", help="path to a config json")
    ap.add_argument("--yes", action="store_true", help="auto-approve shell commands")
    ap.add_argument("--selftest", action="store_true", help="run the end-to-end self test")
    ap.add_argument("--max-steps", type=int, help="override max agent steps")
    args = ap.parse_args()

    if args.selftest:
        sys.exit(selftest())

    cfg = load_config(args.config)
    if args.max_steps:
        cfg["max_steps"] = args.max_steps

    say("Foundry Harness")
    say("-" * 40)
    try:
        cfg["model"] = detect_model(cfg)
    except (ServerDown, RuntimeError) as e:
        say(f"STARTUP PROBLEM:\n{e}")
        sys.exit(1)
    say(f"  endpoint : {cfg['endpoint']}")
    say(f"  model    : {cfg['model']}")
    agent = Agent(cfg, auto_yes=args.yes)
    say(f"  workspace: {agent.box.workspace}")
    say(f"  memory   : {agent.box.ledger_path}")
    say("-" * 40)

    if args.task:
        say(f"\nTask: {args.task}\n")
        try:
            final = agent.run(args.task)
        except (ServerDown, RuntimeError) as e:
            say(f"ERROR: {e}")
            sys.exit(1)
        say("\n" + "=" * 40 + "\nFINAL ANSWER\n" + "=" * 40)
        say(final)
        return

    say("Interactive mode. Type your request, or /quit to exit, /reset to clear the chat.\n")
    while True:
        try:
            user = input("you > ").strip()
        except (EOFError, KeyboardInterrupt):
            say("\nbye.")
            break
        if not user:
            continue
        if user.lower() in ("/quit", "/exit", "quit", "exit"):
            say("bye.")
            break
        if user.lower() == "/reset":
            agent.reset()
            say("(conversation cleared)")
            continue
        try:
            final = agent.run(user)
        except (ServerDown, RuntimeError) as e:
            say(f"ERROR: {e}")
            continue
        say(f"\nfoundry > {final}\n")


if __name__ == "__main__":
    main()
