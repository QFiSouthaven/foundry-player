"""
Foundry Conductor - Mission Queue & Unattended Batch Runner
============================================================
The Conductor sits BESIDE the Foundry Harness (App5) and puts it to work
while you sleep. You (or your AnythingLLM @agent) drop "missions" into a
queue; the Conductor runs each one through the Harness's proven agent loop
against your local LM Studio / Bionic server, then MACHINE-VERIFIES the
result against the mission's acceptance criteria. Failures trigger bounded
heal cycles. Every mission ends as a report bundle, a dashboard row, and a
distilled entry in the SAME memory ledger the Harness and AnythingLLM share.

Usage:
  python conductor.py                    -> watch the inbox forever (default)
  python conductor.py --once            -> run every queued mission, then exit
  python conductor.py --submit "goal"   -> queue a mission and exit
  python conductor.py --status          -> queue + server health summary
  python conductor.py --selftest        -> full end-to-end proof, no LLM needed

Mission files live in missions/inbox/ and are either:
  - .json  : {"name", "goal", "context", "criteria", "not_before",
              "max_steps", "heal_cycles"}   (only "goal" is required)
  - .md/.txt : the whole file is the goal (no machine verification)

Acceptance criteria (each a JSON object in the "criteria" list):
  {"check": "file_exists",    "path": "brief.md"}
  {"check": "file_contains",  "path": "brief.md", "text": "# Brief"}
  {"check": "file_min_bytes", "path": "brief.md", "bytes": 400}
  {"check": "answer_contains", "text": "done"}
Paths are relative to the shared Harness workspace and jailed to it.

Pure standard library. Python 3.10+. Requires the Foundry Harness (App5)
as a sibling folder (configurable via conductor_config.json -> harness_dir).
"""

import argparse
import html as html_mod
import json
import os
import re
import shutil
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent

DEFAULT_CONFIG = {
    "harness_dir": "../App5",
    "endpoint": "",              # blank = inherit from the Harness config / LM Studio default
    "api_key": "",
    "model": "",                 # blank = auto-detect from the server
    "temperature": 0.4,
    "max_steps": 24,
    "request_timeout_sec": 600,
    "poll_seconds": 20,
    "heal_cycles": 2,
    "allow_shell": False,        # unattended runs default to shell OFF (blocklist applies if ON)
    "workspace": "",             # blank = the Harness's workspace (shared)
    "memory_dir": "",            # blank = the Harness's memory (shared ledger)
}

MISSIONS_ROOT = Path(os.environ.get("CONDUCTOR_MISSIONS_DIR") or (SCRIPT_DIR / "missions"))
RUNS_DIR = Path(os.environ.get("CONDUCTOR_RUNS_DIR") or (SCRIPT_DIR / "runs"))
DASHBOARD_PATH = Path(os.environ.get("CONDUCTOR_DASHBOARD") or (SCRIPT_DIR / "dashboard.html"))

VALID_CHECKS = ("file_exists", "file_contains", "file_min_bytes", "answer_contains")
STEP_LIMIT_MARKER = "[Reached the step limit"


class MissionError(ValueError):
    """A mission file is malformed. Reported honestly, never crashes the loop."""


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
# Folders (the queue state machine)
# ---------------------------------------------------------------------------

def inbox():
    return MISSIONS_ROOT / "inbox"


def running():
    return MISSIONS_ROOT / "running"


def done():
    return MISSIONS_ROOT / "done"


def failed():
    return MISSIONS_ROOT / "failed"


def ensure_dirs():
    for d in (inbox(), running(), done(), failed()):
        d.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Config + Harness discovery
# ---------------------------------------------------------------------------

def load_config(path=None):
    cfg = dict(DEFAULT_CONFIG)
    cfg_path = Path(path) if path else SCRIPT_DIR / "conductor_config.json"
    if cfg_path.exists():
        try:
            user_cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            cfg.update({k: v for k, v in user_cfg.items() if k in DEFAULT_CONFIG})
        except json.JSONDecodeError as e:
            say(f"WARNING: {cfg_path.name} is not valid JSON ({e}). Using defaults.")
    return cfg


def locate_harness(cfg):
    hd = Path(cfg["harness_dir"])
    if not hd.is_absolute():
        hd = (SCRIPT_DIR / hd).resolve()
    if not (hd / "harness.py").exists() or not (hd / "toolbox.py").exists():
        raise SystemExit(
            f"Cannot find the Foundry Harness at: {hd}\n"
            "The Conductor drives the Harness - it needs App5 next door.\n"
            "Fix 'harness_dir' in conductor_config.json to point at the App5 folder."
        )
    return hd


def import_harness(harness_dir):
    sys.path.insert(0, str(harness_dir))
    import harness as harness_mod      # noqa: E402  (App5's agent loop)
    import toolbox as toolbox_mod      # noqa: E402  (App5's shared toolbox)
    return harness_mod, toolbox_mod


