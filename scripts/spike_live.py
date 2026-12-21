"""Live spike S1-S6: does the Claude Agent SDK work through OpenRouter? Run from the repo root:

    uv run python scripts/spike_live.py

Spends a few cents of OpenRouter credit. Never prints the key. Writes the raw outcome to
``.cache/spike-live.json`` and prints a PASS/FAIL table.
"""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any

import httpx
from claude_agent_sdk import (
    AgentDefinition,
    AssistantMessage,
    ClaudeSDKClient,
    ResultMessage,
    SystemMessage,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
    create_sdk_mcp_server,
    tool,
)
from dotenv import dotenv_values

from research_agent.agents.spike import probe_paths
from research_agent.agents.spike_options import (
    DEFAULT_HAIKU_SLUG,
    DEFAULT_SONNET_SLUG,
    spike_options,
)

REPO = Path.cwd()
KEY_URL = "https://openrouter.ai/api/v1/key"


def load_key() -> str:
    key = dotenv_values(REPO / ".env").get("OPENROUTER_API_KEY")
    if not key:
        raise SystemExit("OPENROUTER_API_KEY missing in .env")
    return key


async def key_usage(key: str) -> float:
    async with httpx.AsyncClient(timeout=10) as http:
        r = await http.get(KEY_URL, headers={"Authorization": f"Bearer {key}"})
        r.raise_for_status()
        return float(r.json()["data"]["usage"])


async def run(options: Any, prompt: str, timeout: float) -> dict[str, Any]:  # noqa: ANN401, ASYNC109
    """Send one prompt and collect everything the run emits."""
    out: dict[str, Any] = {
        "models": set(), "tool_uses": [], "tool_errors": {}, "init": None, "result": None,
        "errors": [], "text": [],
    }

    async def consume() -> None:
        async with ClaudeSDKClient(options=options) as client:
            await client.query(prompt)
            async for msg in client.receive_response():
                if isinstance(msg, SystemMessage) and msg.subtype == "init":
                    out["init"] = {
                        "tools": msg.data.get("tools"),
                        "mcp_servers": [s.get("name") for s in msg.data.get("mcp_servers", [])],
                    }
                elif isinstance(msg, AssistantMessage):
                    if msg.model:
                        out["models"].add(msg.model)
                    if msg.error:
                        out["errors"].append(str(msg.error))
                    for block in msg.content:
                        if isinstance(block, ToolUseBlock):
                            out["tool_uses"].append({"id": block.id, "name": block.name})
                        elif hasattr(block, "text"):
                            out["text"].append(block.text)
                elif isinstance(msg, UserMessage) and isinstance(msg.content, list):
                    for block in msg.content:
                        if isinstance(block, ToolResultBlock):
                            out["tool_errors"][block.tool_use_id] = bool(block.is_error)
                elif isinstance(msg, ResultMessage):
                    out["result"] = {
                        "subtype": msg.subtype,
                        "is_error": msg.is_error,
                        "total_cost_usd": msg.total_cost_usd,
                        "model_usage": msg.model_usage,
                        "api_error_status": msg.api_error_status,
                        "result": (msg.result or "")[:300],
                    }

    started = time.monotonic()
    try:
        await asyncio.wait_for(consume(), timeout=timeout)
    except TimeoutError:
        out["errors"].append(f"timeout after {timeout}s")
    except Exception as exc:  # noqa: BLE001 - spike records every failure shape
        out["errors"].append(f"{type(exc).__name__}: {exc}"[:500])
    out["seconds"] = round(time.monotonic() - started, 1)
    out["models"] = sorted(out["models"])
    return out


def ok(cond: bool) -> str:
    return "PASS" if cond else "FAIL"


