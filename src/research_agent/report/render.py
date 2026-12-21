"""RunReport -> Markdown in a fixed section order (AC-08, AC-10, AC-14).

Code renders every table; the model only supplies narrative text. Third-party text is
escaped and links are built only from http(s) URLs.
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from research_agent.analysis.signals import find_conflicts
from research_agent.models import (
    SECTIONS,
    FundamentalSection,
    Lang,
    NewsSection,
    RunReport,
    SectionResult,
    SentimentSection,
    SummarySection,
    TechnicalSection,
)
from research_agent.report.i18n import T, number, t

_MD = re.compile(r"([\\`*_\[\]<>|])")


def esc(text: str) -> str:
    return _MD.sub(r"\\\1", text.replace("\n", " ")).strip()


def _signals(report: RunReport) -> dict[str, str | None]:
    s = report.sections
    def attr(name: str, field: str) -> str | None:
        return getattr(s[name].narrative, field, None)  # type: ignore[index]
    return {
        "news": attr("news", "tone"),
        "technical": attr("technical", "trend"),
        "fundamental": attr("fundamental", "assessment"),
        "sentiment": s["sentiment"].sentiment.label if s["sentiment"].sentiment else None,
    }


def automatic_summary(report: RunReport) -> SummarySection:
    """Template sentences from structured data, used when the supervisor sends nothing."""
    lang = report.lang
    sig = _signals(report)
    points = []
    if sig["technical"]:
        points.append(t("auto_trend", lang).format(v=t(sig["technical"], lang)))
    if sig["sentiment"]:
        n = report.sections["sentiment"].sentiment.analyzed_count  # type: ignore[union-attr]
        points.append(t("auto_sentiment", lang).format(v=t(sig["sentiment"], lang), n=n))
    if sig["news"]:
        points.append(t("auto_news", lang).format(v=t(sig["news"], lang)))
    if sig["fundamental"]:
        points.append(t("auto_fund", lang).format(v=t(sig["fundamental"], lang)))
    failed = [t(n, lang) for n in SECTIONS if report.sections[n].status == "failed"]
    if failed:
        points.append(t("auto_failed", lang).format(v=", ".join(failed)))
    while len(points) < 3:
        points.append(t("auto_filler", lang))
    conflicts = report.conflicts
    statement = " ".join(
        t("auto_conflict", lang).format(a=t(c.a, lang), sa=t(c.a_signal, lang),
                                        b=t(c.b, lang), sb=t(c.b_signal, lang))
        for c in conflicts
    ) or None
    return SummarySection(points=points[:6], conflict_statement=statement)


def finalize(report: RunReport) -> RunReport:
    """Fill conflicts and, if needed, the automatic summary (before compliance)."""
    report.conflicts = find_conflicts(_signals(report))  # type: ignore[arg-type]
    if report.summary is None:
        report.summary = automatic_summary(report)
        report.summary_is_automatic = True
    return report


def _failed_line(sec: SectionResult, lang: Lang) -> str:
    return f"_{t('failed', lang)}: {esc(sec.failure_reason or '-')}_"


def _news(sec: SectionResult, lang: Lang) -> list[str]:
    n = sec.narrative
    if not isinstance(n, NewsSection):
        return [_failed_line(sec, lang)]
    out = []
    if sec.news_items:
        out += [f"| {t('date', lang)} | {t('headline', lang)} | {t('publisher', lang)} |",
                "|---|---|---|"]
        for item in sec.news_items:
            title = esc(item.title)
            link = f"[{title}]({item.url})" if item.url.startswith(("http://", "https://")) \
                else title
            out.append(f"| {item.published_at.date().isoformat()} | {link} | "
                       f"{esc(item.publisher)} |")
    else:
        out.append(t("no_news", lang))
    out.append("")
    out.append(f"**{t('tone', lang)}:** {t(n.tone, lang)}")
    if n.catalysts:
        out.append(f"**{t('catalysts', lang)}:** " + "; ".join(esc(c) for c in n.catalysts))
    if n.risks:
        out.append(f"**{t('risks', lang)}:** " + "; ".join(esc(r) for r in n.risks))
    out += ["", esc(n.narrative)]
    if sec.status == "partial" and sec.failure_reason:
        out += ["", f"_{esc(sec.failure_reason)}_"]
    return out


def _technical(sec: SectionResult, lang: Lang) -> list[str]:
    snap = sec.technical
    if snap is None or not isinstance(sec.narrative, TechnicalSection):
        return [_failed_line(sec, lang)]
    rows = [
        (t("last_close", lang), number(snap.last_close, lang)),
        ("SMA 50", number(snap.sma50, lang)), ("SMA 200", number(snap.sma200, lang)),
        ("RSI 14", number(snap.rsi14, lang)), ("MACD", number(snap.macd, lang, 4)),
        ("Signal", number(snap.macd_signal, lang, 4)),
        ("Histogram", number(snap.macd_hist, lang, 4)),
    ]
    out = [f"{t('period', lang)}: {snap.period_start} .. {snap.period_end} "
           f"({snap.bars} {t('bars', lang)}, {snap.currency})", "",
           f"| {t('indicator', lang)} | {t('value', lang)} |", "|---|---|"]
    out += [f"| {k} | {v} |" for k, v in rows]
    out += ["", f"**{t('trend', lang)}:** {t(sec.narrative.trend, lang)}", "",
            esc(sec.narrative.narrative)]
    return out


def _fundamental(sec: SectionResult, lang: Lang) -> list[str]:
    fund = sec.fundamentals
    if fund is None or not isinstance(sec.narrative, FundamentalSection):
        return [_failed_line(sec, lang)]
    out = [f"| {t('metric', lang)} | {t('value', lang)} |", "|---|---|"]
    for key, m in fund.metrics.items():
        digits = 0 if key in ("rank",) else 2
        unit = f" {m.unit}" if m.unit and m.value is not None else ""
        out.append(f"| {t(key, lang)} | {number(m.value, lang, digits)}{unit} |")
    out += ["", f"**{t('assessment', lang)}:** {t(sec.narrative.assessment, lang)}", "",
            esc(sec.narrative.narrative)]
    return out


def _sentiment(sec: SectionResult, lang: Lang) -> list[str]:
    res = sec.sentiment
    if res is None or not isinstance(sec.narrative, SentimentSection):
        return [_failed_line(sec, lang)]
    c = res.counts
    line = (f"**{t('label', lang)}:** {t(res.label, lang)} | **{t('analyzed', lang)}:** "
            f"{res.analyzed_count} ({t('positive', lang)} {c['positive']}, "
            f"{t('neutral', lang)} {c['neutral']}, {t('negative', lang)} {c['negative']})")
    if res.fear_greed:
        line += f" | **Fear & Greed:** {res.fear_greed.value} ({res.fear_greed.classification})"
    return [line, "", f"**{t('basis', lang)}:** {esc(sec.narrative.basis)}", "",
            f"**{t('skipped', lang)}:** {t('reddit_skipped', lang)}"]


def render(report: RunReport) -> str:
    lang = report.lang
    a = report.asset
    partial = f"  [{t('partial', lang)}]" if report.is_partial else ""
    how = {"probe": t("type_auto", lang), "flag": t("type_flag", lang),
           "suffix": t("type_suffix", lang)}[a.type_source]
    models = ", ".join(f"{k} -> {v}" for k, v in report.models.items())
    out = [f"> **Disclaimer:** {t('disclaimer', lang)}", "",
           f"# {t('title', lang)}: {a.canonical}{partial}", "",
           f"- {esc(a.display_name)}",
           f"- {t('asset_type', lang)}: {t(a.asset_type, lang)} ({how})",
           f"- {t('generated', lang)}: "
           f"{report.generated_at.strftime('%Y-%m-%d %H:%M (UTC%z)')} | "
           f"{t('language', lang)}: {lang} | {t('models', lang)}: {models}"]
    if a.ambiguity_note:
        note = t(a.ambiguity_note, lang) if a.ambiguity_note in T else a.ambiguity_note
        out.append(f"- {t('note', lang)}: {esc(note)}")
    out += ["", f"## {t('summary', lang)}", ""]
    summary = report.summary
    if report.summary_is_automatic:
        out += [t("summary_auto", lang), ""]
    if summary:
        out += [f"- {esc(p)}" for p in summary.points]
        if summary.conflict_statement:
            out.append(f"- **{t('conflict', lang)}:** {esc(summary.conflict_statement)}")
    if report.conflicts and not (summary and summary.conflict_statement):
        pairs = "; ".join(f"{t(c.a, lang)} {t(c.a_signal, lang)} vs {t(c.b, lang)} "
                          f"{t(c.b_signal, lang)}" for c in report.conflicts)
        out.append(f"- **{t('conflict', lang)}:** {pairs}")
    failed = [f"{t(n, lang)} ({t('failed', lang)}: {esc(s.failure_reason or '-')})"
              for n, s in report.sections.items() if s.status == "failed"]
    if failed:
        out.append(f"- **{t('failed_sections', lang)}:** " + "; ".join(failed))
    for name, fn in (("news", _news), ("technical", _technical),
                     ("fundamental", _fundamental), ("sentiment", _sentiment)):
        out += ["", f"## {t(name, lang)}", "", *fn(report.sections[name], lang)]  # type: ignore[index]
    out += ["", f"## {t('sources', lang)}", ""]
    for ref in report.sources:
        out.append(f"- {esc(ref.name)}, <{ref.url}>, {t('fetched', lang)} "
                   f"{ref.fetched_at.strftime('%Y-%m-%d %H:%M UTC')}")
    out += ["", f"## {t('disclaimer_h', lang)}", "", t("disclaimer", lang), ""]
    return "\n".join(out)


def write(report: RunReport, markdown: str, out_dir: Path, now: datetime) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{report.asset.canonical}_{now.strftime('%Y%m%d-%H%M%S')}.md"
    path.write_text(markdown, encoding="utf-8")
    return path
