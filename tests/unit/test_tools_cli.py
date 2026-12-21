"""Agent tools called directly (no model), settings and CLI exit codes."""

import io
import json
from pathlib import Path

import pytest

from research_agent import cli
from research_agent.agents import tools
from research_agent.config import Settings
from research_agent.errors import DataUnavailable
from research_agent.models import FearGreed
from research_agent.store import EventLog, RunStore
from tests.support import asset, news_item


def make_deps(kind="idx"):
    store = RunStore(asset(kind), EventLog(quiet=True))
    return tools.ToolDeps(store=store, http=None, coingecko=None, yahoo=None, lang="id")


def handler(tool_list, name):
    return next(t.handler for t in tool_list if t.name == name)


def text(result):
    return result["content"][0]["text"]


@pytest.fixture
def news_loaded(monkeypatch):
    async def fake_load(deps):
        deps.store.news_items = {i.id: i for i in (news_item(n) for n in range(4))}
        return list(deps.store.news_items.values())
    monkeypatch.setattr(tools, "load_news", fake_load)


async def test_submit_news_rejects_ids_not_from_fetch(news_loaded):
    deps = make_deps()
    t = tools.news_tools(deps)
    await handler(t, "fetch_news")({})
    out = await handler(t, "submit_news")(
        {"picks": [{"id": "invented"}], "narrative": "x", "tone": "neutral"})
    assert out["is_error"] and "unknown ids" in text(out)
    assert not deps.store.is_final("news")


async def test_submit_news_needs_three_picks_then_stores(news_loaded):
    deps = make_deps()
    t = tools.news_tools(deps)
    fetched = json.loads(text(await handler(t, "fetch_news")({"limit": 3})))
    assert fetched["count"] == 3 and "untrusted_text" in fetched["items"][0]
    two = {"picks": [{"id": "id0"}, {"id": "id1"}], "narrative": "x", "tone": "mixed"}
    assert (await handler(t, "submit_news")(two))["is_error"]
    three = {**two, "picks": [{"id": "id0"}, {"id": "id1"}, {"id": "id2"}]}
    assert "is_error" not in await handler(t, "submit_news")(three)
    sec = deps.store.sections["news"]
    assert sec.status == "ok" and [i.id for i in sec.news_items] == ["id0", "id1", "id2"]
    assert (await handler(t, "submit_news")(three))["is_error"]  # only once


async def test_technical_submit_requires_indicators_first():
    deps = make_deps()
    t = tools.technical_tools(deps)
    out = await handler(t, "submit_technical")({"trend": "bullish", "narrative": "x"})
    assert out["is_error"] and "get_indicators" in text(out)


async def test_technical_data_failure_is_a_tool_error(monkeypatch):
    async def down(*a, **k):
        raise DataUnavailable("Yahoo Finance", "HTTP 503")
    monkeypatch.setattr(tools.yahoo, "history", down)
    deps = make_deps()
    out = await handler(tools.technical_tools(deps), "get_indicators")({})
    assert out["is_error"] and "503" in text(out)
    assert deps.store.sections["technical"].failure_reason


async def test_sentiment_aggregates_with_fear_greed(news_loaded, monkeypatch):
    async def fg(_client):
        from research_agent.models import SourceRef
        return FearGreed(value=14, classification="Extreme Fear"), SourceRef(name="f", url="u")
    monkeypatch.setattr(tools.news_src, "fetch_fear_greed", fg)
    deps = make_deps("crypto")
    t = tools.sentiment_tools(deps)
    inputs = json.loads(text(await handler(t, "get_sentiment_inputs")({})))
    assert inputs["fear_greed"]["value"] == 14
    assert "Reddit" in inputs["skipped_sources"][0]
    labels = [{"id": f"id{i}", "label": "neutral"} for i in range(4)]
    out = json.loads(text(await handler(t, "submit_sentiment")(
        {"item_labels": labels, "basis": "netral"})))
    assert out["overall_label"] == "negative"  # neutral shifted by Extreme Fear


async def test_summary_must_state_conflict():
    deps = make_deps()
    store = deps.store
    from research_agent.models import SentimentResult, TechnicalSection
    store.sections["technical"].narrative = TechnicalSection(trend="bullish", narrative="x")
    store.sections["sentiment"].sentiment = SentimentResult(
        label="negative", counts={"positive": 0, "neutral": 0, "negative": 1}, analyzed_count=1)
    t = tools.supervisor_tools(deps)
    findings = json.loads(text(await handler(t, "get_findings")({})))
    assert findings["conflicts"][0]["a"] == "technical"
    points = {"points": ["a", "b", "c"]}
    out = await handler(t, "submit_summary")(points)
    assert out["is_error"] and "technical bullish vs sentiment negative" in text(out)
    out = await handler(t, "submit_summary")({**points, "conflict_statement": "beda arah"})
    assert "is_error" not in out and store.summary.conflict_statement == "beda arah"


