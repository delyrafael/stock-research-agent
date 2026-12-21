"""Spike-equivalent of the production options (design 5.4 butir 1, plan T0)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from research_agent.agents.permissions import DISALLOWED_BUILTINS, make_deny_unlisted
from research_agent.agents.spike import probe_paths

OPENROUTER_ANTHROPIC_BASE_URL = "https://openrouter.ai/api"
DEFAULT_SONNET_SLUG = "anthropic/claude-sonnet-5.5"
DEFAULT_HAIKU_SLUG = "anthropic/claude-haiku-5.5"


def spike_options(
    api_key: str,
    repo: Path,
    *,
    auth_token: str | None = None,
    extra_disallowed: Sequence[str] = (),
    mcp_servers: dict[str, Any] | None = None,
    agents: dict[str, Any] | None = None,
    hooks: dict[str, Any] | None = None,
    base_url: str = OPENROUTER_ANTHROPIC_BASE_URL,
    sonnet_slug: str = DEFAULT_SONNET_SLUG,
    haiku_slug: str = DEFAULT_HAIKU_SLUG,
    max_turns: int = 12,
) -> Any:  # noqa: ANN401  (ClaudeAgentOptions; imported lazily to keep import cost low)
    """``auth_token`` overrides the token for the S1(b) negative control; the real key is then
    never injected anywhere. ``build_options`` (T15) is re-validated live in T18.
    """
    from claude_agent_sdk import ClaudeAgentOptions

    paths = probe_paths(repo)
    config_dir = repo.resolve() / ".cache" / "claude-config"
    paths.agent_cwd.mkdir(parents=True, exist_ok=True)
    config_dir.mkdir(parents=True, exist_ok=True)
    env = {
        "ANTHROPIC_BASE_URL": base_url,
        "ANTHROPIC_AUTH_TOKEN": auth_token if auth_token is not None else api_key,
        "ANTHROPIC_API_KEY": "",
        "ANTHROPIC_DEFAULT_SONNET_MODEL": sonnet_slug,
        "ANTHROPIC_DEFAULT_HAIKU_MODEL": haiku_slug,
        "CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH": "1",
        "CLAUDE_AGENT_SDK_DISABLE_BUILTIN_AGENTS": "1",
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        "CLAUDE_CONFIG_DIR": str(config_dir),
        # OpenRouter rejects a request whose worst-case cost (max_tokens x price) exceeds the
        # account balance (HTTP 402). Claude Code asks for 64k output tokens by default;
        # a research report never needs that, so cap it.
        "CLAUDE_CODE_MAX_OUTPUT_TOKENS": "4096",
    }
    return ClaudeAgentOptions(
        model="sonnet",
        tools=["Agent"],
        disallowed_tools=[*DISALLOWED_BUILTINS, *extra_disallowed],
        permission_mode="default",
        can_use_tool=make_deny_unlisted(extra_servers=frozenset({"probe"})),
        setting_sources=[],
        cwd=str(paths.agent_cwd),
        env=env,
        max_turns=max_turns,
        mcp_servers=mcp_servers or {},
        agents=agents,
        hooks=hooks,
    )
