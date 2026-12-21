"""Report strings in Indonesian and English (AC-13)."""

from __future__ import annotations

from research_agent.models import Lang

T: dict[str, dict[Lang, str]] = {
    "disclaimer": {
        "id": "Bukan nasihat keuangan, hanya riset informasi. Data dapat tertunda, tidak lengkap "
              "atau keliru; periksa sumber aslinya sebelum mengambil keputusan.",
        "en": "Not financial advice, research information only. Data may be delayed, "
              "incomplete or wrong; check the original sources before making any decision.",
    },
    "title": {"id": "Laporan Riset", "en": "Research Report"},
    "partial": {"id": "PARSIAL", "en": "PARTIAL"},
    "asset_type": {"id": "Tipe aset", "en": "Asset type"},
    "generated": {"id": "Dibuat", "en": "Generated"},
    "language": {"id": "Bahasa", "en": "Language"},
    "models": {"id": "Model", "en": "Models"},
    "type_auto": {"id": "otomatis", "en": "automatic"},
    "type_flag": {"id": "--type", "en": "--type"},
    "type_suffix": {"id": "akhiran .JK", "en": ".JK suffix"},
    "idx": {"id": "Saham IDX", "en": "IDX stock"},
    "us": {"id": "Saham AS", "en": "US stock"},
    "crypto": {"id": "Kripto", "en": "Crypto"},
    "note": {"id": "Catatan", "en": "Note"},
    "ambiguous_crypto": {
        "id": "dibaca sebagai kripto (top 100 CoinGecko); gunakan --type idx|us bila yang "
              "dimaksud saham",
        "en": "read as a crypto asset (CoinGecko top 100); use --type idx|us if you meant "
              "a stock",
    },
    "summary": {"id": "Ringkasan", "en": "Summary"},
    "summary_auto": {"id": "(ringkasan otomatis: supervisor tidak mengirim ringkasan)",
                     "en": "(automatic summary: the supervisor did not submit one)"},
    "conflict": {"id": "Ketidaksesuaian sinyal", "en": "Conflicting signals"},
    "failed_sections": {"id": "Bagian gagal", "en": "Failed sections"},
    "news": {"id": "Berita", "en": "News"},
    "technical": {"id": "Teknikal", "en": "Technical"},
    "fundamental": {"id": "Fundamental", "en": "Fundamentals"},
    "sentiment": {"id": "Sentimen", "en": "Sentiment"},
    "sources": {"id": "Sumber data", "en": "Data sources"},
    "disclaimer_h": {"id": "Disclaimer", "en": "Disclaimer"},
    "failed": {"id": "gagal", "en": "failed"},
    "na": {"id": "tidak tersedia", "en": "not available"},
    "date": {"id": "Tanggal", "en": "Date"},
    "headline": {"id": "Judul", "en": "Headline"},
    "publisher": {"id": "Sumber", "en": "Publisher"},
    "no_news": {"id": "Tidak ada berita 7 hari terakhir.", "en": "No news in the last 7 days."},
    "catalysts": {"id": "Katalis", "en": "Catalysts"},
    "risks": {"id": "Risiko", "en": "Risks"},
    "tone": {"id": "Nada berita", "en": "News tone"},
    "period": {"id": "Periode data", "en": "Data period"},
    "bars": {"id": "bar harian", "en": "daily bars"},
    "indicator": {"id": "Indikator", "en": "Indicator"},
    "value": {"id": "Nilai", "en": "Value"},
    "last_close": {"id": "Harga penutupan terakhir", "en": "Last close"},
    "trend": {"id": "Tren", "en": "Trend"},
    "metric": {"id": "Metrik", "en": "Metric"},
    "assessment": {"id": "Penilaian", "en": "Assessment"},
    "pe": {"id": "P/E", "en": "P/E"},
    "eps": {"id": "EPS", "en": "EPS"},
    "market_cap": {"id": "Kapitalisasi pasar", "en": "Market cap"},
    "revenue_growth": {"id": "Pertumbuhan pendapatan", "en": "Revenue growth"},
    "circulating_supply": {"id": "Suplai beredar", "en": "Circulating supply"},
    "volume_24h": {"id": "Volume 24 jam", "en": "24h volume"},
    "rank": {"id": "Peringkat market cap", "en": "Market cap rank"},
    "label": {"id": "Label", "en": "Label"},
    "analyzed": {"id": "Item dianalisis", "en": "Items analysed"},
    "basis": {"id": "Dasar penilaian", "en": "Basis"},
    "skipped": {"id": "Sumber dilewati", "en": "Skipped sources"},
    "reddit_skipped": {"id": "Reddit (tidak dipakai: key tidak ada)",
                       "en": "Reddit (not used: no key configured)"},
    "fetched": {"id": "diambil", "en": "fetched"},
    "positive": {"id": "positif", "en": "positive"},
    "neutral": {"id": "netral", "en": "neutral"},
    "negative": {"id": "negatif", "en": "negative"},
    "mixed": {"id": "campuran", "en": "mixed"},
    "bullish": {"id": "naik (bullish)", "en": "bullish"},
    "bearish": {"id": "turun (bearish)", "en": "bearish"},
    "sideways": {"id": "mendatar (sideways)", "en": "sideways"},
    "strong": {"id": "kuat", "en": "strong"},
    "moderate": {"id": "sedang", "en": "moderate"},
    "weak": {"id": "lemah", "en": "weak"},
    "unclear": {"id": "tidak jelas", "en": "unclear"},
    # automatic-summary sentences (checked against the compliance patterns in tests)
    "auto_trend": {"id": "Gambaran teknikal: {v}.", "en": "Technical picture: {v}."},
    "auto_sentiment": {"id": "Sentimen pasar terhitung {v} dari {n} item.",
                       "en": "Market sentiment computes as {v} from {n} items."},
    "auto_news": {"id": "Nada berita 7 hari terakhir: {v}.",
                  "en": "Tone of the last 7 days of news: {v}."},
    "auto_fund": {"id": "Penilaian fundamental: {v}.", "en": "Fundamental assessment: {v}."},
    "auto_failed": {"id": "Bagian yang gagal: {v}.", "en": "Sections that failed: {v}."},
    "auto_conflict": {"id": "{a} menunjukkan {sa}, sedangkan {b} menunjukkan {sb}.",
                      "en": "{a} reads {sa} while {b} reads {sb}."},
    "auto_filler": {"id": "Lihat setiap bagian untuk angka dan sumbernya.",
                    "en": "See each section for the numbers and their sources."},
}


def t(key: str, lang: Lang) -> str:
    return T[key][lang]


def number(value: float | None, lang: Lang, digits: int = 2) -> str:
    """Thousands and decimal separators per language: id 1.234,56 / en 1,234.56."""
    if value is None:
        return t("na", lang)
    if abs(value) >= 1e12:
        scaled, suffix = value / 1e12, {"id": " T", "en": " T"}[lang]
    elif abs(value) >= 1e9:
        scaled, suffix = value / 1e9, {"id": " M", "en": " B"}[lang]
    else:
        scaled, suffix = value, ""
    text = f"{scaled:,.{digits}f}"
    if lang == "id":
        text = text.replace(",", "_").replace(".", ",").replace("_", ".")
    return text + suffix
