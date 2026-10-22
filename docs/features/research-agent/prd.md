# PRD: Stock/Crypto Research Agent (Multi-Agent)

Sumber: `spec.md` (Revisi 2, disetujui pengguna). Desain teknis: `design.md` (Revisi 3).
Proyek standalone (non-Gen21), standar ringan.

## 1. Tujuan

1. Tujuan utama (belajar): membangun orkestrasi supervisor + 4 subagent spesialis memakai mekanisme subagent asli Claude Agent SDK (Python), dengan LLM lewat OpenRouter.
2. Tujuan produk: dari satu ticker (IDX, US, kripto top 100) menghasilkan satu laporan riset Markdown berbahasa Indonesia (opsi Inggris), bersifat informasi saja, dengan angka yang berasal dari kode/data, bukan dari model.

## 2. Metrik keberhasilan (terukur)

| ID | Metrik | Target | Cara ukur |
|---|---|---|---|
| M-01 | Run penuh menghasilkan laporan | 5 dari 5 ticker uji (`BBCA`, `BBCA.JK`, `AAPL`, `BTC`, `ETH`) menghasilkan file laporan | `pytest -m live` (tests/live/test_e2e.py) |
| M-02 | Latensi | median <= 180 detik per ticker (target lunak) | durasi total di ringkasan akhir CLI |
| M-03 | Biaya | median <= USD 0,50 per laporan (target lunak) | baris biaya di ringkasan akhir (AC-22) |
| M-04 | Paralelisme | jarak waktu START spesialis pertama dan terakhir <= 15 detik | log langkah agent (AC-16, AC-17) |
| M-05 | Ketahanan | 1 spesialis gagal tetap menghasilkan laporan PARSIAL, exit 0 | tes integrasi skenario (AC-10) |
| M-06 | Angka deterministik | 100% angka teknikal/fundamental di laporan sama dengan nilai yang dihitung/diambil kode | tes unit renderer + indikator |
| M-07 | Kepatuhan | 0 kalimat rekomendasi beli/jual/tahan lolos ke laporan | compliance checker + tes (AC-15) |
| M-08 | Fail-fast | error input/konfigurasi yang terdeteksi sebelum SDK dipanggil keluar < 10 detik waktu dinding, exit non-nol, termasuk saat sumber data menggantung. "Awal proses" = `t0`, statement pertama tingkat modul `research_agent.__main__` (definisi yang sama dengan `design.md` 5.7); berlaku untuk console script `research-agent` dan `python -m research_agent`, yang keduanya lewat `research_agent.__main__:main` | tes integrasi via subprocess (AC-02, AC-19, AC-21), diukur dari proses induk (lebih ketat dari definisi), < 10 s tanpa toleransi; minimal satu kasus lewat console script `research-agent` |

## 3. Traceability US/AC ke komponen

Nama komponen merujuk ke `design.md` bagian 3 dan 4.

| AC | US | Komponen utama |
|---|---|---|
| AC-01 | US-01 | `__main__.py` (entry), `cli.py`, `orchestrator.py`, `report/renderer.py`, `report/writer.py` |
| AC-02 | US-01 | `__main__.py` (`t0`, guard, `hard_exit`), `preflight.py`, `resolver.py` (sebelum SDK dipanggil), `failfast.py` (deadline + guard), `data/threads.py` |
| AC-03 | US-01 | `resolver.py` (`AssetType`), header di `renderer.py`, opsi `--type` |
| AC-04 | US-02 | `data/news_rss.py`, tool `news.fetch_news` + `news.submit_news` (validasi URL dan tanggal 7 hari) |
| AC-05 | US-03 | `analysis/indicators.py`, tool `technical.get_indicators` (snapshot disimpan kode) |
| AC-06 | US-04 | `data/yahoo.py`, `data/coingecko.py`, tool `fundamental.get_fundamentals`, `NOT_AVAILABLE` |
| AC-07 | US-05 | tool `sentiment.get_sentiment_inputs` + `sentiment.submit_sentiment`, `analysis/sentiment_agg.py` |
| AC-08 | US-06 | `report/renderer.py` (urutan bagian tetap, template) |
| AC-09 | US-06 | `analysis/conflicts.py`, tool `supervisor.get_findings` / `submit_summary`, renderer menulis blok ketidaksesuaian |
| AC-10 | US-07 | `orchestrator.py` (watchdog per spesialis 60 s, `AgentRunner.interrupt`), `RunStore`, renderer status `failed` |
| AC-11 | US-07 | `orchestrator.py` (cek "semua gagal"), `cli.py` exit code 5 |
| AC-12 | US-07 | `data/http.py` + `data/retry.py` (1 + 2 retry, untuk panggilan data oleh agent) |
| AC-13 | US-08 | `report/i18n.py`, parameter `lang` di prompt semua agent |
| AC-14 | US-09 | `renderer.py` (disclaimer atas/bawah), `SourceRef` dikumpulkan `RunStore` |
| AC-15 | US-09 | prompt larangan, `analysis/compliance.py` (`redact_report` atas `RunReport`, sekali, sebelum render), tidak ada modul order |
| AC-16 | US-10 | `events.py` (`AgentEvent`, `ConsoleEventPrinter`), hook `SubagentStart/Stop`, opsi `--quiet` |
| AC-17 | NFR | prompt supervisor (4 panggilan Agent dalam satu giliran), batas run 180 s lunak / 240 s keras |
| AC-18 | US-01 | `resolver.py` (normalisasi `.JK`, aturan prioritas), opsi `--type` |
| AC-19 | US-01 | `__main__.py` (entry fail-fast), `resolver.py` + `data/coingecko.py` (daftar top 100 dan daftar lengkap koin), `failfast.py` |
| AC-20 | US-05 | `sentiment.get_sentiment_inputs` (sumber per tipe aset), `data/reddit.py` (dilewati bila key kosong) |
| AC-21 | NFR | `__main__.py` (entry fail-fast), `preflight.py` (cek env + `GET /api/v1/key`: 401/403/402, `limit_remaining`), `failfast.py`, `orchestrator.py` (401/402 dari model di tengah run -> exit 4) |
| AC-22 | NFR | `usage.py` (`model_usage` SDK + selisih `usage` key OpenRouter, fallback estimasi) |

## 4. Di luar cakupan

Sama dengan `spec.md` bagian 6: tanpa eksekusi trade, tanpa rekomendasi, tanpa web UI, satu ticker per run, Markdown saja, hanya Claude Agent SDK.
