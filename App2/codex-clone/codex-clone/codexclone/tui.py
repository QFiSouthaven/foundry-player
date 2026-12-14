"""Interactive REPL: chat, slash commands, approvals, ! passthrough, @ files."""
from __future__ import annotations

import difflib
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from . import config as cfgmod, runtime, sessions as sess, review as review_mod
from .agents_md import INIT_PROMPT
from .approvals import PRESETS

try:
    import readline  # noqa: F401  (enables arrow-key history on POSIX)
    HAVE_READLINE = True
except ImportError:
    HAVE_READLINE = False


class Color:
    def __init__(self, enabled: bool):
        self.on = enabled and sys.stdout.isatty()

    def c(self, code: str, s: str) -> str:
        return f"\033[{code}m{s}\033[0m" if self.on else s

    def dim(self, s):  return self.c("2", s)
    def bold(self, s): return self.c("1", s)
    def cyan(self, s): return self.c("36", s)
    def green(self, s): return self.c("32", s)
    def red(self, s):  return self.c("31", s)
    def yellow(self, s): return self.c("33", s)


class TUI:
    def __init__(self, cfg, resume_session=None, initial_prompt: str = ""):
        self.cfg = cfg
        self.col = Color((cfg.get("tui") or {}).get("color", True))
        self.always_allow = False
        self.last_output = ""
        self.prompt_history: list[str] = []
        self.custom_prompts = self._load_custom_prompts()
        self.agent = runtime.build_agent(
            cfg, session=resume_session,
            ui_ask=self.ask_approval,
            ui_stream=self._stream,
            ui_notify=self._notify)
        self.initial_prompt = initial_prompt

    # ---- rendering -------------------------------------------------------
    def _stream(self, piece: str):
        sys.stdout.write(piece)
        sys.stdout.flush()
        self.last_output += piece

    def _notify(self, msg: str):
        print(self.col.dim(str(msg)))

    def ask_approval(self, action: str, reason: str, preview: str) -> bool:
        print()
        print(self.col.yellow(f"⚠ approval needed — {action}"))
        print(self.col.dim(f"  reason: {reason}"))
        if preview:
            for line in str(preview).splitlines()[:12]:
                print(self.col.dim(f"  {line}"))
        if self.always_allow:
            print(self.col.green("  auto-approved (always-allow for this session)"))
            return True
        try:
            ans = input(self.col.bold("  approve? [y]es / [n]o / [a]lways: ")).strip().lower()
        except EOFError:
            return False
        if ans in ("a", "always"):
            self.always_allow = True
            return True
        return ans in ("y", "yes")

    # ---- main loop -------------------------------------------------------
    def banner(self):
        idx = sess.load_index().get(self.agent.session.id, {})
        print(self.col.bold(">_ codexclone") + self.col.dim(
            f"  ·  model {self.cfg.model} ({self.cfg.get('model_provider')})"
            f"  ·  sandbox {self.agent.executor.sandbox.mode}"
            f"  ·  approvals {self.agent.executor.approvals.policy}"))
        print(self.col.dim(f"   session {self.agent.session.id[:8]}"
                           f"  ·  cwd {self.cfg.cwd}  ·  /help for commands"))

    def run(self):
        self.banner()
        if self.initial_prompt:
            self.submit(self.initial_prompt)
        while True:
            try:
                line = input(self.col.cyan("\n› "))
            except (EOFError, KeyboardInterrupt):
                print()
                break
            line = line.rstrip()
            if not line:
                continue
            self.prompt_history.append(line)
            if line.startswith("/"):
                if self.handle_slash(line) == "exit":
                    break
                continue
            if line.startswith("!"):
                self.shell_passthrough(line[1:].strip())
                continue
            self.submit(line)
        if self.agent.executor.mcp:
            self.agent.executor.mcp.close()

    def submit(self, text: str):
        text = self._expand_at_tokens(text)
        self.last_output = ""
        print()
        try:
            self.agent.run_turn(text)
        except KeyboardInterrupt:
            print(self.col.red("\n(turn interrupted)"))
        print()

    def shell_passthrough(self, cmd: str):
        if not cmd:
            return
        result = self.agent.executor.execute("shell", {"command": cmd})
        print(result)
        self.agent.session.append({
            "type": "user_message",
            "content": f"I ran `{cmd}` myself. Output:\n{result[:4000]}"})

    def _expand_at_tokens(self, text: str) -> str:
        tokens = re.findall(r"@([\w./\\-]+)", text)
        if not tokens:
            return text
        files = self._workspace_files()
        for tok in tokens:
            if (self.cfg.cwd / tok).exists():
                continue
            match = difflib.get_close_matches(
                tok, files, n=1, cutoff=0.3) or \
                [f for f in files if tok.lower() in f.lower()][:1]
            if match:
                text = text.replace("@" + tok, "@" + match[0])
                print(self.col.dim(f"  @{tok} → {match[0]}"))
        return text

    def _workspace_files(self) -> list[str]:
        out = []
        skip = {".git", "node_modules", "__pycache__", ".venv", "venv"}
        for root, dirs, files in os.walk(self.cfg.cwd):
            dirs[:] = [d for d in dirs if d not in skip]
            for f in files:
                out.append(os.path.relpath(os.path.join(root, f), self.cfg.cwd))
                if len(out) >= 5000:
                    return out
        return out

    def _load_custom_prompts(self) -> dict:
        d = cfgmod.home() / "prompts"
        prompts = {}
        if d.is_dir():
            for f in d.glob("*.md"):
                prompts[f.stem] = f.read_text(encoding="utf-8")
        return prompts

    # ---- slash commands --------------------------------------------------
    def handle_slash(self, line: str) -> str | None:
        parts = line[1:].split(None, 1)
        cmd = parts[0].lower() if parts else ""
        arg = parts[1].strip() if len(parts) > 1 else ""

        if cmd in ("exit", "quit", "q"):
            return "exit"
        if cmd == "help":
            return self.cmd_help()
        if cmd in ("new",):
            self.agent.session = sess.create(self.cfg.cwd, self.cfg.model)
            self.agent.executor.session = self.agent.session
            print(self.col.green(f"new session {self.agent.session.id[:8]}"))
            return None
        if cmd == "clear":
            os.system("cls" if os.name == "nt" else "clear")
            self.banner()
            return None
        if cmd == "model":
            if arg:
                self.cfg.data["model"] = arg
                print(self.col.green(f"model → {arg}"))
            else:
                print(f"current model: {self.cfg.model} "
                      f"(provider {self.cfg.get('model_provider')})\n"
                      f"usage: /model <name>   e.g. /model gpt-5.5")
            return None
        if cmd in ("permissions", "approvals"):
            return self.cmd_permissions(arg)
        if cmd == "status":
            return self.cmd_status()
        if cmd == "diff":
            return self.cmd_diff()
        if cmd == "undo":
            return self.cmd_undo()
        if cmd == "compact":
            print(self.col.dim("compacting…"))
            self.agent.compact()
            print(self.col.green("context compacted"))
            return None
        if cmd == "init":
            self.submit(INIT_PROMPT)
            return None
        if cmd == "review":
            return self.cmd_review(arg)
        if cmd == "plan":
            self.agent.plan_mode = not self.agent.plan_mode
            state = "ON — read-only planning" if self.agent.plan_mode else "off"
            print(self.col.green(f"plan mode {state}"))
            return None
        if cmd == "goal":
            if arg:
                self.submit(f"Our overarching goal for this session: {arg}. "
                            f"Acknowledge and keep it in mind.")
            return None
        if cmd == "mcp":
            return self.cmd_mcp()
        if cmd == "sessions":
            for r in sess.list_sessions(all_dirs=True)[:20]:
                pin = "📌 " if r.get("pinned") else ""
                print(f"  {r['id'][:8]}  {pin}{r.get('name', '')[:50]}")
            return None
        if cmd == "fork":
            ns = sess.fork(self.agent.session.id)
            self._switch_session(ns, "forked")
            return None
        if cmd == "side":
            ns = sess.fork(self.agent.session.id, temp=True)
            self._switch_session(ns, "side conversation (temporary)")
            return None
        if cmd == "back":
            return self.cmd_back(arg)
        if cmd == "title":
            sess.set_flag(self.agent.session.id, name=arg or "untitled")
            print(self.col.green(f"session titled: {arg}"))
            return None
        if cmd == "pin":
            sess.set_flag(self.agent.session.id, pinned=True)
            print(self.col.green("pinned"))
            return None
        if cmd == "unpin":
            sess.set_flag(self.agent.session.id, pinned=False)
            print(self.col.green("unpinned"))
            return None
        if cmd == "copy":
            return self.cmd_copy()
        if cmd == "editor":
            return self.cmd_editor()
        if cmd == "hist":
            for h in self.prompt_history:
                if not arg or arg.lower() in h.lower():
                    print("  " + h)
            return None
        if cmd == "theme":
            newval = not (self.cfg.get("tui") or {}).get("color", True)
            self.cfg.data.setdefault("tui", {})["color"] = newval
            self.col = Color(newval)
            cfgmod.save_config_patch({"tui": {"color": newval}})
            print(f"color {'on' if newval else 'off'} (saved)")
            return None
        if cmd == "feedback":
            print("This is a clone — feedback goes to your own repo :) "
                  "Session transcript lives at:\n  " + str(self.agent.session.path))
            return None
        if cmd in self.custom_prompts:
            body = self.custom_prompts[cmd]
            if arg:
                body = body.replace("$ARGUMENTS", arg)
            self.submit(body)
            return None
        print(self.col.red(f"unknown command /{cmd} — try /help"))
        return None

    # ---- individual commands --------------------------------------------
    def cmd_help(self):
        rows = [
            ("/new  /clear", "fresh session / clear screen"),
            ("/model <name>", "switch model mid-session"),
            ("/permissions [read-only|auto|full-access]", "approval preset (alias /approvals)"),
            ("/status", "session, model, sandbox, tokens"),
            ("/diff  /undo", "view working diff / roll back last patch"),
            ("/compact", "summarize + shrink context"),
            ("/init", "generate AGENTS.md for this repo"),
            ("/review [branch <b>|uncommitted|commit <sha>|<custom>]", "code review presets"),
            ("/plan", "toggle read-only plan mode"),
            ("/mcp", "list MCP servers & tools"),
            ("/sessions  /fork  /side  /back [n]", "history management"),
            ("/title <t>  /pin  /unpin", "name/pin this session"),
            ("/copy  /editor  /hist [q]  /theme", "utilities"),
            ("!<cmd>", "run a shell command yourself"),
            ("@file", "fuzzy-reference a workspace file"),
            ("/quit", "exit"),
        ]
        for k, v in rows:
            print(f"  {self.col.bold(k):<58} {self.col.dim(v)}")
        if self.custom_prompts:
            print("  custom prompts: " + ", ".join("/" + k for k in self.custom_prompts))
        return None

    def cmd_permissions(self, arg: str):
        if arg in PRESETS:
            for k, v in PRESETS[arg].items():
                self.cfg.data[k] = v
            # rebuild safety stack with new settings
            resumed = self.agent.session
            self.agent = runtime.build_agent(
                self.cfg, session=resumed, ui_ask=self.ask_approval,
                ui_stream=self._stream, ui_notify=self._notify, connect_mcp=False)
            print(self.col.green(f"permissions → {arg} "
                                 f"(sandbox {self.cfg.data['sandbox_mode']}, "
                                 f"approvals {self.cfg.data['approval_policy']})"))
        else:
            print(f"current: sandbox={self.agent.executor.sandbox.mode} "
                  f"approvals={self.agent.executor.approvals.policy}\n"
                  f"usage: /permissions read-only|auto|full-access")
        return None

    def cmd_status(self):
        idx = sess.load_index().get(self.agent.session.id, {})
        sb = self.agent.executor.sandbox
        print(f"  session   {self.agent.session.id}")
        print(f"  name      {idx.get('name', '')}")
        print(f"  model     {self.cfg.model} ({self.cfg.get('model_provider')} "
              f"@ {self.cfg.base_url()})")
        print(f"  sandbox   {sb.mode}  network={sb.network_access}")
        print(f"  approvals {self.agent.executor.approvals.policy} "
              f"(reviewer={self.cfg.get('approvals_reviewer')})")
        print(f"  workspace {', '.join(str(r) for r in sb.roots)}")
        print(f"  tokens    ~{self.agent.total_tokens} this session")
        print(f"  transcript {self.agent.session.path}")
        return None

    def cmd_diff(self):
        r = subprocess.run(["git", "diff"], cwd=self.cfg.cwd,
                           capture_output=True, text=True)
        if r.returncode == 0 and (r.stdout or r.stderr):
            for line in (r.stdout or "").splitlines():
                if line.startswith("+") and not line.startswith("+++"):
                    print(self.col.green(line))
                elif line.startswith("-") and not line.startswith("---"):
                    print(self.col.red(line))
                else:
                    print(self.col.dim(line))
        else:
            print(self.col.dim("(no git diff available)"))
        return None

    def cmd_undo(self):
        batch = self.agent.session.latest_backup_batch()
        if not batch:
            print(self.col.red("nothing to undo"))
            return None
        restored = 0
        for f in batch.rglob("*"):
            if f.is_dir():
                continue
            rel = f.relative_to(batch)
            if f.name.endswith(".ABSENT"):
                target = self.cfg.cwd / rel.parent / f.name[:-7]
                if target.exists():
                    target.unlink()
            else:
                target = self.cfg.cwd / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(f.read_bytes())
            restored += 1
        import shutil
        shutil.rmtree(batch, ignore_errors=True)
        print(self.col.green(f"restored {restored} file(s) from last patch backup"))
        self.agent.session.append({"type": "user_message",
                                   "content": "(I used /undo to revert your last patch.)"})
        return None

    def cmd_review(self, arg: str):
        words = arg.split()
        if not words:
            print("usage: /review branch <base> | uncommitted | commit <sha> | <custom instructions>")
            return None
        preset, ref, custom = "custom", "", ""
        if words[0] == "branch":
            preset, ref = "branch", (words[1] if len(words) > 1 else "main")
        elif words[0] == "uncommitted":
            preset = "uncommitted"
        elif words[0] == "commit":
            preset, ref = "commit", (words[1] if len(words) > 1 else "HEAD")
        else:
            preset, custom = "uncommitted", arg
        print(self.col.dim(f"reviewing ({preset} {ref})…\n"))
        try:
            review_mod.run_review(self.cfg, preset, ref, custom,
                                  stream_cb=self._stream)
        except Exception as e:
            print(self.col.red(f"review failed: {e}"))
        print()
        return None

    def cmd_mcp(self):
        mcp = self.agent.executor.mcp
        if not mcp or not mcp.cfg:
            print("no MCP servers configured. Add one:\n"
                  "  codexclone mcp add mytool -- npx some-mcp-server")
            return None
        for name in mcp.cfg:
            conn = mcp.conns.get(name)
            if conn:
                tools = ", ".join(t["name"] for t in conn.tools) or "(no tools)"
                print(f"  {self.col.green('●')} {name}: {tools}")
            else:
                print(f"  {self.col.red('●')} {name}: {mcp.errors.get(name, 'not connected')}")
        return None

    def cmd_back(self, arg: str):
        n = int(arg) if arg.isdigit() else 1
        events = self.agent.session.events()
        user_idxs = [i for i, e in enumerate(events) if e.get("type") == "user_message"]
        if len(user_idxs) < n:
            print(self.col.red("not enough turns to rewind"))
            return None
        cut = user_idxs[-n]
        kept = events[:cut]
        with self.agent.session.path.open("w", encoding="utf-8") as f:
            import json as _json
            for e in kept:
                f.write(_json.dumps(e, ensure_ascii=False) + "\n")
        print(self.col.green(f"rewound {n} user turn(s); continue from there"))
        return None

    def cmd_copy(self):
        text = self.last_output
        if not text:
            print(self.col.red("nothing to copy yet"))
            return None
        copied = False
        for cmd in (["pbcopy"], ["xclip", "-selection", "clipboard"], ["clip"]):
            try:
                p = subprocess.run(cmd, input=text, text=True, timeout=5)
                if p.returncode == 0:
                    copied = True
                    break
            except Exception:
                continue
        print(self.col.green("copied to clipboard") if copied
              else self.col.dim("no clipboard tool found — output was:\n") + text)
        return None

    def cmd_editor(self):
        editor = os.environ.get("VISUAL") or os.environ.get("EDITOR") or (
            "notepad" if os.name == "nt" else "nano")
        with tempfile.NamedTemporaryFile("w+", suffix=".md", delete=False) as f:
            path = f.name
        try:
            subprocess.run(f'{editor} "{path}"', shell=True)
            text = Path(path).read_text(encoding="utf-8").strip()
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass
        if text:
            self.submit(text)
        return None

    def _switch_session(self, new_session, label: str):
        self.agent.session = new_session
        self.agent.executor.session = new_session
        print(self.col.green(f"{label} → session {new_session.id[:8]}"))
