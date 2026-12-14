"""End-to-end tests for codexclone against the scripted mock model.

Run:  python3 tests/e2e_test.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import mock_server  # noqa: E402

PASS, FAIL = 0, 0


def check(name: str, cond: bool, detail: str = ""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✔ {name}")
    else:
        FAIL += 1
        print(f"  ✘ {name}  {detail}")


def run_cli(args, cwd, home, stdin_text=None, timeout=120, extra_env=None):
    env = dict(os.environ)
    env["CODEXCLONE_HOME"] = str(home)
    env["PYTHONPATH"] = str(ROOT)
    if extra_env:
        env.update(extra_env)
    return subprocess.run([sys.executable, "-m", "codexclone", *args],
                          cwd=cwd, env=env, capture_output=True, text=True,
                          input=stdin_text, timeout=timeout)


def main():
    server = mock_server.start(8377)
    tmp = Path(tempfile.mkdtemp(prefix="codexclone_e2e_"))
    home = tmp / "home"
    work = tmp / "work"
    work.mkdir(parents=True)
    home.mkdir(parents=True)
    (home / "config.toml").write_text(
        'model = "mock-model"\nmodel_provider = "mock"\n', encoding="utf-8")

    print("\n[1] exec: agent creates a file, runs it, finishes")
    r = run_cli(["exec", "--json", "--output-last-message", str(tmp / "last.txt"),
                 "create hello.py and run it"], work, home)
    events = [json.loads(l) for l in r.stdout.splitlines() if l.strip().startswith("{")]
    types = [e.get("type") for e in events]
    check("exit code 0", r.returncode == 0, r.stderr[:400])
    check("hello.py created", (work / "hello.py").exists())
    check("session.created event", "session.created" in types)
    check("tool.call events", types.count("tool.call") >= 3, str(types))
    shell_results = [e for e in events if e.get("type") == "tool.result"
                    and e.get("name") == "shell"]
    check("shell ran the file", any("hi from codexclone" in e.get("result", "")
                                    for e in shell_results),
          str(shell_results)[:300])
    check("turn.completed with final message", "turn.completed" in types)
    check("--output-last-message written",
          "Done" in (tmp / "last.txt").read_text(encoding="utf-8"))

    print("\n[2] session persisted + exec resume --last")
    sessions = list((home / "sessions").glob("*.jsonl"))
    check("session jsonl exists", len(sessions) == 1, str(sessions))
    r2 = run_cli(["exec", "resume", "--last", "make it say v2"], work, home)
    check("resume exit 0", r2.returncode == 0, r2.stderr[:400])
    content = (work / "hello.py").read_text(encoding="utf-8")
    check("update patch applied on resume", "v2" in content, content)
    check("no new session created (resumed)",
          len(list((home / "sessions").glob("*.jsonl"))) == 1)

    print("\n[3] sandbox + approvals")
    # In read-only, apply_patch must be denied non-interactively
    r3b = run_cli(["exec", "--json", "-s", "read-only",
                   "create hello.py and run it"], _fresh(tmp, "ro"), home)
    ev = [json.loads(l) for l in r3b.stdout.splitlines() if l.strip().startswith("{")]
    patch_results = [e for e in ev if e.get("type") == "tool.result"
                     and e.get("name") == "apply_patch"]
    check("read-only denies file edits",
          patch_results and all("denied" in e["result"] for e in patch_results),
          str(patch_results)[:300])
    check("read-only leaves no file",
          not (_fresh(tmp, "ro", mk=False) / "hello.py").exists())

    print("\n[4] execpolicy")
    (home / "execpolicy.toml").write_text(
        '[[rules]]\npattern = "^git push"\naction = "block"\n', encoding="utf-8")
    r4 = run_cli(["execpolicy", "check", "--", "git", "push", "origin", "main"],
                 work, home)
    check("execpolicy blocks git push", "block" in r4.stdout, r4.stdout)
    (home / "execpolicy.toml").unlink()

    print("\n[5] protected paths")
    gitdir = work / ".git"
    gitdir.mkdir(exist_ok=True)
    from codexclone.sandbox import Sandbox
    sb = Sandbox("workspace-write", [work], network_access=False)
    check(".git write refused", sb.check_write(gitdir / "config") is not None)
    check("normal write allowed", sb.check_write(work / "ok.txt") is None)
    check("outside workspace refused",
          sb.check_write(Path(tempfile.gettempdir()).parent / "x") is not None)

    print("\n[6] apply_patch unit: update with context + delete + move")
    from codexclone import apply_patch as ap
    f = work / "unit.txt"
    f.write_text("alpha\nbeta\ngamma\n", encoding="utf-8")
    ops = ap.parse("*** Begin Patch\n*** Update File: unit.txt\n@@\n alpha\n-beta\n+BETA\n gamma\n*** End Patch")
    ap.apply_op(ops[0], lambda rel: work / rel, lambda p: None)
    check("hunk applied", f.read_text() == "alpha\nBETA\ngamma\n", f.read_text())
    ops = ap.parse("*** Begin Patch\n*** Update File: unit.txt\n*** Move to: unit2.txt\n@@\n-alpha\n+ALPHA\n*** End Patch")
    ap.apply_op(ops[0], lambda rel: work / rel, lambda p: None)
    check("move+edit works", (work / "unit2.txt").exists() and not f.exists())
    ops = ap.parse("*** Begin Patch\n*** Delete File: unit2.txt\n*** End Patch")
    ap.apply_op(ops[0], lambda rel: work / rel, lambda p: None)
    check("delete works", not (work / "unit2.txt").exists())

    print("\n[7] sessions CLI: fork / archive / delete")
    sid = sessions[0].stem
    before = {s.stem for s in (home / "sessions").glob("*.jsonl")}
    r7 = run_cli(["fork", sid[:8]], work, home)
    check("fork creates session", "forked" in r7.stdout,
          r7.stdout + r7.stderr)
    after = {s.stem for s in (home / "sessions").glob("*.jsonl")}
    new_ids = after - before
    check("exactly one new session from fork", len(new_ids) == 1, str(new_ids))
    fork_id = next(iter(new_ids))
    run_cli(["archive", fork_id[:8]], work, home)
    from_index = json.loads((home / "sessions" / "index.json").read_text())
    check("archived flag set", from_index[fork_id]["archived"] is True)
    run_cli(["delete", fork_id[:8]], work, home)
    check("delete removes file",
          not (home / "sessions" / f"{fork_id}.jsonl").exists())

    print("\n[8] misc subcommands")
    r8 = run_cli(["doctor"], work, home)
    check("doctor runs", r8.returncode in (0, 1) and "codexclone doctor" in r8.stdout,
          r8.stdout[:200] + r8.stderr[:200])
    r9 = run_cli(["--version"], work, home)
    check("--version", "codexclone" in r9.stdout, r9.stdout)
    r10 = run_cli(["completion", "bash"], work, home)
    check("completion script", "complete" in r10.stdout)
    r11 = run_cli(["debug", "prompt-input", "hello"], work, home)
    check("debug prompt-input emits JSON", '"role": "system"' in r11.stdout,
          r11.stdout[:200] + r11.stderr[:300])
    r12 = run_cli(["login", "status"], work, home)
    check("login status (local provider, no key needed)",
          r12.returncode == 0, r12.stdout + r12.stderr)
    r13 = run_cli([], work, home, stdin_text="/status\n/quit\n")
    check("interactive REPL smoke (/status,/quit)",
          "session" in r13.stdout and r13.returncode == 0,
          (r13.stdout + r13.stderr)[:400])

    print("\n[9] mcp management + mcp-server mode")
    r14 = run_cli(["mcp", "add", "demo", "--", "python3", "-u", "server.py"], work, home)
    check("mcp add", "added MCP server" in r14.stdout, r14.stdout + r14.stderr)
    r15 = run_cli(["mcp", "list"], work, home)
    check("mcp list", "demo" in r15.stdout)
    r16 = run_cli(["mcp", "remove", "demo"], work, home)
    check("mcp remove", "removed" in r16.stdout)
    handshake = (
        '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}\n'
        '{"jsonrpc":"2.0","method":"notifications/initialized"}\n'
        '{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n')
    r17 = run_cli(["mcp-server"], work, home, stdin_text=handshake, timeout=30)
    check("mcp-server handshake + tools/list",
          "codex_exec" in r17.stdout, r17.stdout[:300])

    print("\n[10] TUI: /copy, @fuzzy, /undo")
    tui_dir = _fresh(tmp, "tui")
    (tui_dir / "interesting_notes.txt").write_text("remember the milk\n",
                                                   encoding="utf-8")
    ra = run_cli([], tui_dir, home, stdin_text=(
        "/copy\n"
        "create hello.py and run it\n"
        "/copy\n"
        "@intrsting_notes please\n"
        "/undo\n"
        "/quit\n"))
    out_a = ra.stdout + ra.stderr
    check("REPL A exit 0", ra.returncode == 0, out_a[:400])
    check("/copy with no output yet", "nothing to copy yet" in out_a, out_a[:400])
    check("agent applied patch inside REPL", "applied patch" in out_a, out_a[:600])
    check("/copy with output (clipboard or fallback)",
          "copied to clipboard" in out_a or "no clipboard tool found" in out_a,
          out_a[:600])
    check("@fuzzy resolves typo to real file",
          "@intrsting_notes → interesting_notes.txt" in out_a, out_a[:800])
    check("/undo restores from backup", "restored 1 file(s)" in out_a, out_a[:800])
    check("/undo reverted the file creation", not (tui_dir / "hello.py").exists())

    print("\n[11] TUI: /back, /compact, /theme")
    before_b = set((home / "sessions").glob("*.jsonl"))
    rb = run_cli([], tui_dir, home, stdin_text=(
        "create hello.py and run it\n"
        "/back 1\n"
        "/compact\n"
        "/theme\n"
        "/quit\n"))
    out_b = rb.stdout + rb.stderr
    check("REPL B exit 0", rb.returncode == 0, out_b[:400])
    check("/back rewinds a turn", "rewound 1 user turn(s)" in out_b, out_b[:600])
    new_b = set((home / "sessions").glob("*.jsonl")) - before_b
    check("REPL B made exactly one session", len(new_b) == 1, str(new_b))
    text_b = next(iter(new_b)).read_text(encoding="utf-8") if new_b else ""
    check("/back removed the turn from transcript",
          "create hello.py and run it" not in text_b, text_b[:300])
    check("/compact writes summary event",
          "context compacted" in out_b and '"compact"' in text_b, out_b[:600])
    cfg_text = (home / "config.toml").read_text(encoding="utf-8")
    check("/theme toggles color and persists",
          "color off (saved)" in out_b and "color = false" in cfg_text,
          out_b[:300] + " | " + cfg_text)

    print("\n[12] TUI: /review + /editor")
    fake_ed = tmp / "fake_editor.py"
    fake_ed.write_text(
        "import sys, pathlib\n"
        "pathlib.Path(sys.argv[1]).write_text("
        "'editor-injected-marker: proceed\\n', encoding='utf-8')\n",
        encoding="utf-8")
    before_c = set((home / "sessions").glob("*.jsonl"))
    have_git = shutil.which("git") is not None
    stdin_c = "/review\n"
    if have_git:
        stdin_c += "/review uncommitted\n"
    stdin_c += "/editor\n/quit\n"
    rc_ = run_cli([], tui_dir, home, stdin_text=stdin_c,
                  extra_env={"VISUAL": f'"{sys.executable}" "{fake_ed}"'})
    out_c = rc_.stdout + rc_.stderr
    check("REPL C exit 0", rc_.returncode == 0, out_c[:400])
    check("/review with no args prints usage", "usage: /review" in out_c,
          out_c[:600])
    if have_git:
        check("/review uncommitted streams mock review",
              "mock-review-finding" in out_c, out_c[:800])
    else:
        print("  - skipped /review uncommitted (git not installed)")
    new_c = set((home / "sessions").glob("*.jsonl")) - before_c
    text_c = next(iter(new_c)).read_text(encoding="utf-8") if new_c else ""
    check("/editor submits editor text as prompt",
          "editor-injected-marker" in text_c, text_c[:300])

    server.shutdown()
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{'=' * 40}\nRESULT: {PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


def _fresh(tmp: Path, name: str, mk: bool = True) -> Path:
    d = tmp / name
    if mk:
        d.mkdir(exist_ok=True)
    return d


if __name__ == "__main__":
    sys.exit(main())