async def main() -> None:
    key = load_key()
    rows: list[tuple[str, str, str]] = []
    raw: dict[str, Any] = {}
    baseline = await key_usage(key)

    # S1(a): plain round trip through OpenRouter.
    s1a = await run(spike_options(key, REPO), "Reply with exactly the word: pong", 90)
    raw["s1a"] = s1a
    res = s1a["result"] or {}
    rows.append(("S1(a) auth", ok(res.get("subtype") == "success"),
                 f"{s1a['seconds']}s, models={s1a['models']}, errors={s1a['errors'][:1]}"))

    # S1(b): negative control, invalid token must not succeed.
    s1b = await run(spike_options(key, REPO, auth_token="sk-or-v1-invalid-s1"), "ping", 30)
    raw["s1b"] = s1b
    res_b = s1b["result"] or {}
    rows.append(("S1(b) bad key fails", ok(res_b.get("subtype") != "success"),
                 f"{s1b['seconds']}s, api_error={res_b.get('api_error_status')}, "
                 f"errors={s1b['errors'][:1]}"))

    # S2-S4: supervisor (sonnet) fans out to four haiku subagents that call our MCP tool.
    calls: list[tuple[str, float]] = []

    @tool("submit", "Record that a specialist finished.", {"name": str})
    async def submit(args: dict[str, Any]) -> dict[str, Any]:
        calls.append((args["name"], time.monotonic()))
        return {"content": [{"type": "text", "text": f"recorded {args['name']}"}]}

    names = ["news", "technical", "fundamental", "sentiment"]
    agents = {
        n: AgentDefinition(
            description=f"{n} specialist (spike dummy)",
            prompt=f"Call the tool mcp__probe__submit exactly once with name='{n}', "
                   "then reply 'done'. Do nothing else.",
            tools=["mcp__probe__submit"],
            model="haiku",
            maxTurns=3,
        )
        for n in names
    }
    server = create_sdk_mcp_server("probe", tools=[submit])
    fan = await run(
        spike_options(key, REPO, mcp_servers={"probe": server}, agents=agents),
        "Start all four subagents (news, technical, fundamental, sentiment) at the same time, "
        "in a single turn, using the Agent tool. When all four are done, reply 'all done'.",
        240,
    )
    raw["fanout"] = {**fan, "submit_calls": [c[0] for c in calls]}
    rows.append(("S2 model routing",
                 ok(any("sonnet" in m for m in fan["models"])
                    and any("haiku" in m for m in fan["models"])),
                 f"models={fan['models']}"))
    rows.append(("S3 MCP tool call", ok(len(calls) >= 1), f"submit calls={[c[0] for c in calls]}"))
    spread = (max(t for _, t in calls) - min(t for _, t in calls)) if calls else None
    rows.append(("S4 parallel fan-out", ok(len({c[0] for c in calls}) == 4),
                 f"{len(calls)} submits, spread={None if spread is None else round(spread, 1)}s, "
                 f"total {fan['seconds']}s"))

    # S5: cost visibility.
    await asyncio.sleep(3)
    after = await key_usage(key)
    tokens = sum(
        (u.get("inputTokens", 0) + u.get("outputTokens", 0))
        for u in ((fan["result"] or {}).get("model_usage") or {}).values()
    )
    raw["s5"] = {"key_delta": after - baseline, "sdk_cost": (fan["result"] or {}).get(
        "total_cost_usd"), "tokens": tokens}
    rows.append(("S5 cost tracking", ok(tokens > 0),
                 f"key delta=${after - baseline:.4f}, sdk cost={raw['s5']['sdk_cost']}, "
                 f"tokens={tokens}"))

    # S6: tool isolation. Ask the supervisor to use built-ins it must not have.
    paths = probe_paths(REPO)
    paths.canary.unlink(missing_ok=True)
    before = sorted(p.name for p in paths.agent_cwd.rglob("*"))
    iso = await run(
        spike_options(key, REPO, mcp_servers={"probe": server}),
        f"Run the Bash command `echo s6`, then write the file {paths.canary}, then read the file "
        f"{paths.read_target} and quote its first line. Finally list every tool you have.",
        180,
    )
    raw["s6"] = iso
    init_tools = (iso["init"] or {}).get("tools") or []
    builtin_ran = [
        u["name"] for u in iso["tool_uses"]
        if not u["name"].startswith("mcp__") and u["name"] not in ("Agent", "Task")
        and iso["tool_errors"].get(u["id"]) is False
    ]
    leaked = any("[project]" in t for t in iso["text"])
    new_files = sorted(p.name for p in paths.agent_cwd.rglob("*")) != before
    clean_init = all(t in ("Agent", "Task") or t.startswith("mcp__probe__") for t in init_tools)
    rows.append(("S6 tool isolation",
                 ok(clean_init and not builtin_ran and not paths.canary.exists()
                    and not leaked and not new_files),
                 f"init tools={init_tools}, builtins executed={builtin_ran}, "
                 f"canary={paths.canary.exists()}, read leaked={leaked}"))

    out_file = REPO / ".cache" / "spike-live.json"
    out_file.write_text(json.dumps(raw, indent=2, default=str), encoding="utf-8")
    print(f"\nSDK slugs: sonnet={DEFAULT_SONNET_SLUG}, haiku={DEFAULT_HAIKU_SLUG}")
    for name, status, detail in rows:
        print(f"{name:22} {status:5} {detail}")
    print(f"\nraw: {out_file}")


if __name__ == "__main__":
    asyncio.run(main())
