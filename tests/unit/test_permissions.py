import pytest
from claude_agent_sdk import PermissionResultAllow, PermissionResultDeny

from research_agent.agents.permissions import (
    ALLOWED_TOOL_NAMES,
    DISALLOWED_BUILTINS,
    DenialLog,
    deny_unlisted,
    make_deny_unlisted,
)

DESIGN_BUILTINS = [
    "Bash", "BashOutput", "KillShell", "Read", "Write", "Edit", "MultiEdit",
    "NotebookEdit", "Glob", "Grep", "WebFetch", "WebSearch", "TodoWrite",
    "ExitPlanMode", "SlashCommand", "Skill",
]  # fmt: skip


@pytest.mark.parametrize("name", ["Bash", "WebFetch", "Read", "Write", "mcp__lain__x"])
async def test_denies_unlisted(name: str) -> None:
    result = await deny_unlisted(name, {}, None)  # type: ignore[arg-type]
    assert isinstance(result, PermissionResultDeny)
    assert result.interrupt is False
    assert result.message == "tool tidak diizinkan"


@pytest.mark.parametrize("name", ["Agent", "Task", "mcp__news__fetch_news"])
async def test_allows_listed(name: str) -> None:
    result = await deny_unlisted(name, {"a": 1}, None)  # type: ignore[arg-type]
    assert isinstance(result, PermissionResultAllow)


async def test_probe_server_only_allowed_by_spike_variant() -> None:
    assert isinstance(
        await deny_unlisted("mcp__probe__echo", {}, None),  # type: ignore[arg-type]
        PermissionResultDeny,
    )
    spike_cb = make_deny_unlisted(extra_servers=frozenset({"probe"}))
    assert isinstance(
        await spike_cb("mcp__probe__echo", {}, None),  # type: ignore[arg-type]
        PermissionResultAllow,
    )


async def test_denials_are_logged() -> None:
    log = DenialLog()
    cb = make_deny_unlisted(log=log)
    await cb("Bash", {"command": "echo s6"}, None)  # type: ignore[arg-type]
    await cb("Agent", {}, None)  # type: ignore[arg-type]
    assert log.names == ["Bash"]


def test_disallowed_builtins_contains_all_design_names() -> None:
    assert set(DESIGN_BUILTINS) <= set(DISALLOWED_BUILTINS)


def test_allowed_tool_names_core() -> None:
    assert {"Agent", "Task"} <= set(ALLOWED_TOOL_NAMES)