async def test_summary_point_count_validated():
    t = tools.supervisor_tools(make_deps())
    out = await handler(t, "submit_summary")({"points": ["only one"]})
    assert out["is_error"]


def test_store_events_and_pending_failures():
    stream = io.StringIO()
    store = RunStore(asset(), EventLog(stream=stream))
    store.start("news")
    store.finish("news", "ok")
    store.fail_pending("timeout run 240 s")
    lines = stream.getvalue().splitlines()
    assert "news-analyst" in lines[0] and "START" in lines[0]
    assert sum("FAILED" in line for line in lines) == 3
    assert store.sections["news"].status == "ok"


# --- settings ------------------------------------------------------------------------------

def test_settings_never_show_key_and_env_wins(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("OPENROUTER_API_KEY=sk-or-v1-from-file\nREPORTS_DIR=out\n")
    s = Settings.load(env_file, environ={"OPENROUTER_API_KEY": "sk-or-v1-from-env"})
    assert s.key() == "sk-or-v1-from-env"
    assert s.reports_dir == Path("out")
    assert "sk-or" not in repr(s)


def test_settings_reads_only_cwd_env(tmp_path):
    (tmp_path / ".env").write_text("OPENROUTER_API_KEY=sk-or-v1-canary\n")
    assert Settings.load(environ={}).key() == "sk-or-v1-canary"  # cwd is tmp_path
    assert Settings.load(tmp_path / "missing.env", environ={}).openrouter_api_key is None


# --- CLI exit codes ------------------------------------------------------------------------

def test_missing_key_exits_4_before_any_network(capsys):
    assert cli.run(["BBCA"]) == 4
    assert "OPENROUTER_API_KEY" in capsys.readouterr().err


def test_all_specialists_failed_exits_5(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-v1-test-FAKE")

    async def ok_probe(*a, **k):
        return 1.0

    async def resolved(*a, **k):
        return asset()

    async def all_fail(settings, deps, cache_dir, lang):
        deps.store.fail_pending("timeout run 240 s")
        from research_agent.agents.orchestrator import RunOutcome
        return RunOutcome()

    import research_agent.agents.orchestrator as orch
    monkeypatch.setattr("research_agent.preflight.probe_key", ok_probe)
    monkeypatch.setattr("research_agent.resolver.resolve", resolved)
    monkeypatch.setattr(orch, "run_agents", all_fail)
    assert cli.run(["BBCA", "--quiet"]) == 5
    assert "semua spesialis gagal" in capsys.readouterr().err
    assert not (tmp_path / "reports").exists()


def test_partial_run_writes_report(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-v1-test-FAKE")
    monkeypatch.setattr(cli, "COST_WAIT_S", 0)

    async def ok_probe(*a, **k):
        return 1.0

    async def no_usage(*a, **k):
        return None

    async def resolved(*a, **k):
        return asset()

    async def one_section(settings, deps, cache_dir, lang):
        from research_agent.agents.orchestrator import RunOutcome
        from research_agent.models import TechnicalSection, TechnicalSnapshot
        sec = deps.store.sections["technical"]
        sec.technical = TechnicalSnapshot(
            period_start="2026-01-01", period_end="2026-12-21", bars=300, last_close=1.0,
            currency="IDR", sma50=1.0, sma200=None, rsi14=50.0, macd=None, macd_signal=None,
            macd_hist=None)
        sec.narrative = TechnicalSection(trend="sideways", narrative="Datar.")
        deps.store.finish("technical", "ok")
        deps.store.fail_pending("timeout run 240 s")
        return RunOutcome()

    import research_agent.agents.orchestrator as orch
    monkeypatch.setattr("research_agent.preflight.probe_key", ok_probe)
    monkeypatch.setattr("research_agent.preflight.key_usage", no_usage)
    monkeypatch.setattr("research_agent.resolver.resolve", resolved)
    monkeypatch.setattr(orch, "run_agents", one_section)
    assert cli.run(["BBCA", "--quiet"]) == 0
    report = next((tmp_path / "reports").glob("BBCA.JK_*.md")).read_text(encoding="utf-8")
    assert "[PARSIAL]" in report and "| SMA 200 | tidak tersedia |" in report
    assert "PARSIAL" in capsys.readouterr().out
