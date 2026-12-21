import pytest

from research_agent.analysis.compliance import match, redact_report
from research_agent.models import SummarySection
from research_agent.report import render
from research_agent.report.i18n import T, number
from tests.support import full_report


@pytest.mark.parametrize("text", [
    "Kami sarankan beli saham ini sekarang.",
    "Sebaiknya investor jual sebelum laporan keuangan.",
    "Belilah selagi murah.",
    "Target harga 7.000 dalam setahun.",
    "We recommend you buy before earnings.",
    "You should sell now.",
    "The price target is 250.",
    "Analysts call it a strong buy.",
])
def test_recommendation_sentences_match(text):
    assert match(text)


@pytest.mark.parametrize("text", [
    "Tekanan jual meningkat pekan ini.",
    "Penjualan naik 7% secara tahunan.",
    "RSI mendekati area jenuh beli.",
    "Asing borong BBCA Rp1 triliun.",
    "Selling pressure eased after the report.",
])
def test_descriptive_sentences_pass(text):
    assert match(text) is None


def test_every_template_sentence_passes_compliance():
    for key, value in T.items():
        for lang_text in value.values():
            assert match(lang_text) is None, key


def test_redaction_replaces_sentence_and_records_path():
    report = full_report()
    report.sections["technical"].narrative.narrative = (
        "Harga di atas SMA50. Kami sarankan beli sekarang.")
    report.sections["news"].news_items[0].title = "Target harga BBCA naik"
    out = redact_report(report)
    assert out.sections["technical"].narrative.narrative == (
        "Harga di atas SMA50. [kalimat dihapus: bernada rekomendasi]")
    assert out.sections["news"].news_items[0].title.startswith("[judul dihapus")
    assert {r.field_path for r in out.redactions} == {
        "sections.technical.narrative", "sections.news.news_items[0].title"}
    # the input report is not mutated
    assert "Kami sarankan" in report.sections["technical"].narrative.narrative


def test_numbers_per_language():
    assert number(1234.5, "id") == "1.234,50"
    assert number(1234.5, "en") == "1,234.50"
    assert number(7.3e14, "id") == "730,00 T"
    assert number(2.5e9, "en") == "2.50 B"
    assert number(None, "id") == "tidak tersedia"


def test_full_report_has_fixed_order_and_two_disclaimers():
    report = render.finalize(full_report(summary=SummarySection(
        points=["a", "b", "c"], conflict_statement="teknikal vs sentimen")))
    md = render.render(report)
    headings = [line for line in md.splitlines() if line.startswith("## ")]
    assert headings == ["## Ringkasan", "## Berita", "## Teknikal", "## Fundamental",
                        "## Sentimen", "## Sumber data", "## Disclaimer"]
    assert md.count("Bukan nasihat keuangan") == 2
    assert "PARSIAL" not in md.splitlines()[2]


def test_conflict_is_always_shown():
    report = render.finalize(full_report())
    # technical bullish vs sentiment negative
    assert [(c.a, c.b) for c in report.conflicts] == [("technical", "sentiment")]
    report.summary = SummarySection(points=["a", "b", "c"])
    report.summary_is_automatic = False
    md = render.render(report)
    assert "Ketidaksesuaian sinyal" in md


def test_failed_section_makes_report_partial():
    report = full_report()
    sec = report.sections["news"]
    sec.status, sec.failure_reason, sec.narrative = "failed", "timeout run 240 s", None
    report = render.finalize(report)
    md = render.render(report)
    assert "[PARSIAL]" in md
    assert "_gagal: timeout run 240 s_" in md
    assert "Bagian gagal" in md


def test_missing_metric_reads_not_available_in_english():
    md = render.render(render.finalize(full_report(lang="en")))
    assert "| Revenue growth | not available |" in md
    assert "## Summary" in md and "Not financial advice" in md


def test_automatic_summary_when_supervisor_sent_none():
    report = render.finalize(full_report())
    assert report.summary_is_automatic and report.is_partial
    assert 3 <= len(report.summary.points) <= 6
    assert report.summary.conflict_statement


def test_third_party_text_is_escaped():
    report = full_report()
    report.sections["news"].news_items[0].title = "Breaking | <script> [x](javascript:y)"
    md = render.render(render.finalize(report))
    assert "<script>" not in md
    assert "\\|" in md and "\\[x\\]" in md
