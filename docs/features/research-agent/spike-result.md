# Hasil spike T0: research-agent

Tanggal: 2026-10-22. Status gate: **BLOCKED (key)**. T1-T19 tidak dikerjakan.

| Langkah | Hasil | Catatan |
|---|---|---|
| 0.1 Lingkungan | PASS | Python 3.13.9; `uv` 0.13.5 dipasang lewat `python -m pip install --user uv` (jalankan `python -m uv ...` bila folder Scripts tidak ada di PATH) |
| 0.2 `OPENROUTER_API_KEY` | **BLOCKED (key)** | Tidak ada di environment maupun `.env` (tidak ada file `.env`). Butuh key asli dari pengguna |
| 0.3 `GET /api/v1/key` | belum dijalankan | Menunggu 0.2 |
| 0.4 SDK | belum dijalankan penuh | `claude-agent-sdk` 0.2.171 terpasang dan terimpor; binary diuji saat S1(a) |
| S1-S7 | belum dijalankan | Tidak ada yang dinyatakan lulus |

Yang sudah selesai tanpa key (offline): `agents/permissions.py`, `agents/spike.py` (`classify_s1a/b`, `evaluate_s1c`, `poll_usage_delta`, `classify_preflight`, `evaluate_s6`, `probe_paths`), `agents/spike_options.py`, `scripts/spike_openrouter.py --check 0`, dan tes offline untuk semuanya.

Yang masih harus ditulis saat key tersedia: runner live S1(a)/(b)/(c) dan S2-S7 di `spike.py`/skrip, `tests/fixtures/sdk_auth_error_sample.json` (dari S1(b) nyata), dan pengisian tabel ini.
