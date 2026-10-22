"""Offline checks of the spike options builder (fake key, no network, nothing spawned)."""

from __future__ import annotations

from pathlib import Path

from research_agent.agents.permissions import DISALLOWED_BUILTINS
from research_agent.agents.spike_options import spike_options

FAKE = "sk-or-v1-test-FAKE"


def test_isolation_layers_and_env(tmp_path: Path) -> None:
    opts = spike_options(FAKE, tmp_path)
    assert opts.tools == ["Agent"]
    assert opts.disallowed_tools == DISALLOWED_BUILTINS
    assert opts.permission_mode == "default"
    assert opts.can_use_tool is not None
    assert opts.setting_sources == []
    assert Path(opts.cwd) == tmp_path / ".cache" / "agent-cwd"
    assert opts.env["ANTHROPIC_API_KEY"] == ""
    assert opts.env["ANTHROPIC_AUTH_TOKEN"] == FAKE
    assert Path(opts.env["CLAUDE_CONFIG_DIR"]) == tmp_path / ".cache" / "claude-config"
    assert opts.env["CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH"] == "1"


def test_negative_control_never_injects_real_key(tmp_path: Path) -> None:
    opts = spike_options(FAKE, tmp_path, auth_token="sk-or-v1-invalid-s1")
    assert opts.env["ANTHROPIC_AUTH_TOKEN"] == "sk-or-v1-invalid-s1"
    assert FAKE not in opts.env.values()


def test_extra_disallowed_appended(tmp_path: Path) -> None:
    opts = spike_options(FAKE, tmp_path, extra_disallowed=["ListMcpResourcesTool"])
    assert opts.disallowed_tools[-1] == "ListMcpResourcesTool"
    assert set(DISALLOWED_BUILTINS) <= set(opts.disallowed_tools)
