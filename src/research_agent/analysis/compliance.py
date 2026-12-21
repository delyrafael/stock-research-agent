"""Remove recommendation-like sentences from model and third-party text (AC-15).

Runs once on the finished ``RunReport`` before rendering, so template text, tables and
the disclaimer are never scanned.
"""

from __future__ import annotations

import re

from research_agent.models import (
    FundamentalSection,
    Lang,
    NewsSection,
    Redaction,
    RunReport,
    SentimentSection,
    TechnicalSection,
)

PATTERNS: dict[str, re.Pattern[str]] = {
    "id-advice": re.compile(
        r"\b(sebaiknya|disarankan|kami sarankan|rekomendasi(nya)?|saatnya)\b.{0,40}"
        r"\b(beli|jual|tahan|akumulasi|lepas)\b", re.I),
    "id-imperative": re.compile(r"^\s*(beli|jual|tahan)(lah)?\b", re.I),
    "id-target": re.compile(r"\btarget harga\b", re.I),
    "strong-call": re.compile(r"\b(strong buy|strong sell)\b", re.I),
    "en-advice": re.compile(r"\b(we|i) (recommend|suggest)\b.{0,40}\b(buy|sell|hold)\b", re.I),
    "en-should": re.compile(r"\byou should (buy|sell|hold)\b", re.I),
    "en-imperative": re.compile(r"^\s*(buy|sell|hold)\b", re.I),
    "en-target": re.compile(r"\bprice target\b", re.I),
}

REMOVED = {
    "id": "[kalimat dihapus: bernada rekomendasi]",
    "en": "[sentence removed: recommendation-like]",
}
TITLE_REMOVED = {
    "id": "[judul dihapus: bernada rekomendasi]",
    "en": "[headline removed: recommendation-like]",
}

_SENTENCE = re.compile(r"(?<=[.!?])\s+")


def match(sentence: str) -> str | None:
    for pid, pattern in PATTERNS.items():
        if pattern.search(sentence):
            return pid
    return None


def scrub(text: str, path: str, lang: Lang, out: list[Redaction]) -> str:
    parts = []
    for sentence in _SENTENCE.split(text):
        pid = match(sentence)
        if pid:
            out.append(Redaction(field_path=path, pattern_id=pid))
            parts.append(REMOVED[lang])
        else:
            parts.append(sentence)
    return " ".join(parts)


def redact_report(report: RunReport) -> RunReport:
    report = report.model_copy(deep=True)
    lang = report.lang
    red: list[Redaction] = []
    for name, sec in report.sections.items():
        n = sec.narrative
        base = f"sections.{name}"
        if isinstance(n, NewsSection | TechnicalSection | FundamentalSection):
            n.narrative = scrub(n.narrative, f"{base}.narrative", lang, red)
        if isinstance(n, NewsSection):
            n.catalysts = [scrub(t, f"{base}.catalysts[{i}]", lang, red)
                           for i, t in enumerate(n.catalysts)]
            n.risks = [scrub(t, f"{base}.risks[{i}]", lang, red) for i, t in enumerate(n.risks)]
        if isinstance(n, SentimentSection):
            n.basis = scrub(n.basis, f"{base}.basis", lang, red)
        for i, item in enumerate(sec.news_items):
            pid = match(item.title)
            if pid:
                red.append(Redaction(field_path=f"{base}.news_items[{i}].title", pattern_id=pid))
                item.title = TITLE_REMOVED[lang]
    if report.summary:
        report.summary.points = [
            scrub(p, f"summary.points[{i}]", lang, red)
            for i, p in enumerate(report.summary.points)
        ]
        if report.summary.conflict_statement:
            report.summary.conflict_statement = scrub(
                report.summary.conflict_statement, "summary.conflict_statement", lang, red
            )
    report.redactions = red
    return report
