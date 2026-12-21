"""Command line: research-agent TICKER [--type idx|us|crypto] [--lang id|en] [--quiet]
[--out DIR].

Exit codes: 0 report written (full or partial), 2 unknown ticker, 3 crypto outside the
top 100, 4 key/credit/config problem, 5 every specialist failed, 1 unexpected error.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from datetime import datetime
from pathlib import Path

from research_agent.config import Settings
from research_agent.errors import AllSpecialistsFailed, ResearchAgentError
from research_agent.models import Lang, RunReport, UsageReport
from research_agent.store import EventLog, RunStore

COST_WAIT_S = 4.0


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="research-agent",
        description="Multi-agent stock and crypto research report (not financial advice).",
    )
    p.add_argument("ticker", help="e.g. BBCA, BBCA.JK, AAPL, BTC")
    p.add_argument("--type", choices=["idx", "us", "crypto"], dest="asset_type")
    p.add_argument("--lang", choices=["id", "en"], default="id")
    p.add_argument("--out", type=Path, default=None, help="report folder (default: reports/)")
    p.add_argument("--quiet", action="store_true", help="do not print agent steps")
    return p.parse_args(argv)


def estimate_cost(usage: UsageReport, settings: Settings) -> float | None:
    total = 0.0
    for model, tok in usage.per_model.items():
        price = settings.prices.get(model)
        if price is None:
            return None
        inp, out = price
        total += ((tok.input_tokens + tok.cache_write_tokens * 1.25 +
                   tok.cache_read_tokens * 0.1) * inp + tok.output_tokens * out) / 1e6
    return total


async def _run(args: argparse.Namespace, settings: Settings) -> int:
    import httpx  # noqa: F401  (imported here to keep `--help` fast)

    from research_agent import preflight, resolver
    from research_agent.analysis.compliance import redact_report
    from research_agent.data.coingecko import CoinGecko
    from research_agent.data.http import make_client
    from research_agent.data.yahoo import YahooSession
    from research_agent.report import render

    lang: Lang = args.lang
    key = settings.key()  # exit 4 at once when missing
    events = EventLog(quiet=args.quiet)
    async with make_client() as http:
        coingecko = CoinGecko(http, settings.cache_dir, settings.coingecko_demo_api_key)
        # preflight and resolver run together; a config problem wins over a ticker problem
        pre = asyncio.create_task(preflight.probe_key(http, settings.openrouter_base_url, key))
        res = asyncio.create_task(resolver.resolve(args.ticker, http, coingecko,
                                                   args.asset_type))
        try:
            baseline = await pre
        except ResearchAgentError:
            res.cancel()
            raise
        asset = await res
        if asset.ambiguity_note:
            events.emit("resolver", "NOTE", detail=asset.ambiguity_note)

        from research_agent.agents.orchestrator import run_agents
        from research_agent.agents.tools import ToolDeps

        store = RunStore(asset, events)
        deps = ToolDeps(store=store, http=http, coingecko=coingecko,
                        yahoo=YahooSession(http), lang=lang)
        started = datetime.now().astimezone()
        outcome = await run_agents(settings, deps, settings.cache_dir, lang)

        if all(s.status == "failed" for s in store.sections.values()):
            raise AllSpecialistsFailed(
                "semua spesialis gagal; laporan tidak dibuat: " + "; ".join(
                    f"{n}: {s.failure_reason}" for n, s in store.sections.items()))

        usage = UsageReport(per_model=outcome.per_model)
        after = None
        for _ in range(2):  # OpenRouter usage can lag a few seconds behind the run
            await asyncio.sleep(COST_WAIT_S)
            after = await preflight.key_usage(http, settings.openrouter_base_url, key)
            if after is not None and after > baseline:
                break
        if after is not None and after > baseline:
            usage.cost_usd, usage.cost_basis = after - baseline, "openrouter"
        else:
            est = estimate_cost(usage, settings)
            if est is not None:
                usage.cost_usd, usage.cost_basis = est, "estimate"

    report = RunReport(
        asset=asset, lang=lang, generated_at=started, sections=store.sections,
        summary=store.summary, sources=list(store.sources.values()), usage=usage,
        models={"sonnet": settings.supervisor_model, "haiku": settings.specialist_model},
    )
    report = redact_report(render.finalize(report))
    path = render.write(report, render.render(report), args.out or settings.reports_dir,
                        started)
    _print_summary(report, path, (datetime.now().astimezone() - started).total_seconds())
    return 0


def _print_summary(report: RunReport, path: Path, seconds: float) -> None:
    u = report.usage
    statuses = ", ".join(f"{n}={s.status}" for n, s in report.sections.items())
    cost = "tidak diketahui" if u.cost_usd is None else (
        f"${u.cost_usd:.4f}" + (" (estimasi)" if u.cost_basis == "estimate" else
                                " (OpenRouter)"))
    print(f"Laporan: {path}")
    print(f"Durasi: {seconds:.0f} s | {'PARSIAL' if report.is_partial else 'lengkap'} | "
          f"{statuses}")
    print(f"Token: {u.total_tokens:,} | Biaya: {cost} | Redaksi: {len(report.redactions)}")


def run(argv: list[str]) -> int:
    args = parse_args(argv)
    settings = Settings.load()
    try:
        return asyncio.run(_run(args, settings))
    except ResearchAgentError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return exc.exit_code
    except KeyboardInterrupt:
        print("dibatalkan", file=sys.stderr)
        return 130
    except Exception as exc:  # noqa: BLE001
        if os.environ.get("RESEARCH_AGENT_DEBUG") == "1":
            raise
        print(f"error tak terduga: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
