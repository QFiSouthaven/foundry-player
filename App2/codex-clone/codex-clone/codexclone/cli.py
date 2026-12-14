"""codexclone command-line interface — mirrors the `codex` CLI surface."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from . import config as cfgmod, sessions as sess

VERSION = "0.1.0"


def _add_common(p: argparse.ArgumentParser):
    p.add_argument("-m", "--model", help="model name")
    p.add_argument("-p", "--profile", default="", help="config profile")
    p.add_argument("-c", "--config", action="append", default=[],
                   metavar="key=value", help="config override (dot paths)")
    p.add_argument("-C", "--cd", help="working directory")
    p.add_argument("--add-dir", action="append", default=[],
                   help="extra writable workspace root (repeatable)")
    p.add_argument("-s", "--sandbox",
                   choices=["read-only", "workspace-write", "danger-full-access"])
    p.add_argument("-a", "--ask-for-approval",
                   choices=["untrusted", "on-request", "on-failure", "never"])
    p.add_argument("--full-auto", action="store_true",
                   help="workspace-write + on-failure approvals")
    p.add_argument("--yolo", "--dangerously-bypass-approvals-and-sandbox",
                   dest="yolo", action="store_true",
                   help="bypass all approvals and sandboxing (dangerous)")
    p.add_argument("--search", action="store_true", help="enable live web search")
    p.add_argument("-i", "--image", action="append", default=[],
                   help="attach image file(s); comma-separated allowed")


def _build_cfg(args) -> cfgmod.Config:
    cfg = cfgmod.load(profile=getattr(args, "profile", ""),
                      overrides=getattr(args, "config", []))
    if getattr(args, "model", None):
        cfg.data["model"] = args.model
    if getattr(args, "sandbox", None):
        cfg.data["sandbox_mode"] = args.sandbox
    if getattr(args, "ask_for_approval", None):
        cfg.data["approval_policy"] = args.ask_for_approval
    if getattr(args, "full_auto", False):
        cfg.data["sandbox_mode"] = "workspace-write"
        cfg.data["approval_policy"] = "on-failure"
    if getattr(args, "yolo", False):
        cfg.bypass_all = True
        cfg.data["sandbox_mode"] = "danger-full-access"
        cfg.data["approval_policy"] = "never"
    if getattr(args, "search", False):
        cfg.data["web_search"] = "live"
    if getattr(args, "cd", None):
        cfg.cwd = Path(args.cd).resolve()
        if not cfg.cwd.is_dir():
            raise SystemExit(f"error: --cd path not found: {args.cd}")
    for d in getattr(args, "add_dir", []):
        cfg.add_dirs.append(Path(d))
    for spec in getattr(args, "image", []):
        cfg.images.extend(s.strip() for s in spec.split(",") if s.strip())
    return cfg


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(
        prog="codexclone",
        description="Codex CLI clone — an open, provider-agnostic terminal coding agent.")
    parser.add_argument("--version", action="version", version=f"codexclone {VERSION}")
    sub = parser.add_subparsers(dest="cmd")

    # interactive (default)
    p_int = sub.add_parser("chat", help="interactive session (default)")
    _add_common(p_int)
    p_int.add_argument("prompt", nargs="*", help="optional initial prompt")

    # exec
    p_exec = sub.add_parser("exec", aliases=["e"], help="run non-interactively")
    _add_common(p_exec)
    p_exec.add_argument("--json", action="store_true", help="emit JSONL events")
    p_exec.add_argument("--output-last-message", default="",
                        help="write final message to this file")
    p_exec.add_argument("--skip-git-repo-check", action="store_true")
    p_exec.add_argument("args", nargs=argparse.REMAINDER,
                        help='prompt, or: resume [--last|SESSION_ID] "prompt"')

    # resume / fork / archive / delete
    p_res = sub.add_parser("resume", help="resume a saved session")
    _add_common(p_res)
    p_res.add_argument("session_id", nargs="?", default="")
    p_res.add_argument("--last", action="store_true")
    p_res.add_argument("--all", action="store_true", dest="all_dirs")

    p_fork = sub.add_parser("fork", help="fork a session")
    p_fork.add_argument("session_id", nargs="?", default="")
    p_fork.add_argument("--temp", action="store_true", help="temporary (unlisted) fork")

    for name in ("archive", "unarchive"):
        pp = sub.add_parser(name, help=f"{name} a session")
        pp.add_argument("session_id")
    p_del = sub.add_parser("delete", help="permanently delete a session")
    p_del.add_argument("session_id")

    p_apply = sub.add_parser("apply", aliases=["a"],
                             help="re-apply the last patch from a session to this worktree")
    p_apply.add_argument("session_id", nargs="?", default="")

    # login / logout
    p_login = sub.add_parser("login", help="store an API key (or check status)")
    p_login.add_argument("action", nargs="?", choices=["status"], default=None)
    p_login.add_argument("--with-api-key", action="store_true",
                         help="read API key from stdin")
    p_login.add_argument("--env-key", default="",
                         help="which env key to store it under (default: provider's)")
    sub.add_parser("logout", help="remove stored credentials")

    # mcp management
    p_mcp = sub.add_parser("mcp", help="manage MCP servers")
    mcp_sub = p_mcp.add_subparsers(dest="mcp_cmd")
    pm_add = mcp_sub.add_parser("add")
    pm_add.add_argument("name")
    pm_add.add_argument("--env", action="append", default=[], metavar="KEY=VALUE")
    pm_add.add_argument("command_line", nargs=argparse.REMAINDER,
                        help="-- command args…")
    pm_get = mcp_sub.add_parser("get")
    pm_get.add_argument("name")
    pm_get.add_argument("--json", action="store_true")
    pm_list = mcp_sub.add_parser("list")
    pm_list.add_argument("--json", action="store_true")
    pm_rm = mcp_sub.add_parser("remove")
    pm_rm.add_argument("name")

    sub.add_parser("mcp-server", help="run codexclone as an MCP server (stdio)")

    # features
    p_feat = sub.add_parser("features", help="list/enable/disable feature flags")
    p_feat.add_argument("action", nargs="?", choices=["list", "enable", "disable"],
                        default="list")
    p_feat.add_argument("flag", nargs="?", default="")

    # execpolicy
    p_ep = sub.add_parser("execpolicy", help="check a command against execpolicy rules")
    p_ep.add_argument("action", choices=["check"])
    p_ep.add_argument("-r", "--rules", action="append", default=[])
    p_ep.add_argument("--pretty", action="store_true")
    p_ep.add_argument("command_words", nargs=argparse.REMAINDER)

    # review
    p_rev = sub.add_parser("review", help="run a code review")
    _add_common(p_rev)
    p_rev.add_argument("preset", nargs="?", default="uncommitted",
                       choices=["branch", "uncommitted", "commit"])
    p_rev.add_argument("ref", nargs="?", default="")

    # misc
    p_doc = sub.add_parser("doctor", help="diagnose your setup")
    _add_common(p_doc)
    p_comp = sub.add_parser("completion", help="print shell completion script")
    p_comp.add_argument("shell", choices=["bash", "zsh", "fish"])
    p_dbg = sub.add_parser("debug", help="debug helpers")
    dbg_sub = p_dbg.add_subparsers(dest="dbg_cmd")
    pd_pi = dbg_sub.add_parser("prompt-input")
    _add_common(pd_pi)
    pd_pi.add_argument("prompt", nargs="*")

    # If the first arg isn't a known subcommand, treat everything as interactive prompt.
    known = {"chat", "exec", "e", "resume", "fork", "archive", "unarchive", "delete",
             "apply", "a", "login", "logout", "mcp", "mcp-server", "features",
             "execpolicy", "review", "doctor", "completion", "debug",
             "-h", "--help", "--version"}
    if argv and argv[0] not in known and not argv[0].startswith("-"):
        argv = ["chat"] + argv
    elif not argv or (argv and argv[0].startswith("-") and argv[0] not in ("-h", "--help", "--version")):
        argv = ["chat"] + argv

    args = parser.parse_args(argv)
    cmd = args.cmd or "chat"

    if cmd == "chat":
        cfg = _build_cfg(args)
        from .tui import TUI
        TUI(cfg, initial_prompt=" ".join(args.prompt)).run()
        return 0

    if cmd in ("exec", "e"):
        cfg = _build_cfg(args)
        from . import exec_mode
        rest = list(args.args)
        resume_last, resume_target = False, ""
        if rest and rest[0] == "resume":
            rest = rest[1:]
            if rest and rest[0] == "--last":
                resume_last = True
                rest = rest[1:]
            elif rest and not rest[0].startswith("-") and len(rest) > 1:
                resume_target = rest[0]
                rest = rest[1:]
            elif rest and len(rest) == 1:
                resume_last = True
        prompt = " ".join(rest).strip()
        if not prompt and not sys.stdin.isatty():
            prompt = sys.stdin.read().strip()
        if not prompt:
            print("error: exec requires a prompt", file=sys.stderr)
            return 2
        return exec_mode.run(cfg, prompt, json_mode=args.json,
                             output_last=args.output_last_message,
                             resume_target=resume_target, resume_last=resume_last)

    if cmd == "resume":
        cfg = _build_cfg(args)
        from .tui import TUI
        if args.last:
            s = sess.last_session(None if args.all_dirs else cfg.cwd,
                                  all_dirs=args.all_dirs)
            if not s:
                print("error: no sessions found")
                return 1
        elif args.session_id:
            s = sess.resolve(args.session_id)
        else:
            rows = sess.list_sessions(all_dirs=args.all_dirs, cwd=cfg.cwd)
            if not rows:
                print("no sessions found (try --all)")
                return 1
            print("recent sessions:")
            for i, r in enumerate(rows[:15]):
                ts = datetime.fromtimestamp(r.get("updated", 0)).strftime("%m-%d %H:%M")
                pin = "📌" if r.get("pinned") else "  "
                print(f"  [{i}] {pin} {r['id'][:8]}  {ts}  {r.get('name', '')[:56]}")
            try:
                choice = input("open which? [0] ").strip() or "0"
                s = sess.resolve(rows[int(choice)]["id"])
            except (ValueError, IndexError, EOFError):
                return 1
        TUI(cfg, resume_session=s).run()
        return 0

    if cmd == "fork":
        target = args.session_id
        if not target:
            last = sess.last_session(Path.cwd()) or sess.last_session(None, all_dirs=True)
            if not last:
                print("error: no session to fork")
                return 1
            target = last.id
        ns = sess.fork(target, temp=args.temp)
        print(f"forked → {ns.id}\nresume it with: codexclone resume {ns.id[:8]}")
        return 0

    if cmd == "archive":
        sess.set_flag(args.session_id, archived=True)
        print("archived")
        return 0
    if cmd == "unarchive":
        sess.set_flag(args.session_id, archived=False)
        print("unarchived")
        return 0
    if cmd == "delete":
        sess.delete(args.session_id)
        print("deleted")
        return 0

    if cmd in ("apply", "a"):
        target = args.session_id
        s = sess.resolve(target) if target else (
            sess.last_session(Path.cwd()) or sess.last_session(None, all_dirs=True))
        if not s:
            print("error: no session found")
            return 1
        patches = [e for e in s.events() if e.get("type") == "patch" and e.get("approved")]
        if not patches:
            print("error: that session contains no applied patches")
            return 1
        calls = [e for e in s.events() if e.get("type") == "tool_calls"]
        patch_text = ""
        for e in reversed(calls):
            for tc in e.get("tool_calls", []):
                fn = tc.get("function") or {}
                if fn.get("name") == "apply_patch":
                    try:
                        patch_text = json.loads(fn.get("arguments") or "{}").get("input", "")
                    except Exception:
                        pass
                    if patch_text:
                        break
            if patch_text:
                break
        if not patch_text:
            print("error: could not reconstruct patch")
            return 1
        from . import apply_patch as ap
        ops = ap.parse(patch_text)
        for op in ops:
            print(ap.apply_op(op, lambda rel: Path.cwd() / rel, lambda p: None))
        print("patch applied to current directory")
        return 0

    if cmd == "login":
        cfg = cfgmod.load()
        if args.action == "status":
            key = cfg.api_key()
            prov = cfg.get("model_provider")
            if key or not cfg.provider().get("env_key"):
                print(f"logged in (provider: {prov}, "
                      f"auth: {'api key' if key else 'none required'})")
                return 0
            print(f"not logged in — provider '{prov}' needs "
                  f"{cfg.provider().get('env_key')}")
            return 1
        if args.with_api_key or not sys.stdin.isatty():
            key = sys.stdin.readline().strip()
        else:
            import getpass
            key = getpass.getpass("API key: ").strip()
        if not key:
            print("error: empty key")
            return 1
        env_key = args.env_key or cfg.provider().get("env_key") or "OPENAI_API_KEY"
        auth = cfgmod.load_auth()
        auth[env_key] = key
        cfgmod.save_auth(auth)
        print(f"saved {env_key} to {cfgmod.auth_path()}")
        return 0

    if cmd == "logout":
        p = cfgmod.auth_path()
        if p.exists():
            p.unlink()
        print("credentials removed")
        return 0

    if cmd == "mcp":
        return _mcp_cmd(args)

    if cmd == "mcp-server":
        from . import mcp_server
        return mcp_server.serve()

    if cmd == "features":
        cfg = cfgmod.load()
        feats = cfg.get("features") or {}
        if args.action == "list" or not args.flag:
            for k, v in feats.items():
                print(f"  {k} = {v}")
            return 0
        val = args.action == "enable"
        cfgmod.save_config_patch({"features": {args.flag: val}})
        print(f"features.{args.flag} = {val} (saved to config.toml)")
        return 0

    if cmd == "execpolicy":
        from .sandbox import ExecPolicy
        command = " ".join(w for w in args.command_words if w != "--").strip()
        ep = ExecPolicy([Path(r) for r in args.rules])
        verdict = ep.check(command) or "allow (no rule matched)"
        if args.pretty:
            print(json.dumps({"command": command, "verdict": verdict}, indent=2))
        else:
            print(verdict)
        return 0

    if cmd == "review":
        cfg = _build_cfg(args)
        from . import review as review_mod
        out = review_mod.run_review(
            cfg, args.preset, args.ref,
            stream_cb=lambda s: (sys.stdout.write(s), sys.stdout.flush()))
        print()
        return 0

    if cmd == "doctor":
        cfg = _build_cfg(args)
        from . import doctor
        return doctor.run(cfg)

    if cmd == "completion":
        print(_completion_script(args.shell))
        return 0

    if cmd == "debug":
        if args.dbg_cmd == "prompt-input":
            cfg = _build_cfg(args)
            from . import runtime
            agent = runtime.build_agent(cfg, ui_notify=lambda *_: None,
                                        connect_mcp=False)
            msgs = [{"role": "system", "content": agent.system_prompt()}]
            if args.prompt:
                msgs.append({"role": "user", "content": " ".join(args.prompt)})
            print(json.dumps(msgs, indent=2))
            sess.delete(agent.session.id)
            return 0
        print("usage: codexclone debug prompt-input [prompt]")
        return 2

    parser.print_help()
    return 2


def _mcp_cmd(args) -> int:
    mcp_cmd = getattr(args, "mcp_cmd", None)
    cfg = cfgmod.load()
    servers = cfg.get("mcp_servers") or {}
    if mcp_cmd == "add":
        words = [w for w in args.command_line if w != "--"]
        if not words:
            print("usage: codexclone mcp add NAME [--env K=V] -- COMMAND [ARGS…]")
            return 2
        env = dict(kv.split("=", 1) for kv in args.env if "=" in kv)
        entry = {"command": words[0], "args": words[1:]}
        if env:
            entry["env"] = env
        cfgmod.save_config_patch({"mcp_servers": {args.name: entry}})
        print(f"added MCP server '{args.name}': {' '.join(words)}")
        return 0
    if mcp_cmd == "list":
        if getattr(args, "json", False):
            print(json.dumps(servers, indent=2))
        else:
            for name, spec in servers.items():
                print(f"  {name}: {spec.get('command')} {' '.join(spec.get('args', []))}")
            if not servers:
                print("  (none)")
        return 0
    if mcp_cmd == "get":
        spec = servers.get(args.name)
        if not spec:
            print(f"error: no MCP server '{args.name}'")
            return 1
        print(json.dumps(spec, indent=2) if args.json else spec)
        return 0
    if mcp_cmd == "remove":
        cfgmod.delete_config_key("mcp_servers", args.name)
        print(f"removed '{args.name}'")
        return 0
    print("usage: codexclone mcp add|get|list|remove …")
    return 2


def _completion_script(shell: str) -> str:
    cmds = ("chat exec resume fork archive unarchive delete apply login logout "
            "mcp mcp-server features execpolicy review doctor completion debug")
    if shell == "bash":
        return (f'_codexclone() {{ COMPREPLY=($(compgen -W "{cmds}" -- '
                f'"${{COMP_WORDS[COMP_CWORD]}}")); }}\n'
                f'complete -F _codexclone codexclone')
    if shell == "zsh":
        return (f'#compdef codexclone\n_arguments "1: :({cmds})"')
    return (f'complete -c codexclone -f -a "{cmds}"')


if __name__ == "__main__":
    sys.exit(main())
