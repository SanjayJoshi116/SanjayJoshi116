"""Shared helpers for the renderer tests: the fixture config, a replay client, a fixed clock."""
import copy
import sys
from datetime import datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import render_profile as rp  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"
API = FIXTURES / "api"
CONFIG = FIXTURES / "profile.yml"
NOW = datetime(2026, 12, 9, 10, 0, tzinfo=rp.IST)
NOW_ISO = "2026-12-09T10:00"
# Private card #1's repo as the fixtures resolve repo_id 101.
OWNER_NAME = "fixture-owner/habit-svc"
BARE_NAME = "habit-svc"

_cfg = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))


def config():
    """A fresh deep copy of the fixture config, safe to modify."""
    return copy.deepcopy(_cfg)


def render(cfg, site=True, history=None, now=NOW):
    """render_all() against the fixtures: returns (out, data) or raises RenderError.
    `history` is the ledger file to read (default: none, so a first run)."""
    return rp.render_all(cfg, rp.ReplayGitHub(API), now, site, history=history or FIXTURES / "no-history.yml")
