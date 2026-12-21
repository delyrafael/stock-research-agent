# research-agent

A multi-agent research assistant for stocks (IDX and US) and crypto, built on the
**Claude Agent SDK** with models served through **OpenRouter**. A supervisor agent hands one
ticker to four specialists (news, technical, fundamental, sentiment) running in parallel and
assembles their findings into a single Markdown report.

> **Status: design complete, verification spike in progress.** The research CLI itself is not
> built yet. What exists today is the design, the plan, the tool-isolation layer and the
> offline decision logic for the spike that has to pass before implementation starts.
> See [What is in the repo now](#what-is-in-the-repo-now).

The output is research information only, never financial advice: the design forbids buy,
sell or hold recommendations and price targets, and the system has no way to place orders.

## Planned architecture

```text
CLI  (one ticker per run)
 -> fail-fast phase, no LLM, exits within 10 s
      preflight: OPENROUTER_API_KEY present and accepted
      resolver:  ticker -> IDX | US | crypto (top 100)
 -> orchestrator: one ClaudeSDKClient session
      supervisor (Sonnet)
        |-- news-analyst         (Haiku)
        |-- technical-analyst    (Haiku)    run in parallel as SDK subagents
        |-- fundamental-analyst  (Haiku)
        '-- sentiment-analyst    (Haiku)
      each specialist calls only its own in-process MCP tools:
        fetch/compute data -> RunStore  (numbers + sources, deterministic)
        submit_<section>   -> RunStore  (narrative, validated with Pydantic)
 -> compliance filter: strips advice wording before rendering
 -> renderer (code, not LLM): fixed-order Markdown with sources and disclaimer
 -> token and cost summary from OpenRouter usage data
```

Design choices worth noting:

- **Numbers come from code, not the model.** SMA 50/200, RSI 14 and MACD are computed from
  price data; the LLM only writes the narrative around them. Missing metrics are written as
  "not available" instead of being guessed.
- **Results are collected through tools, not parsed from free text.** Specialists call
  `submit_*` tools that store Pydantic objects, so the report, partial-run status and numbers
  do not depend on the model following an output format.
- **Partial reports instead of all-or-nothing.** If one specialist fails or times out, the
  report is still written, marked `PARTIAL`, with the failure reason in that section.
- **Agents are locked to our own tools.** Three layers: only the `Agent` tool is exposed,
  built-in tools (Bash, Read, Write, WebFetch, ...) are disallowed, and a permission callback
  denies anything not on the allow list.

## Why there is a spike first

The Claude Agent SDK is designed for Anthropic's API, while this project reaches models
through OpenRouter. Before writing the agent, spike T0 has to prove, against the live API:

| Check | Question |
|---|---|
| S1 | Does the SDK authenticate and route through OpenRouter without an Anthropic key, and does an invalid key fail within 30 s? |
| S2 | Do the supervisor and subagents run on the intended model slugs? |
| S3 | Can a subagent call our in-process MCP tool with the right arguments? |
| S4 | Do four subagents start in parallel from a single supervisor turn? |
| S5 | Are token counts and cost reported, by the SDK or by OpenRouter's key usage? |
| S6 | Does tool isolation hold: no built-in tool (Bash, Write, WebFetch, Read) can run? |
| S7 | Can a run be interrupted, capped with `maxTurns` and cancelled cleanly? (non-blocking) |

The go/no-go rules for each check are written down in the design before the spike runs, and
the fallbacks are fixed in advance (Anthropic models via OpenRouter, a hand-built orchestrator
on an OpenAI-compatible client, or a direct Anthropic key).

## What is in the repo now

| Path | Contents |
|---|---|
| [`docs/features/research-agent/`](docs/features/research-agent/) | Functional spec (22 acceptance criteria), PRD, technical design, implementation plan (tasks T0-T19), three plan-review reports and the spike result log |
| `src/research_agent/agents/permissions.py` | Tool-isolation layers 2 and 3: disallowed built-ins and the deny-unlisted permission callback |
| `src/research_agent/agents/spike.py` | Offline decision logic for the spike: S1 result classification, S6 unexpected-tool rule, preflight classification, usage polling, probe paths |
| `src/research_agent/agents/spike_options.py` | SDK option builders used by the spike |
| `scripts/spike_openrouter.py` | Prerequisite checks (environment, key, OpenRouter key probe, SDK import). Refuses to report live checks as passed until they have actually run, and never prints the key |
| `tests/unit/` | 48 offline unit tests for the code above |

The docs are written in Indonesian.

## Running what exists

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest                                   # offline unit tests, no key needed

cp .env.example .env                            # then set OPENROUTER_API_KEY
uv run python scripts/spike_openrouter.py --check 0
```

## Planned scope

In scope: one ticker per run, IDX stocks (`BBCA` or `BBCA.JK`), US stocks and the top 100
CoinGecko coins; reports in Indonesian (default) or English; free or keyless data sources only.

Out of scope: trade execution or broker connections, buy/sell signals, backtesting, real-time
alerts, web UI, multi-user access.
