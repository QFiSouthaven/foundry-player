"""The agent core: turn loop with tool dispatch, compaction, plan/review modes."""
from __future__ import annotations

import json
import platform
from datetime import date

from . import agents_md
from .providers import ModelClient, ModelError

BASE_PROMPT = """You are Codex Clone, an expert AI coding agent running in the \
user's terminal, working inside their repository.

Rules:
- Prefer taking action with tools over describing what the user could do.
- Investigate before editing: list directories and read files first.
- Make file changes ONLY via the apply_patch tool (never via shell redirection).
- Use the shell tool for builds, tests, git, and inspection commands.
- Keep a plan with update_plan for multi-step work; update statuses as you go.
- After making changes, verify them (run tests / run the code) when feasible.
- Be concise in your final answer: summarize what changed and how it was verified.
- Never invent file contents or command output; if a tool fails, adapt.
- Respect the sandbox: some actions may be denied; work within what is allowed \
or explain what approval is needed."""


class Agent:
    def __init__(self, cfg, session, executor, ui_stream=None, ui_notify=print,
                 event_cb=None):
        self.cfg = cfg
        self.session = session
        self.executor = executor
        self.ui_stream = ui_stream
        self.ui_notify = ui_notify
        self.event_cb = event_cb or (lambda e: None)
        self.client = ModelClient(cfg.base_url(), cfg.api_key())
        self.total_tokens = 0
        self.plan_mode = False

    # ------------------------------------------------------------------
    def system_prompt(self) -> str:
        env = (f"<environment>\ncwd: {self.cfg.cwd}\nos: {platform.system()} "
               f"{platform.release()}\ndate: {date.today().isoformat()}\n"
               f"sandbox: {self.executor.sandbox.mode}\n"
               f"approval_policy: {self.executor.approvals.policy}\n"
               f"network_access: {self.executor.sandbox.network_access}\n"
               f"workspace_roots: {[str(r) for r in self.executor.sandbox.roots]}\n"
               f"</environment>")
        parts = [BASE_PROMPT, env]
        instr = agents_md.combined_instructions(self.cfg.cwd)
        if instr:
            parts.append("<project_instructions>\n" + instr + "\n</project_instructions>")
        if self.plan_mode:
            parts.append("PLAN MODE: Do not modify any files or run mutating commands. "
                         "Investigate and produce a step-by-step implementation plan.")
        return "\n\n".join(parts)

    # ------------------------------------------------------------------
    def run_turn(self, user_content) -> str:
        """user_content: str or multimodal content list. Returns final text."""
        self.session.append({"type": "user_message", "content": user_content})
        self.event_cb({"type": "turn.started"})
        self._maybe_compact()
        turns = 0
        max_turns = int(self.cfg.get("max_turns", 40))
        while True:
            turns += 1
            if turns > max_turns:
                msg = f"[stopped: reached max_turns={max_turns}]"
                self.session.append({"type": "assistant_message", "content": msg})
                return msg
            messages = [{"role": "system", "content": self.system_prompt()}]
            messages += self.session.messages()
            try:
                reply = self.client.chat(
                    self.cfg.model, messages, tools=self.executor.schemas(),
                    stream_cb=self.ui_stream,
                    reasoning_effort=self.cfg.get("model_reasoning_effort", ""))
            except ModelError as e:
                err = f"[model error] {e}"
                self.event_cb({"type": "error", "message": str(e)})
                self.ui_notify(err)
                return err
            usage = reply.get("usage") or {}
            self.total_tokens += usage.get("total_tokens", 0) or 0

            if reply["tool_calls"]:
                self.session.append({"type": "tool_calls",
                                     "content": reply["content"],
                                     "tool_calls": reply["tool_calls"]})
                if reply["content"] and not self.ui_stream:
                    self.ui_notify(reply["content"])
                for tc in reply["tool_calls"]:
                    fn = tc.get("function") or {}
                    name = fn.get("name", "")
                    try:
                        args = json.loads(fn.get("arguments") or "{}")
                    except Exception:
                        args = {"input": fn.get("arguments", "")}
                    self.event_cb({"type": "tool.call", "name": name, "args": args})
                    result = self.executor.execute(name, args)
                    self.event_cb({"type": "tool.result", "name": name,
                                   "result": result[:2000]})
                    self.session.append({"type": "tool_result",
                                         "tool_call_id": tc.get("id", ""),
                                         "name": name, "content": result})
                # flush any images requested via view_image
                for img in self.executor.pending_images:
                    self.session.append({"type": "user_message", "content": [
                        {"type": "text", "text": "(image attached via view_image)"},
                        {"type": "image_url", "image_url": {"url": img}}]})
                self.executor.pending_images.clear()
                continue

            final = reply["content"] or ""
            self.session.append({"type": "assistant_message", "content": final})
            self.event_cb({"type": "turn.completed", "message": final,
                           "usage": usage})
            return final

    # ------------------------------------------------------------------
    def _history_chars(self) -> int:
        return sum(len(json.dumps(m, default=str)) for m in self.session.messages())

    def _maybe_compact(self):
        threshold = int(self.cfg.get("compact_threshold_chars", 300000))
        if threshold and self._history_chars() > threshold:
            self.ui_notify("(context large — auto-compacting…)")
            self.compact()

    def compact(self) -> str:
        messages = [{"role": "system", "content":
                     "Summarize this coding session so a fresh agent can continue: "
                     "goals, decisions, files changed, current state, open items. "
                     "Be dense and factual, max 800 words."}]
        messages += self.session.messages()
        try:
            reply = self.client.chat(self.cfg.model, messages)
        except ModelError as e:
            return f"compact failed: {e}"
        summary = reply["content"] or ""
        self.session.append({"type": "compact", "summary": summary})
        return summary
