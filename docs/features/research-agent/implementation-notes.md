# Catatan implementasi (versi ramping)

Tanggal: 2026-12-21. Plan-QC gagal tiga kali karena detail pengaman, lalu pengguna memilih
menyelesaikan proyek dengan versi ramping: memenuhi acceptance criteria utama tanpa semua
lapisan pengaman di `plan.md`. Dokumen ini mencatat apa yang berbeda.

## Yang dibangun sesuai desain

- Supervisor (Sonnet) + empat spesialis (Haiku) sebagai subagent SDK, dijalankan paralel lewat
  tool `Agent`; tool tiap agent adalah closure atas run (model tidak bisa mengganti aset).
- Isolasi tool tiga lapis (`tools=["Agent"]`, `disallowed_tools`, `can_use_tool` deny-by-default).
- Angka dari kode: SMA50/200, RSI 14 (Wilder), MACD 12/26/9, agregasi sentimen, deteksi konflik.
- `submit_*` divalidasi Pydantic; id berita yang tidak berasal dari `fetch_news` ditolak.
- Laporan Markdown urutan tetap, dua bahasa, PARSIAL bila ada bagian gagal atau ringkasan
  otomatis, disclaimer atas dan bawah, filter kalimat bernada rekomendasi sebelum render.
- Resolver urutan D-07 tanpa retry; preflight key; exit code 0/2/3/4/5/1.
- Biaya dari selisih usage key OpenRouter, cadangan estimasi token x harga.

## Penyimpangan dari plan

| Plan | Versi ramping | Alasan |
|---|---|---|
| yfinance + pandas di thread daemon | httpx langsung ke endpoint JSON Yahoo | async murni, tidak ada thread yang perlu ditinggalkan, dependensi lebih sedikit |
| tenacity, feedparser, pydantic-settings | retry, parser RSS (`xml.etree`) dan Settings sendiri | dependensi lebih sedikit |
| `FailFastBudget`, `ProcessGuard`, `hard_exit`, anggaran 8,5 s | preflight dan resolver paralel, timeout per langkah 3-4 s | cukup untuk AC-02/AC-21 dalam praktik (exit 2/4 dalam beberapa detik) |
| Watchdog per bagian 60 s | satu batas waktu run (`RUN_TIMEOUT_S`, default 240 s); bagian yang belum submit ditandai gagal | SDK tidak bisa membatalkan satu subagent; `maxTurns` per agent membatasi biaya |
| Mode `--orchestration code` | tidak dibuat | S4 lulus, jadi mode cadangan tidak diperlukan |
| Reddit (opsional) | tidak dibuat; laporan menulis "tidak dipakai: key tidak ada" | AC-20 tetap terpenuhi |
| Cache data 24 jam, `--no-cache` | hanya daftar koin CoinGecko yang di-cache 24 jam | data harga dan berita selalu segar |
| Pemblokir jaringan di conftest | isolasi env dan cwd; HTTP dimock dengan respx | semua tes offline memakai mock eksplisit |