def prepare(cfg):
    """Resolve harness location, inherit its endpoint, fix shared paths."""
    hd = locate_harness(cfg)
    harness_mod, toolbox_mod = import_harness(hd)
    hcfg_path = hd / "harness_config.json"
    if hcfg_path.exists():
        try:
            hcfg = json.loads(hcfg_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            hcfg = {}
        for key in ("endpoint", "api_key"):
            if not cfg[key] and hcfg.get(key):
                cfg[key] = hcfg[key]
    if not cfg["endpoint"]:
        cfg["endpoint"] = "http://127.0.0.1:1234/v1"
    cfg["_harness_dir"] = hd
    cfg["_workspace"] = Path(cfg["workspace"]).resolve() if cfg["workspace"] else (hd / "workspace")
    cfg["_memory_dir"] = Path(cfg["memory_dir"]).resolve() if cfg["memory_dir"] else (hd / "memory")
    cfg["_model"] = cfg["model"]  # filled by auto-detect on first run if blank
    return cfg, harness_mod, toolbox_mod


# ---------------------------------------------------------------------------
# Missions: submit / parse / validate
# ---------------------------------------------------------------------------

def sanitize_name(name):
    name = re.sub(r"[^A-Za-z0-9_-]+", "-", str(name or "").strip()).strip("-")
    return name[:40] or "mission"


def normalize_mission(obj, fallback_name="mission"):
    if not isinstance(obj, dict):
        raise MissionError("mission must be a JSON object like {\"goal\": \"...\"}")
    goal = str(obj.get("goal") or "").strip()
    if not goal:
        raise MissionError("mission has no 'goal' - nothing to do")
    mission = {
        "name": sanitize_name(obj.get("name") or fallback_name),
        "goal": goal,
        "context": str(obj.get("context") or "").strip(),
        "criteria": [],
        "not_before": str(obj.get("not_before") or "").strip(),
        "max_steps": None,
        "heal_cycles": None,
    }
    criteria = obj.get("criteria") or []
    if not isinstance(criteria, list):
        raise MissionError("'criteria' must be a list of check objects")
    for c in criteria:
        if not isinstance(c, dict) or c.get("check") not in VALID_CHECKS:
            raise MissionError(
                f"bad criterion: {json.dumps(c) if isinstance(c, dict) else repr(c)}. "
                f"Valid checks: {', '.join(VALID_CHECKS)}")
        if c["check"] in ("file_exists", "file_contains", "file_min_bytes") and not str(c.get("path") or "").strip():
            raise MissionError(f"criterion '{c['check']}' needs a 'path'")
        if c["check"] in ("file_contains", "answer_contains") and not str(c.get("text") or "").strip():
            raise MissionError(f"criterion '{c['check']}' needs a 'text'")
        if c["check"] == "file_min_bytes":
            try:
                c["bytes"] = int(c.get("bytes", 1))
            except (TypeError, ValueError):
                raise MissionError("criterion 'file_min_bytes' needs a numeric 'bytes'")
        mission["criteria"].append(c)
    if obj.get("max_steps") is not None:
        try:
            mission["max_steps"] = max(4, min(64, int(obj["max_steps"])))
        except (TypeError, ValueError):
            raise MissionError("'max_steps' must be a number")
    if obj.get("heal_cycles") is not None:
        try:
            mission["heal_cycles"] = max(0, min(5, int(obj["heal_cycles"])))
        except (TypeError, ValueError):
            raise MissionError("'heal_cycles' must be a number")
    if mission["not_before"]:
        try:
            datetime.fromisoformat(mission["not_before"])
        except ValueError:
            raise MissionError(
                f"'not_before' is not an ISO date-time: {mission['not_before']} "
                "(use e.g. 2026-08-02T06:00:00, local time)")
    return mission


def parse_mission_file(path):
    text = path.read_text(encoding="utf-8", errors="replace")
    fallback = path.stem.split("__")[-1]
    suffix = path.suffix.lower()
    if suffix in (".txt", ".md"):
        return normalize_mission({"goal": text.strip(), "name": fallback}, fallback)
    if suffix == ".json":
        try:
            obj = json.loads(text)
        except json.JSONDecodeError as e:
            raise MissionError(f"invalid JSON: {e}")
        return normalize_mission(obj, fallback)
    raise MissionError(f"unsupported mission file type '{path.suffix}' (use .json, .md or .txt)")


def eligible(mission, now=None):
    nb = mission.get("not_before")
    if not nb:
        return True
    try:
        return (now or datetime.now()) >= datetime.fromisoformat(nb)
    except ValueError:
        return True


def submit_mission(goal, name=None, criteria=None, not_before=None, max_steps=None, heal_cycles=None):
    """Validate and drop a mission json into the inbox. Returns the file path."""
    obj = {"goal": goal, "name": name or sanitize_name(str(goal)[:32])}
    if criteria:
        obj["criteria"] = criteria
    if not_before:
        obj["not_before"] = not_before
    if max_steps is not None:
        obj["max_steps"] = max_steps
    if heal_cycles is not None:
        obj["heal_cycles"] = heal_cycles
    mission = normalize_mission(obj, obj["name"])  # raises MissionError if bad
    ensure_dirs()
    stamp = time.strftime("%Y%m%d-%H%M%S")
    base = f"{stamp}__{mission['name']}"
    path = inbox() / f"{base}.json"
    i = 2
    while path.exists():
        path = inbox() / f"{base}_{i}.json"
        i += 1
    payload = {k: v for k, v in mission.items() if v not in (None, "", [])}
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Verification (deterministic - no LLM involved)
# ---------------------------------------------------------------------------

def _inside_workspace(workspace, rel_path):
    p = Path(str(rel_path).replace("\\", "/"))
    candidate = p.resolve() if p.is_absolute() else (Path(workspace) / p).resolve()
    candidate.relative_to(Path(workspace).resolve())  # ValueError on escape
    return candidate


def describe_criterion(c):
    kind = c["check"]
    if kind == "file_exists":
        return f"the file '{c['path']}' must exist"
    if kind == "file_contains":
        return f"the file '{c['path']}' must contain the text: {c['text']}"
    if kind == "file_min_bytes":
        return f"the file '{c['path']}' must be at least {c['bytes']} bytes"
    return f"your final summary must contain: {c['text']}"


def evaluate_criteria(criteria, workspace, final_answer):
    results = []
    for c in criteria:
        kind = c["check"]
        ok, detail = False, ""
        label = describe_criterion(c)
        try:
            if kind == "file_exists":
                ok = _inside_workspace(workspace, c["path"]).is_file()
                detail = "" if ok else "file not found"
            elif kind == "file_contains":
                p = _inside_workspace(workspace, c["path"])
                if not p.is_file():
                    detail = "file not found"
                else:
                    ok = c["text"].lower() in p.read_text(encoding="utf-8", errors="replace").lower()
                    detail = "" if ok else "text not present in the file"
            elif kind == "file_min_bytes":
                p = _inside_workspace(workspace, c["path"])
                size = p.stat().st_size if p.is_file() else -1
                ok = size >= int(c["bytes"])
                detail = f"actual size: {size} bytes"
            elif kind == "answer_contains":
                ok = c["text"].lower() in (final_answer or "").lower()
                detail = "" if ok else "text not present in the final answer"
        except ValueError as e:
            detail = str(e)
        except OSError as e:
            detail = f"{type(e).__name__}: {e}"
        results.append({"label": label, "ok": bool(ok), "detail": detail})
    return results


# ---------------------------------------------------------------------------
# Mission execution (reuses the Harness's proven Agent loop)
# ---------------------------------------------------------------------------

def compose_prompt(mission):
    lines = [f"MISSION: {mission['name']}", "", "GOAL:", mission["goal"]]
    if mission["context"]:
        lines += ["", "CONTEXT:", mission["context"]]
    if mission["criteria"]:
        lines += ["", "ACCEPTANCE CRITERIA (a machine will verify ALL of these after you finish):"]
        for c in mission["criteria"]:
            lines.append(f"- {describe_criterion(c)}")
    lines += ["", "Complete the mission now using your tools. File paths are relative to your "
              "workspace. When everything is done, reply with a short summary of what you actually did."]
    return "\n".join(lines)


def heal_message(checks, attempt, budget):
    fails = [c for c in checks if not c["ok"]]
    lines = [f"MISSION VERIFICATION FAILED (heal attempt {attempt} of {budget}).",
             "These machine checks did not pass:"]
    for c in fails:
        lines.append(f"- {c['label']}" + (f"  [{c['detail']}]" if c["detail"] else ""))
    lines += ["", "Fix exactly these problems using your tools, then reply with a short summary."]
    return "\n".join(lines)


def run_mission(mission, cfg, harness_mod, toolbox_mod, quiet=True):
    agent_cfg = {
        "endpoint": cfg["endpoint"],
        "api_key": cfg["api_key"],
        "model": cfg["_model"],
        "temperature": cfg["temperature"],
        "max_steps": mission["max_steps"] or cfg["max_steps"],
        "request_timeout_sec": cfg["request_timeout_sec"],
        "auto_approve_shell": True,        # never block unattended runs on input()
        "workspace": str(cfg["_workspace"]),
    }
    agent = harness_mod.Agent(agent_cfg, auto_yes=True, quiet=quiet)
    # Same loop, but OUR safety posture: shell per config (blocklist still applies),
    # shared memory ledger, per-mission transcript folder.
    agent.box = toolbox_mod.Toolbox(cfg["_workspace"], memory_dir=cfg["_memory_dir"],
                                    allow_shell=cfg["allow_shell"], shell_approver=None)
    agent.runs_dir = RUNS_DIR / mission["name"]
    agent.runs_dir.mkdir(parents=True, exist_ok=True)

    heal_budget = mission["heal_cycles"] if mission["heal_cycles"] is not None else cfg["heal_cycles"]
    started = time.time()
    final = agent.run(compose_prompt(mission))
    heals = 0
    while True:
        step_limited = final.startswith(STEP_LIMIT_MARKER)
        checks = [{"label": "agent finished within the step limit",
                   "ok": not step_limited,
                   "detail": "" if not step_limited else "hit max_steps before giving a final answer"}]
        checks += evaluate_criteria(mission["criteria"], cfg["_workspace"], final)
        all_ok = all(c["ok"] for c in checks)
        if all_ok or heals >= heal_budget:
            break
        heals += 1
        final = agent.run(heal_message(checks, heals, heal_budget))

    if mission["criteria"]:
        verdict = "PASS" if all_ok else "FAIL"
    else:
        verdict = "PASS_UNVERIFIED" if all_ok else "FAIL"
    return {
        "name": mission["name"],
        "verdict": verdict,
        "heals": heals,
        "heal_budget": heal_budget,
        "duration_sec": round(time.time() - started, 1),
        "model": cfg["_model"],
        "endpoint": cfg["endpoint"],
        "finished": time.strftime("%Y-%m-%d %H:%M:%S"),
        "checks": checks,
        "final": final,
        "error": "",
    }


# ---------------------------------------------------------------------------
# Reports, bundles, memory distillation, dashboard
# ---------------------------------------------------------------------------

def render_report_md(mission, result):
    name = mission["name"] if mission else result.get("name", "?")
    lines = [f"# Mission report: {name}", ""]
    lines.append(f"- Verdict: **{result['verdict']}**")
    lines.append(f"- Finished: {result.get('finished', time.strftime('%Y-%m-%d %H:%M:%S'))}")
    if result.get("duration_sec") is not None:
        lines.append(f"- Duration: {result['duration_sec']}s")
    if result.get("heal_budget") is not None:
        lines.append(f"- Heal cycles used: {result.get('heals', 0)} of {result.get('heal_budget', 0)}")
    if result.get("model"):
        lines.append(f"- Model: {result['model']}")
    if mission:
        lines += ["", "## Goal", "", mission["goal"]]
    if result.get("checks"):
        lines += ["", "## Acceptance checks", ""]
        for c in result["checks"]:
            mark = "PASS" if c["ok"] else "FAIL"
            extra = f"  ({c['detail']})" if (c["detail"] and not c["ok"]) else ""
            lines.append(f"- [{mark}] {c['label']}{extra}")
    if result.get("final"):
        lines += ["", "## Final answer from the model", "", result["final"]]
    if result.get("error"):
        lines += ["", "## Error", "", result["error"]]
    lines.append("")
    return "\n".join(lines)


def make_bundle(mission_file, mission, result):
    """Move the mission file + reports into missions/done or missions/failed."""
    ensure_dirs()
    root = done() if result["verdict"] in ("PASS", "PASS_UNVERIFIED") else failed()
    name = mission["name"] if mission else sanitize_name(mission_file.stem.split("__")[-1])
    result.setdefault("name", name)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    bundle = root / f"{stamp}__{name}"
    i = 2
    while bundle.exists():
        bundle = root / f"{stamp}__{name}_{i}"
        i += 1
    bundle.mkdir(parents=True)
    try:
        shutil.move(str(mission_file), str(bundle / ("mission" + mission_file.suffix)))
    except OSError:
        pass
    slim = {k: v for k, v in result.items() if k != "final"}
    slim["final"] = (result.get("final") or "")[:4000]
    (bundle / "report.json").write_text(json.dumps(slim, indent=2, ensure_ascii=False),
                                        encoding="utf-8")
    (bundle / "report.md").write_text(render_report_md(mission, result), encoding="utf-8")
    return bundle


def distill_to_memory(toolbox_mod, cfg, mission, result):
    """Every mission outcome becomes a shared memory both apps can recall."""
    try:
        box = toolbox_mod.Toolbox(cfg["_workspace"], memory_dir=cfg["_memory_dir"],
                                  allow_shell=False, shell_approver=None)
        summary = (f"Mission '{result['name']}' finished {result['verdict']} "
                   f"in {result.get('duration_sec', '?')}s with {result.get('heals', 0)} heal cycle(s). "
                   f"Goal: {(mission['goal'][:200] if mission else 'unparseable mission')}. "
                   f"Outcome: {(result.get('final') or result.get('error') or '')[:300]}")
        box.call("memory_save", {"key": f"mission {result['name']}: {result['verdict']}",
                                 "content": summary,
                                 "tags": f"conductor,mission,{result['verdict'].lower()}"})
    except Exception as e:  # noqa: BLE001 - memory is best-effort, never kills the queue
        say(f"  (memory distillation skipped: {e})")


VERDICT_COLORS = {"PASS": "#22b573", "PASS_UNVERIFIED": "#3a9bd5",
                  "FAIL": "#e0533d", "INVALID": "#9a8f80"}


def render_dashboard():
    ensure_dirs()
    esc = html_mod.escape
    bundles = sorted((p for root in (done(), failed()) for p in root.iterdir() if p.is_dir()),
                     key=lambda p: p.name, reverse=True)[:100]
    rows = []
    counts = {"PASS": 0, "PASS_UNVERIFIED": 0, "FAIL": 0, "INVALID": 0}
    for b in bundles:
        verdict, heals, dur, model = "?", "", "", ""
        rj = b / "report.json"
        if rj.exists():
            try:
                rep = json.loads(rj.read_text(encoding="utf-8"))
                verdict = rep.get("verdict", "?")
                heals = rep.get("heals", "")
                dur = rep.get("duration_sec", "")
                model = rep.get("model", "")
            except (json.JSONDecodeError, OSError):
                pass
        counts[verdict] = counts.get(verdict, 0) + 1
        stamp = b.name.split("__")[0]
        name = "__".join(b.name.split("__")[1:]) or b.name
        color = VERDICT_COLORS.get(verdict, "#9a8f80")
        rel = b.relative_to(MISSIONS_ROOT.parent) if MISSIONS_ROOT.parent in b.parents else b
        rows.append(
            f"<tr><td>{esc(stamp)}</td><td>{esc(name)}</td>"
            f"<td><span class='v' style='background:{color}'>{esc(str(verdict))}</span></td>"
            f"<td>{esc(str(heals))}</td><td>{esc(str(dur))}</td><td>{esc(str(model))}</td>"
            f"<td><a href='{esc(str(rel).replace(os.sep, '/'))}/report.md'>report</a></td></tr>")

    queue_rows = []
    for f in sorted(p for p in inbox().iterdir() if p.is_file()):
        state = "queued"
        try:
            m = parse_mission_file(f)
            if not eligible(m):
                state = f"waiting until {m['not_before']}"
            qname = m["name"]
        except MissionError as e:
            qname, state = f.name, f"INVALID: {e}"
        queue_rows.append(f"<tr><td>{esc(qname)}</td><td>{esc(state)}</td></tr>")
    for f in sorted(p for p in running().iterdir() if p.is_file()):
        queue_rows.append(f"<tr><td>{esc(f.name)}</td><td>running now</td></tr>")

    html = f"""<!doctype html>
<html><head><meta charset="utf-8"><title>Foundry Conductor - Mission Dashboard</title>
<meta http-equiv="refresh" content="30">
<style>
 body{{font-family:Segoe UI,Arial,sans-serif;background:#141210;color:#e8e2d9;margin:0;padding:24px}}
 h1{{font-size:20px;margin:0 0 4px}} .sub{{color:#9a8f80;font-size:12px;margin-bottom:18px}}
 .cards{{display:flex;gap:12px;margin-bottom:20px;flex-wrap:wrap}}
 .card{{background:#1e1b17;border:1px solid #2c2823;border-radius:8px;padding:10px 16px;min-width:110px}}
 .card b{{display:block;font-size:22px}} .card span{{font-size:11px;color:#9a8f80}}
 table{{border-collapse:collapse;width:100%;margin-bottom:24px;font-size:13px}}
 th{{text-align:left;color:#9a8f80;font-weight:600;padding:6px 10px;border-bottom:1px solid #2c2823}}
 td{{padding:6px 10px;border-bottom:1px solid #221f1b}}
 .v{{padding:2px 8px;border-radius:10px;color:#141210;font-weight:700;font-size:11px}}
 a{{color:#3a9bd5}} h2{{font-size:15px;color:#c9c0b2}}
</style></head><body>
<h1>Foundry Conductor - Mission Dashboard</h1>
<div class="sub">generated {time.strftime('%Y-%m-%d %H:%M:%S')} - refreshes every 30s while open</div>
<div class="cards">
 <div class="card"><b style="color:#22b573">{counts.get('PASS', 0)}</b><span>PASS (verified)</span></div>
 <div class="card"><b style="color:#3a9bd5">{counts.get('PASS_UNVERIFIED', 0)}</b><span>done (no criteria)</span></div>
 <div class="card"><b style="color:#e0533d">{counts.get('FAIL', 0)}</b><span>FAIL</span></div>
 <div class="card"><b style="color:#9a8f80">{len(queue_rows)}</b><span>in queue</span></div>
</div>
<h2>Queue</h2>
<table><tr><th>Mission</th><th>State</th></tr>{''.join(queue_rows) or '<tr><td colspan=2>(empty)</td></tr>'}</table>
<h2>Results (newest first)</h2>
<table><tr><th>When</th><th>Mission</th><th>Verdict</th><th>Heals</th><th>Seconds</th><th>Model</th><th>Report</th></tr>
{''.join(rows) or '<tr><td colspan=7>(no missions run yet)</td></tr>'}</table>
</body></html>"""
    try:
        DASHBOARD_PATH.write_text(html, encoding="utf-8")
    except OSError as e:
        say(f"  (dashboard write skipped: {e})")


# ---------------------------------------------------------------------------
# The queue processor
# ---------------------------------------------------------------------------

def _recover_running():
    """Crash recovery: anything left in running/ goes back to the inbox."""
    for f in list(running().iterdir()):
        if f.is_file():
            shutil.move(str(f), str(inbox() / f.name))


def _detect_model(cfg, harness_mod):
    if cfg["_model"]:
        return True
    probe = {"endpoint": cfg["endpoint"], "api_key": cfg["api_key"], "model": ""}
    cfg["_model"] = harness_mod.detect_model(probe)
    return True


def process_once(cfg, harness_mod, toolbox_mod, quiet=True, verbose=True):
    """Run every eligible queued mission. Returns a summary dict,
    or None if the LLM server is unreachable (missions stay queued)."""
    ensure_dirs()
    _recover_running()
    summary = {"PASS": 0, "PASS_UNVERIFIED": 0, "FAIL": 0, "INVALID": 0}

    while True:
        progressed = False
        for f in sorted(p for p in inbox().iterdir() if p.is_file()):
            try:
                mission = parse_mission_file(f)
            except MissionError as e:
                claimed = running() / f.name
                shutil.move(str(f), str(claimed))
                result = {"name": sanitize_name(f.stem.split("__")[-1]), "verdict": "INVALID",
                          "error": str(e), "final": "", "checks": [],
                          "finished": time.strftime("%Y-%m-%d %H:%M:%S")}
                bundle = make_bundle(claimed, None, result)
                summary["INVALID"] += 1
                if verbose:
                    say(f"  [INVALID] {f.name} - {e}")
                render_dashboard()
                progressed = True
                break
            if not eligible(mission):
                continue

            try:
                _detect_model(cfg, harness_mod)
            except (harness_mod.ServerDown, RuntimeError) as e:
                if verbose:
                    say(f"SERVER NOT READY: {e}")
                render_dashboard()
                return None

            claimed = running() / f.name
            shutil.move(str(f), str(claimed))
            if verbose:
                say(f"> mission '{mission['name']}' started (model: {cfg['_model']})")
            try:
                result = run_mission(mission, cfg, harness_mod, toolbox_mod, quiet=quiet)
            except harness_mod.ServerDown as e:
                shutil.move(str(claimed), str(inbox() / claimed.name))
                if verbose:
                    say(f"SERVER LOST MID-MISSION: {e}\n  mission requeued.")
                render_dashboard()
                return None
            except Exception as e:  # noqa: BLE001 - one bad mission never kills the queue
                result = {"name": mission["name"], "verdict": "FAIL",
                          "error": f"{type(e).__name__}: {e}", "final": "", "checks": [],
                          "heals": 0, "heal_budget": 0, "duration_sec": 0,
                          "model": cfg.get("_model", ""),
                          "finished": time.strftime("%Y-%m-%d %H:%M:%S")}
            bundle = make_bundle(claimed, mission, result)
            distill_to_memory(toolbox_mod, cfg, mission, result)
            render_dashboard()
            summary[result["verdict"]] = summary.get(result["verdict"], 0) + 1
            if verbose:
                say(f"  [{result['verdict']}] {mission['name']} "
                    f"({result.get('heals', 0)} heals, {result.get('duration_sec', 0)}s) "
                    f"-> {bundle.name}")
            progressed = True
            break
        if not progressed:
            break

    summary["waiting"] = sum(1 for p in inbox().iterdir() if p.is_file())
    render_dashboard()
    return summary


def watch(cfg, harness_mod, toolbox_mod):
    say(f"Watching the inbox every {cfg['poll_seconds']}s. Drop mission files into:")
    say(f"  {inbox()}")
    say("Press Ctrl+C to stop.\n")
    idle_polls = 0
    while True:
        summary = process_once(cfg, harness_mod, toolbox_mod, quiet=True, verbose=True)
        if summary is None:
            say(f"  (server unreachable - retrying in {cfg['poll_seconds']}s; "
                "start LM Studio's server and load a model)")
            cfg["_model"] = cfg["model"]  # force re-detect once it's back
            idle_polls = 0
        elif sum(v for k, v in summary.items() if k != "waiting") == 0:
            idle_polls += 1
            if idle_polls % 45 == 1:  # roughly every 15 min at default poll
                say(f"  (idle - queue empty at {time.strftime('%H:%M:%S')}, still watching)")
        else:
            idle_polls = 0
        time.sleep(max(2, int(cfg["poll_seconds"])))


def status(cfg):
    ensure_dirs()
    say("Foundry Conductor - status")
    say("-" * 40)
    try:
        req = urllib.request.Request(cfg["endpoint"].rstrip("/") + "/models")
        with urllib.request.urlopen(req, timeout=5):
            say(f"  server   : REACHABLE at {cfg['endpoint']}")
    except Exception as e:  # noqa: BLE001
        say(f"  server   : NOT reachable at {cfg['endpoint']} ({type(e).__name__})")
    say(f"  workspace: {cfg['_workspace']}")
    say(f"  memory   : {cfg['_memory_dir'] / 'ledger.json'}")
    n_in = sum(1 for p in inbox().iterdir() if p.is_file())
    n_run = sum(1 for p in running().iterdir() if p.is_file())
    say(f"  queue    : {n_in} in inbox, {n_run} marked running")
    bundles = sorted((p for root in (done(), failed()) for p in root.iterdir() if p.is_dir()),
                     key=lambda p: p.name, reverse=True)[:5]
    if bundles:
        say("  recent   :")
        for b in bundles:
            verdict = "?"
            rj = b / "report.json"
            if rj.exists():
                try:
                    verdict = json.loads(rj.read_text(encoding="utf-8")).get("verdict", "?")
                except (json.JSONDecodeError, OSError):
                    pass
            say(f"    [{verdict}] {b.name}")
    say(f"  dashboard: {DASHBOARD_PATH}")


# ---------------------------------------------------------------------------
# Self test (mock LLM server; proves queue -> run -> verify -> heal -> report
# -> dashboard -> memory, end to end, with zero real models involved)
# ---------------------------------------------------------------------------

def selftest():
    import tempfile
    import threading
    from mock_missions import make_mock_server

    global MISSIONS_ROOT, RUNS_DIR, DASHBOARD_PATH
    say("Foundry Conductor self-test")
    say("=" * 40)
    results = []

    def check(label, ok, detail=""):
        results.append(ok)
        say(f"  [{'PASS' if ok else 'FAIL'}] {label}" + (f" - {detail}" if detail and not ok else ""))

    tmp = Path(tempfile.mkdtemp(prefix="conductor_selftest_"))
    MISSIONS_ROOT = tmp / "missions"
    RUNS_DIR = tmp / "runs"
    DASHBOARD_PATH = tmp / "dashboard.html"

    server, port = make_mock_server()
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def bundle_for(name, root):
        hits = sorted((d for d in root.iterdir() if d.is_dir() and f"__{name}" in d.name),
                      key=lambda d: d.name, reverse=True)
        return hits[0] if hits else None

    def report_of(name, root):
        b = bundle_for(name, root)
        if not b or not (b / "report.json").exists():
            return None
        return json.loads((b / "report.json").read_text(encoding="utf-8"))

    try:
        cfg = dict(DEFAULT_CONFIG)
        cfg.update({"endpoint": f"http://127.0.0.1:{port}/v1", "model": "mock-conductor",
                    "heal_cycles": 2, "workspace": str(tmp / "ws"),
                    "memory_dir": str(tmp / "mem")})
        cfg, harness_mod, toolbox_mod = prepare(cfg)

        # -- queue six scenarios ------------------------------------------
        submit_mission("Create brief.txt containing the text MISSION-ALPHA-DONE.",
                       name="mission-alpha",
                       criteria=[{"check": "file_exists", "path": "brief.txt"},
                                 {"check": "file_contains", "path": "brief.txt",
                                  "text": "MISSION-ALPHA-DONE"},
                                 {"check": "file_min_bytes", "path": "brief.txt", "bytes": 5},
                                 {"check": "answer_contains", "text": "MISSION-ACCOMPLISHED"}])
        submit_mission("Write beta.txt; it must end up containing BETA-FIXED.",
                       name="mission-beta",
                       criteria=[{"check": "file_contains", "path": "beta.txt",
                                  "text": "BETA-FIXED"}])
        submit_mission("Write gamma.txt containing GAMMA-CORRECT.",
                       name="mission-gamma",
                       criteria=[{"check": "file_contains", "path": "gamma.txt",
                                  "text": "GAMMA-CORRECT"}])
        ensure_dirs()
        (inbox() / "delta-note.md").write_text("Acknowledge this note for the record.",
                                               encoding="utf-8")
        submit_mission("A mission from the future.", name="mission-epsilon",
                       not_before="2999-01-01T00:00:00")
        (inbox() / "zz-broken.json").write_text("{this is not json", encoding="utf-8")

        summary = process_once(cfg, harness_mod, toolbox_mod, quiet=True, verbose=False)
        check("queue processed without a server outage", summary is not None)

        ws = Path(cfg["_workspace"])
        brief = ws / "brief.txt"
        check("alpha: model wrote brief.txt with the right content",
              brief.is_file() and "MISSION-ALPHA-DONE" in brief.read_text(encoding="utf-8"))
        rep = report_of("mission-alpha", done())
        check("alpha: verdict PASS with 0 heal cycles",
              bool(rep) and rep["verdict"] == "PASS" and rep["heals"] == 0,
              json.dumps(rep)[:120] if rep else "no report")

        rep = report_of("mission-beta", done())
        check("beta: failed verification once, HEALED, then passed",
              bool(rep) and rep["verdict"] == "PASS" and rep["heals"] == 1,
              json.dumps(rep)[:120] if rep else "no report")

        rep = report_of("mission-gamma", failed())
        check("gamma: honest FAIL after exhausting heal cycles",
              bool(rep) and rep["verdict"] == "FAIL" and rep["heals"] == 2,
              json.dumps(rep)[:120] if rep else "no report")
        b = bundle_for("mission-gamma", failed())
        md = (b / "report.md").read_text(encoding="utf-8") if b else ""
        check("gamma: report.md names the exact failing check", "GAMMA-CORRECT" in md)

        rep = report_of("delta-note", done())
        check("delta: plain .md mission runs as PASS_UNVERIFIED",
              bool(rep) and rep["verdict"] == "PASS_UNVERIFIED",
              json.dumps(rep)[:120] if rep else "no report")

        still_queued = any("mission-epsilon" in p.name for p in inbox().iterdir())
        check("epsilon: not_before in the future stays queued", still_queued)

        rep = report_of("zz-broken", failed())
        check("broken json: quarantined as INVALID with the parse error",
              bool(rep) and rep["verdict"] == "INVALID" and "JSON" in rep.get("error", ""),
              json.dumps(rep)[:120] if rep else "no report")

        dash = DASHBOARD_PATH.read_text(encoding="utf-8") if DASHBOARD_PATH.exists() else ""
        check("dashboard.html regenerated and lists the missions",
              "mission-alpha" in dash and "mission-gamma" in dash)

        ledger_path = Path(cfg["_memory_dir"]) / "ledger.json"
        ledger = ledger_path.read_text(encoding="utf-8") if ledger_path.exists() else ""
        check("shared memory ledger holds distilled mission outcomes",
              "mission-beta" in ledger and "PASS" in ledger)

        transcripts = list(RUNS_DIR.rglob("run-*.json"))
        check("per-mission transcripts were logged", len(transcripts) >= 3,
              f"found {len(transcripts)}")
    finally:
        server.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)

    say("=" * 40)
    passed, total = sum(results), len(results)
    say(f"Result: {passed}/{total} checks passed.")
    if passed == total:
        say("ALL SYSTEMS GO. The Conductor is fully operational.")
        return 0
    say("Some checks failed - see above.")
    return 1


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    _configure_console()
    ap = argparse.ArgumentParser(description="Foundry Conductor - mission queue for local LLM agents")
    ap.add_argument("--once", action="store_true", help="process every queued mission, then exit")
    ap.add_argument("--watch", action="store_true", help="keep watching the inbox (default)")
    ap.add_argument("--submit", metavar="GOAL", help="queue a mission and exit")
    ap.add_argument("--name", help="mission name for --submit")
    ap.add_argument("--criteria", help="JSON array of acceptance checks for --submit")
    ap.add_argument("--not-before", dest="not_before", help="earliest start, e.g. 2026-08-02T06:00")
    ap.add_argument("--status", action="store_true", help="queue and server health summary")
    ap.add_argument("--selftest", action="store_true", help="end-to-end self test (no LLM needed)")
    ap.add_argument("--config", help="path to a config json")
    args = ap.parse_args()

    if args.selftest:
        sys.exit(selftest())

    cfg = load_config(args.config)

    if args.submit:
        criteria = None
        if args.criteria:
            try:
                criteria = json.loads(args.criteria)
            except json.JSONDecodeError as e:
                say(f"ERROR: --criteria is not valid JSON: {e}")
                sys.exit(1)
        try:
            path = submit_mission(args.submit, name=args.name, criteria=criteria,
                                  not_before=args.not_before)
        except MissionError as e:
            say(f"ERROR: {e}")
            sys.exit(1)
        say(f"Queued: {path.name}")
        say("It will run the next time the Conductor processes the queue "
            "(run_conductor.bat, or conductor.py --once).")
        return

    cfg, harness_mod, toolbox_mod = prepare(cfg)
    ensure_dirs()

    if args.status:
        status(cfg)
        return

    say("Foundry Conductor")
    say("-" * 40)
    say(f"  endpoint : {cfg['endpoint']}")
    say(f"  harness  : {cfg['_harness_dir']}")
    say(f"  workspace: {cfg['_workspace']}   (shared with the Harness)")
    say(f"  shell    : {'ON (blocklist applies)' if cfg['allow_shell'] else 'OFF'}")
    say("-" * 40)

    if args.once:
        summary = process_once(cfg, harness_mod, toolbox_mod, quiet=False, verbose=True)
        if summary is None:
            sys.exit(1)
        ran = sum(v for k, v in summary.items() if k != "waiting")
        say(f"\nDone. {ran} mission(s) processed, {summary['waiting']} still waiting. "
            f"Dashboard: {DASHBOARD_PATH.name}")
        return

    try:
        watch(cfg, harness_mod, toolbox_mod)
    except KeyboardInterrupt:
        say("\nbye.")


if __name__ == "__main__":
    main()
