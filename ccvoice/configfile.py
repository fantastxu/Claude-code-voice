"""Read config.toml, then apply the user's own config.local.toml on top of it.

config.toml is tracked in git and holds the shared defaults. config.local.toml is git-ignored and holds
personal settings, so `git pull` never conflicts with them. Only the keys present in the local file change;
tables are merged key by key.

Standard library only: hook.py imports this module directly.
"""
from __future__ import annotations

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.toml"
LOCAL_PATH = ROOT / "config.local.toml"


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def _read(path: Path) -> dict:
    return tomllib.loads(path.read_text("utf-8")) if path.exists() else {}


def read(path: Path | None = None) -> dict:
    """The merged settings. An explicit path (--config) is used on its own, without config.local.toml."""
    if path is not None:
        return _read(path)
    return _merge(_read(CONFIG_PATH), _read(LOCAL_PATH))
