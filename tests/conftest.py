"""Offline test isolation: no real key, no repo .env, reports and cache under tmp_path."""

from __future__ import annotations

import os

import pytest

ISOLATED_VARS = [
    "OPENROUTER_API_KEY", "OPENROUTER_BASE_URL", "SUPERVISOR_MODEL", "SPECIALIST_MODEL",
    "COINGECKO_DEMO_API_KEY", "REPORTS_DIR", "RUN_TIMEOUT_S", "RESEARCH_AGENT_DEBUG",
]


@pytest.fixture(autouse=True)
def isolate(request, monkeypatch, tmp_path):
    if request.node.get_closest_marker("live"):
        yield
        return
    for name in ISOLATED_VARS + [k for k in os.environ if k.startswith("ANTHROPIC_")]:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)  # the repo .env (with the real key) is never read
    yield
