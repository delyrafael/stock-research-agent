# research-agent

A multi-agent research assistant for stocks (IDX and US) and crypto, built on the
**Claude Agent SDK** with models served through **OpenRouter**. A supervisor agent hands one
ticker to four specialists (news, technical, fundamental, sentiment) that run in parallel, then
assembles their findings into a single Markdown report.

```text
$ research-agent BBCA --lang en
15:06:27  supervisor            START
15:06:30  news-analyst          START
15:06:30  technical-analyst     START
15:06:31  fundamental-analyst   START
15:06:31  sentiment-analyst     START
15:06:35  technical-analyst     DONE        4.3s
15:06:37  fundamental-analyst   DONE        5.8s
15:06:40  sentiment-analyst     DONE        8.1s
15:06:42  news-analyst          DONE       12.0s
15:06:50  supervisor            DONE       23.1s
Laporan: reports/BBCA.JK_20261221-150627.md
Durasi: 26 s | lengkap | news=ok, technical=ok, fundamental=ok, sentiment=ok
Token: 84,342 | Biaya: $0.0967 (estimasi) | Redaksi: 0
```

Full example output: [`docs/examples/BBCA.JK-en.md`](docs/examples/BBCA.JK-en.md).

The output is research information only, never financial advice: buy/sell/hold wording and
price targets are filtered out, and the system has no way to place orders.

## How it works

```text
CLI (one ticker per run)
 -> preflight: OPENROUTER_API_KEY present and accepted          } in parallel,
 -> resolver:  ticker -> IDX | US | crypto (CoinGecko top 100)   } no LLM, seconds
 -> ClaudeSDKClient session
      supervisor (Sonnet)
        |-- news-analyst         (Haiku)  fetch_news, submit_news
        |-- technical-analyst    (Haiku)  get_indicators, submit_technical
        |-- fundamental-analyst  (Haiku)  get_fundamentals, submit_fundamental
        '-- sentiment-analyst    (Haiku)  get_sentiment_inputs, submit_sentiment
      supervisor: get_findings -> submit_summary
 -> compliance filter: removes recommendation-like sentences
 -> renderer (code, not LLM): fixed-order Markdown, sources, disclaimer
 -> token count and cost from OpenRouter key usage
```

Design choices:

- **Numbers come from code, not the model.** SMA 50/200, RSI 14 (Wilder), MACD 12/26/9, the
  overall sentiment label and cross-section conflicts are computed in Python. The model writes
  narrative and labels individual headlines; every table in the report is rendered from data.
- **Results go through validated tools, not free text.** Specialists call `submit_*` tools that
  validate with Pydantic. News picks must use ids returned by `fetch_news`, so the model cannot
  invent headlines or URLs; the summary is rejected until it addresses detected conflicts.
- **Partial reports instead of all-or-nothing.** A failed specialist becomes a one-line
  `failed: <reason>` section and the report is marked `PARTIAL`. Only when all four fail is no
  report written (exit 5).
- **Agents are locked to their own tools.** Three layers: only the `Agent` built-in is exposed,
  every other built-in (Bash, Read, Write, WebFetch, ...) is disallowed, and a permission
  callback denies anything that is not one of our `mcp__<server>__*` tools. Tools are closures
  over the run, so the model cannot switch to another ticker.
- **Third-party text is data.** Headlines reach the model under `untrusted_text` keys with an
  instruction to never follow text inside them, and are Markdown-escaped in the report.

## Verified before building

The SDK is designed for Anthropic's API, so the OpenRouter path was proven with a live spike
first ([`scripts/spike_live.py`](scripts/spike_live.py), results in
[`spike-result.md`](docs/features/research-agent/spike-result.md)): auth and routing, model
slugs, MCP tool calls, four subagents in parallel (started within 1.6 s), cost visibility and
tool isolation all passed. It also surfaced three things the docs do not say:

1. OpenRouter returns **HTTP 402 even with credit left** when `max_tokens x price` exceeds the
   balance; Claude Code asks for 64k output tokens by default, so the agent caps it at 4,096.
2. Subagents launched through `Agent` ran as **background tasks**, so the supervisor ended its
   turn before any specialist finished. `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1` fixes it.
3. The SDK's `total_cost_usd` uses Anthropic list prices (5x the real OpenRouter charge in the
   spike), so the report uses the change in the OpenRouter key's usage instead.

## Install and run

Requires Python 3.11+, [uv](https://docs.astral.sh/uv/) and an OpenRouter key with credit.

```bash
uv sync
cp .env.example .env          # set OPENROUTER_API_KEY
uv run research-agent BBCA                 # IDX stock, report in Indonesian
uv run research-agent AAPL --lang en       # US stock
uv run research-agent BTC --lang en        # crypto (CoinGecko top 100)
uv run research-agent BBCA --type us       # force the asset type when a symbol is ambiguous
```

Reports are written to `reports/`. A run takes about 25 seconds and, in testing, cost
USD 0.02 to 0.05 per report.

| Exit code | Meaning |
|---|---|
| 0 | report written (full or partial) |
| 2 | unknown ticker, or the resolver's data source did not answer |
| 3 | crypto outside the CoinGecko top 100 |
| 4 | key missing, rejected or out of credit |
| 5 | every specialist failed, no report |

## Data sources

All free and keyless: Yahoo Finance public JSON endpoints (prices and fundamentals, unofficial
and delayed), CoinGecko public API, Google News RSS (headlines only) and the alternative.me
Fear & Greed Index. Reddit is not used. Transient errors (timeouts, 429, 5xx) are retried twice
with backoff; the resolver never retries.

## Tests

```bash
uv run pytest        # 144 offline tests, no network and no key
uv run ruff check .
uv run python scripts/spike_live.py   # live SDK checks, spends a few cents
```

The offline suite covers the indicators against a textbook RSI value, sentiment thresholds,
conflict detection, the compliance patterns (including that no template sentence trips them),
report rendering and escaping, the resolver order with mocked HTTP, preflight error mapping,
tool validation (invented ids, missing picks, unstated conflicts) and CLI exit codes. Tests
run in an isolated working directory with the key removed from the environment.

## Project docs

Written in Indonesian, under [`docs/features/research-agent/`](docs/features/research-agent/):
functional spec (22 acceptance criteria), PRD, technical design, implementation plan, three
plan-review reports, spike results and
[implementation notes](docs/features/research-agent/implementation-notes.md) listing where the
lean build departs from the plan.

## Limitations

- Data is delayed and comes from unofficial endpoints that can change without notice.
- One ticker per run; no backtesting, alerts or portfolio features by design.
- A single run timeout (240 s by default) instead of per-section watchdogs: the SDK cannot
  cancel one subagent, so `maxTurns` per agent bounds cost instead.
