"""Runs the supervisor and four specialists through the Claude Agent SDK (design 5.4).

Tool isolation has three layers, proven by spike S6: only the ``Agent`` built-in is exposed,
every other built-in is disallowed, and a permission callback denies anything that is not
``Agent``/``Task`` or one of our own ``mcp__<server>__*`` tools.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from research_agent.agents import prompts
from research_agent.agents.permissions import DISALLOWED_BUILTINS, DenialLog, make_deny_unlisted
from research_agent.agents.tools import ToolDeps, build_servers
from research_agent.config import Settings
from research_agent.errors import ProviderAuthError
from research_agent.models import Lang, ModelTokens, SectionName
from research_agent.store import AGENT_NAMES, RunStore

AUTH_ERRORS = {"authentication_failed", "billing_error"}
AUTH_TEXT = re.compile(r"\b(401|402)\b|insufficient credits|payment required|invalid api key",
                       re.I)
SPECIALIST_TURNS = 6
SUPERVISOR_TURNS = 12

_AGENT_TO_SECTION: dict[str, SectionName] = {v: k for k, v in AGENT_NAMES.items()}


@dataclass
class RunOutcome:
    per_model: dict[str, ModelTokens] = field(default_factory=dict)
    sdk_cost_usd: float | None = None
    timed_out: bool = False
    denied_tools: list[str] = field(default_factory=list)


def build_options(settings: Settings, deps: ToolDeps, cache_dir: Path, lang: Lang,
                  hooks: dict[str, Any], denials: DenialLog) -> Any:  # noqa: ANN401
    from claude_agent_sdk import AgentDefinition, ClaudeAgentOptions

    agent_cwd = (cache_dir / "agent-cwd").resolve()
    config_dir = (cache_dir / "claude-config").resolve()
    agent_cwd.mkdir(parents=True, exist_ok=True)
    config_dir.mkdir(parents=True, exist_ok=True)
    specialist = {
        "news": (prompts.news_prompt, "Summarises the last 7 days of news about the asset.",
                 ("fetch_news", "submit_news")),
        "technical": (prompts.technical_prompt, "Describes SMA, RSI and MACD for the asset.",
                      ("get_indicators", "submit_technical")),
        "fundamental": (prompts.fundamental_prompt, "Describes the asset's fundamentals.",
                        ("get_fundamentals", "submit_fundamental")),
        "sentiment": (prompts.sentiment_prompt, "Labels market sentiment for the asset.",
                      ("get_sentiment_inputs", "submit_sentiment")),
    }
    agents = {
        AGENT_NAMES[name]: AgentDefinition(
            description=f"{desc} Call once per run.",
            prompt=make(lang),
            tools=[f"mcp__{name}__{t}" for t in tool_names],
            model="haiku",
            maxTurns=SPECIALIST_TURNS,
            background=False,
        )
        for name, (make, desc, tool_names) in specialist.items()
    }
    env = {
        "ANTHROPIC_BASE_URL": settings.openrouter_base_url,
        "ANTHROPIC_AUTH_TOKEN": settings.key(),
        "ANTHROPIC_API_KEY": "",
        "ANTHROPIC_DEFAULT_SONNET_MODEL": settings.supervisor_model,
        "ANTHROPIC_DEFAULT_HAIKU_MODEL": settings.specialist_model,
        "CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH": "1",
        "CLAUDE_AGENT_SDK_DISABLE_BUILTIN_AGENTS": "1",
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
        # Subagents must finish inside the supervisor's turn, not as background tasks,
        # or the supervisor ends its turn before any specialist has submitted.
        "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1",
        "CLAUDE_CONFIG_DIR": str(config_dir),
        "CLAUDE_CODE_MAX_OUTPUT_TOKENS": str(settings.max_output_tokens),
    }
    return ClaudeAgentOptions(
        system_prompt=prompts.supervisor_prompt(lang),
        model="sonnet",
        agents=agents,
        mcp_servers=build_servers(deps),
        tools=["Agent"],
        disallowed_tools=list(DISALLOWED_BUILTINS),
        permission_mode="default",
        can_use_tool=make_deny_unlisted(log=denials),
        setting_sources=[],
        cwd=str(agent_cwd),
        env=env,
        max_turns=SUPERVISOR_TURNS,
        hooks=hooks,
    )


def _hooks(store: RunStore) -> dict[str, Any]:
    from claude_agent_sdk import HookMatcher

    async def on_start(data: dict[str, Any], _id: str | None, _ctx: Any) -> dict[str, Any]:  # noqa: ANN401
        section = _AGENT_TO_SECTION.get(data.get("agent_type", ""))
        if section:
            store.start(section)
        return {}

    async def on_stop(data: dict[str, Any], _id: str | None, _ctx: Any) -> dict[str, Any]:  # noqa: ANN401
        section = _AGENT_TO_SECTION.get(data.get("agent_type", ""))
        if section and not store.is_final(section):
            reason = store.sections[section].failure_reason or "agent selesai tanpa hasil"
            store.finish(section, "failed", reason)
        return {}

    return {"SubagentStart": [HookMatcher(hooks=[on_start])],
            "SubagentStop": [HookMatcher(hooks=[on_stop])]}


def _trace_file(cache_dir: Path) -> Path | None:
    """RESEARCH_AGENT_DEBUG=1 writes every SDK message to .cache/last-run.jsonl."""
    if os.environ.get("RESEARCH_AGENT_DEBUG") != "1":
        return None
    path = cache_dir / "last-run.jsonl"
    path.write_text("", encoding="utf-8")
    return path


def _trace(path: Path, msg: Any) -> None:  # noqa: ANN401
    try:
        body = dataclasses.asdict(msg) if dataclasses.is_dataclass(msg) else {"repr": repr(msg)}
    except TypeError:
        body = {"repr": repr(msg)}
    line = json.dumps({"type": type(msg).__name__, **body}, default=str)
    with path.open("a", encoding="utf-8") as f:
        f.write(line[:4000] + "\n")


def _check_auth(error: str | None, text: str | None, status: int | None) -> None:
    if status in (401, 402) or (error in AUTH_ERRORS) or (text and AUTH_TEXT.search(text)):
        code = status or (402 if error == "billing_error" else 401)
        what = "kredit tidak cukup" if code == 402 else "ditolak"
        raise ProviderAuthError(
            f"OpenRouter menolak permintaan model (HTTP {code}: {what}) untuk "
            "OPENROUTER_API_KEY. Periksa saldo/limit di openrouter.ai"
        )


async def run_agents(settings: Settings, deps: ToolDeps, cache_dir: Path, lang: Lang
                     ) -> RunOutcome:
    from claude_agent_sdk import AssistantMessage, ClaudeSDKClient, ResultMessage

    store = deps.store
    outcome = RunOutcome()
    denials = DenialLog()
    options = build_options(settings, deps, cache_dir, lang, _hooks(store), denials)
    store.events.emit("supervisor", "START")

    trace = _trace_file(cache_dir)

    async def consume() -> None:
        async with ClaudeSDKClient(options=options) as client:
            await client.query(prompts.task_prompt(store.asset, lang))
            async for msg in client.receive_response():
                if trace:
                    _trace(trace, msg)
                if isinstance(msg, AssistantMessage) and msg.error:
                    text = " ".join(getattr(b, "text", "") for b in msg.content)
                    _check_auth(str(msg.error), text, None)
                elif isinstance(msg, ResultMessage):
                    if msg.is_error:
                        _check_auth(None, msg.result, msg.api_error_status)
                    outcome.sdk_cost_usd = msg.total_cost_usd
                    for model, u in (msg.model_usage or {}).items():
                        outcome.per_model[model] = ModelTokens(
                            input_tokens=u.get("inputTokens", 0),
                            output_tokens=u.get("outputTokens", 0),
                            cache_read_tokens=u.get("cacheReadInputTokens", 0),
                            cache_write_tokens=u.get("cacheCreationInputTokens", 0),
                        )

    started = asyncio.get_running_loop().time()
    try:
        await asyncio.wait_for(consume(), timeout=settings.run_timeout_s)
    except TimeoutError:
        outcome.timed_out = True
        store.fail_pending(f"timeout run {settings.run_timeout_s:.0f} s")
    store.fail_pending("tidak dijalankan supervisor")
    store.events.emit("supervisor", "DONE",
                      asyncio.get_running_loop().time() - started,
                      "timeout" if outcome.timed_out else None)
    outcome.denied_tools = denials.names
    return outcome
