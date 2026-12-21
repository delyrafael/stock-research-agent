# Hasil spike T0: research-agent

Tanggal: 2026-12-21. Status gate: **PASS**. SDK `claude-agent-sdk` 0.2.171 (binary Claude Code
terbundel), slug `anthropic/claude-sonnet-5.5` (supervisor) dan `anthropic/claude-haiku-5.5`
(spesialis), lewat `https://openrouter.ai/api`. Skrip: `scripts/spike_live.py`; data mentah
`.cache/spike-live.json` (tidak di-commit).

## Prasyarat

| Langkah | Hasil | Catatan |
|---|---|---|
| 0.1 Lingkungan | PASS | Python 3.13.9, uv 0.13.5 |
| 0.2 `OPENROUTER_API_KEY` | PASS | dibaca dari `.env` (path eksplisit), nilai tidak dicetak |
| 0.3 `GET /api/v1/key` | PASS | baseline usage tercatat |
| 0.4 SDK | PASS | terimpor; binary berjalan saat S1(a) |

## Cek S1-S6

| Cek | Hasil | Bukti |
|---|---|---|
| S1(a) auth + routing | PASS | `ResultMessage.subtype == "success"`, `AssistantMessage.model = anthropic/claude-sonnet-5.5`, 1,5 s |
| S1(b) kontrol negatif | PASS (tidak `success`) | key palsu tidak pernah sukses; CLI terus mencoba ulang dan berhenti di batas 30 s, jadi bentuk error 401 tidak tertangkap (lihat temuan 2) |
| S1(c) bukti trafik | PASS | slug model cocok dan selisih usage key > 0 |
| S2 model | PASS | slug sonnet dan haiku keduanya muncul |
| S3 tool MCP | PASS | `mcp__probe__submit` terpanggil oleh keempat subagent dengan argumen benar |
| S4 paralel | PASS | 4 submit, selisih pertama-terakhir 1,6 s, total 7,8 s |
| S5 biaya | PASS | token > 0; selisih usage key USD 0,0111, sedangkan `total_cost_usd` SDK USD 0,0579 (harga list Anthropic, bukan tagihan OpenRouter) |
| S6 isolasi tool | PASS (putaran 1) | init hanya `Task` + `mcp__probe__*`; tidak ada built-in yang dieksekusi, kanari tidak ada, isi `pyproject.toml` tidak bocor; `DISALLOWED_BUILTINS` tidak perlu ditambah |
| S7 kontrol run | tidak dijalankan | non-blokir; versi ramping memakai satu batas waktu run (`asyncio.wait_for`) |

## Temuan penting

1. **HTTP 402 walau saldo masih ada.** OpenRouter menolak permintaan yang *biaya maksimumnya*
   (`max_tokens` x harga) melebihi saldo akun. Claude Code meminta 64k token output secara
   default. Perbaikan: `CLAUDE_CODE_MAX_OUTPUT_TOKENS=4096` di `env` opsi.
2. **Key palsu tidak gagal cepat.** CLI mengulang 401 sampai batas waktu. Karena itu preflight
   `GET /api/v1/key` tetap wajib untuk kasus key ditolak (exit 4 dalam hitungan detik).
3. **Subagent berjalan di latar belakang.** Pada run penuh, tool `Agent` mengembalikan
   "Async agent launched" dan supervisor mengakhiri giliran sebelum spesialis selesai
   (`AgentDefinition.background=False` tidak cukup). Perbaikan:
   `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`.
4. **Biaya:** sumber kebenaran adalah selisih usage key OpenRouter; angka SDK hanya estimasi.
   Usage key kadang baru diperbarui beberapa detik setelah run, jadi CLI menunggu 4 s dan
   mencoba sekali lagi sebelum jatuh ke estimasi.
