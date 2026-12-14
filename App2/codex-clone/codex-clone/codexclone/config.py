"""Configuration: ~/.codexclone/config.toml + profiles + -c overrides + auth store."""
from __future__ import annotations

import json
import os
import copy
from pathlib import Path

from . import minitoml

APP_DIR_NAME = ".codexclone"

BUILTIN_PROVIDERS = {
    "openai": {"name": "OpenAI", "base_url": "https://api.openai.com/v1", "env_key": "OPENAI_API_KEY"},
    "openrouter": {"name": "OpenRouter", "base_url": "https://openrouter.ai/api/v1", "env_key": "OPENROUTER_API_KEY"},
    "ollama": {"name": "Ollama (local, free)", "base_url": "http://localhost:11434/v1", "env_key": ""},
    "lmstudio": {"name": "LM Studio (local, free)", "base_url": "http://localhost:1234/v1", "env_key": ""},
    "mock": {"name": "Mock (testing)", "base_url": "http://127.0.0.1:8377/v1", "env_key": ""},
}

DEFAULTS = {
    "model": "gpt-5.5",
    "model_provider": "openai",
    "model_reasoning_effort": "",
    "review_model": "",
    "approval_policy": "on-request",   # untrusted | on-request | on-failure | never
    "sandbox_mode": "workspace-write",  # read-only | workspace-write | danger-full-access
    "approvals_reviewer": "user",       # user | auto_review
    "web_search": "cached",             # cached | live | disabled
    "max_turns": 40,
    "compact_threshold_chars": 300000,
    "shell_timeout_ms": 60000,
    "features": {"unified_exec": False, "shell_snapshot": False, "network_proxy": False},
    "sandbox_workspace_write": {"network_access": False},
    "network_proxy": {"domains": {}},
    "tui": {"color": True},
    "model_providers": {},
    "mcp_servers": {},
    "profiles": {},
    "agents": {},
}


def home() -> Path:
    return Path(os.environ.get("CODEXCLONE_HOME", str(Path.home() / APP_DIR_NAME)))


def config_path() -> Path:
    return home() / "config.toml"


def _deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _set_dotted(cfg: dict, dotted: str, raw_value: str):
    val = minitoml._parse_value(raw_value)
    node = cfg
    parts = dotted.split(".")
    for p in parts[:-1]:
        nxt = node.get(p)
        if not isinstance(nxt, dict):
            nxt = {}
            node[p] = nxt
        node = nxt
    node[parts[-1]] = val


class Config:
    def __init__(self, data: dict):
        self.data = data
        self.cwd = Path.cwd()
        self.add_dirs: list[Path] = []
        self.images: list[str] = []
        self.bypass_all = False  # --yolo

    def __getattr__(self, item):
        try:
            return self.data[item]
        except KeyError:
            raise AttributeError(item)

    def get(self, key, default=None):
        return self.data.get(key, default)

    # ---- provider / auth -------------------------------------------------
    def provider(self) -> dict:
        provs = dict(BUILTIN_PROVIDERS)
        for k, v in (self.data.get("model_providers") or {}).items():
            base = dict(provs.get(k, {}))
            base.update(v)
            provs[k] = base
        name = self.data.get("model_provider", "openai")
        p = provs.get(name)
        if not p:
            raise SystemExit(f"error: unknown model_provider '{name}'. Known: {', '.join(sorted(provs))}")
        return p

    def api_key(self) -> str:
        p = self.provider()
        env_key = p.get("env_key") or ""
        if env_key and os.environ.get(env_key):
            return os.environ[env_key]
        if p.get("api_key"):
            return str(p["api_key"])
        auth = load_auth()
        if env_key and auth.get(env_key):
            return auth[env_key]
        return ""

    def base_url(self) -> str:
        return (self.provider().get("base_url") or "").rstrip("/")

    # ---- workspace -------------------------------------------------------
    def workspace_roots(self) -> list[Path]:
        import tempfile
        roots = [self.cwd.resolve()] + [d.resolve() for d in self.add_dirs]
        roots.append(Path(tempfile.gettempdir()).resolve())
        return roots


def load(profile: str = "", overrides: list[str] | None = None) -> Config:
    data = copy.deepcopy(DEFAULTS)
    cp = config_path()
    if cp.exists():
        try:
            data = _deep_merge(data, minitoml.loads(cp.read_text(encoding="utf-8")))
        except Exception as e:
            print(f"warning: failed to parse {cp}: {e}")
    if profile:
        prof = (data.get("profiles") or {}).get(profile)
        if prof is None:
            raise SystemExit(f"error: profile '{profile}' not found in config.toml")
        data = _deep_merge(data, prof)
    for ov in overrides or []:
        if "=" not in ov:
            raise SystemExit(f"error: -c expects key=value, got '{ov}'")
        k, v = ov.split("=", 1)
        _set_dotted(data, k.strip(), v.strip())
    return Config(data)


# ---- persistence helpers -------------------------------------------------

def save_config_patch(patch: dict):
    """Merge a patch into config.toml on disk (used by features/mcp/theme)."""
    cp = config_path()
    cp.parent.mkdir(parents=True, exist_ok=True)
    existing = {}
    if cp.exists():
        try:
            existing = minitoml.loads(cp.read_text(encoding="utf-8"))
        except Exception:
            existing = {}
    merged = _deep_merge(existing, patch)
    cp.write_text(minitoml.dumps(merged), encoding="utf-8")


def delete_config_key(table: str, key: str):
    cp = config_path()
    if not cp.exists():
        return
    data = minitoml.loads(cp.read_text(encoding="utf-8"))
    node = data
    parts = table.split(".") if table else []
    for p in parts:
        node = node.get(p) or {}
    if isinstance(node, dict) and key in node:
        del node[key]
        cp.write_text(minitoml.dumps(data), encoding="utf-8")


def auth_path() -> Path:
    return home() / "auth.json"


def load_auth() -> dict:
    try:
        return json.loads(auth_path().read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_auth(auth: dict):
    p = auth_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(auth, indent=2), encoding="utf-8")
    try:
        os.chmod(p, 0o600)
    except Exception:
        pass
