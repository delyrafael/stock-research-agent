"""Tool isolation for agents (design 5.4 butir 1).

Layer 2 (``DISALLOWED_BUILTINS``) and layer 3 (``deny_unlisted``). Layer 1 is
``tools=["Agent"]`` in the options builders. The list may only be extended by the
single add-and-rerun iteration of design 2.3.2.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from claude_agent_sdk import (
    PermissionResult,
    PermissionResultAllow,
    PermissionResultDeny,
    ToolPermissionContext,
)

ALLOWED_TOOL_NAMES: frozenset[str] = frozenset({"Agent", "Task"})
OUR_MCP_SERVERS: frozenset[str] = frozenset(
    {"news", "technical", "fundamental", "sentiment", "supervisor"}
)
DENY_MESSAGE = "tool tidak diizinkan"

DISALLOWED_BUILTINS: list[str] = [
    "Bash", "BashOutput", "KillShell", "Read", "Write", "Edit", "MultiEdit",
    "NotebookEdit", "Glob", "Grep", "WebFetch", "WebSearch", "TodoWrite",
    "ExitPlanMode", "SlashCommand", "Skill",
]  # fmt: skip

PermissionCallback = Callable[
    [str, dict[str, Any], ToolPermissionContext], Awaitable[PermissionResult]
]


@dataclass
class DenialLog:
    """Records the names of denied tool attempts (surfaced as debug events)."""

    names: list[str] = field(default_factory=list)


def is_allowed(name: str, servers: frozenset[str] = OUR_MCP_SERVERS) -> bool:
    if name in ALLOWED_TOOL_NAMES:
        return True
    parts = name.split("__", 2)
    return len(parts) == 3 and parts[0] == "mcp" and parts[1] in servers and bool(parts[2])


def make_deny_unlisted(
    *, extra_servers: frozenset[str] = frozenset(), log: DenialLog | None = None
) -> PermissionCallback:
    servers = OUR_MCP_SERVERS | extra_servers

    async def callback(
        tool_name: str, tool_input: dict[str, Any], context: ToolPermissionContext
    ) -> PermissionResult:
        if is_allowed(tool_name, servers):
            return PermissionResultAllow()
        if log is not None:
            log.names.append(tool_name)
        return PermissionResultDeny(message=DENY_MESSAGE, interrupt=False)

    return callback


deny_unlisted: PermissionCallback = make_deny_unlisted()
