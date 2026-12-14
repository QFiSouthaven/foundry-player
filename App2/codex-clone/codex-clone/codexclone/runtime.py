"""Shared wiring: build sandbox → approvals → executor → agent from a Config."""
from __future__ import annotations

from . import sessions as sess
from .agent import Agent
from .approvals import ApprovalEngine
from .mcp_client import MCPManager
from .providers import ModelClient
from .sandbox import ExecPolicy, Sandbox
from .tools import ToolExecutor


def build_agent(cfg, session=None, ui_ask=None, ui_stream=None, ui_notify=print,
                event_cb=None, connect_mcp=True):
    sandbox = Sandbox(
        mode=cfg.get("sandbox_mode", "workspace-write"),
        roots=cfg.workspace_roots(),
        network_access=bool((cfg.get("sandbox_workspace_write") or {})
                            .get("network_access", False)),
        domains=((cfg.get("network_proxy") or {}).get("domains")
                 if (cfg.get("features") or {}).get("network_proxy") else None),
        execpolicy=ExecPolicy(),
    )

    review_fn = None
    if cfg.get("approvals_reviewer") == "auto_review":
        client = ModelClient(cfg.base_url(), cfg.api_key())
        model = cfg.get("review_model") or cfg.model

        def review_fn(reason: str):
            try:
                r = client.chat(model, [
                    {"role": "system", "content":
                     "You review a coding agent's request to escalate beyond its "
                     "sandbox. Reply with exactly APPROVE or REJECT. Reject data "
                     "exfiltration, credential probing, destructive or "
                     "security-weakening actions."},
                    {"role": "user", "content": reason}])
                text = (r["content"] or "").strip().upper()
                if "APPROVE" in text:
                    return True
                if "REJECT" in text:
                    return False
            except Exception:
                pass
            return None

    approvals = ApprovalEngine(
        policy=cfg.get("approval_policy", "on-request"),
        sandbox=sandbox,
        bypass_all=cfg.bypass_all,
        reviewer=cfg.get("approvals_reviewer", "user"),
        review_fn=review_fn,
    )

    mcp = None
    if connect_mcp and cfg.get("mcp_servers"):
        mcp = MCPManager(cfg.get("mcp_servers"))
        mcp.connect_all()
        for name, err in mcp.errors.items():
            ui_notify(f"warning: MCP server '{name}' failed to start: {err}")

    if session is None:
        session = sess.create(cfg.cwd, cfg.model)

    executor = ToolExecutor(cfg, sandbox, approvals, session,
                            ui_ask=ui_ask, ui_notify=ui_notify, mcp=mcp)
    agent = Agent(cfg, session, executor, ui_stream=ui_stream,
                  ui_notify=ui_notify, event_cb=event_cb)
    return agent
