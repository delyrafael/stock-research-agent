# QC plan-review #3: research-agent

Tanggal: 2026-10-22. Mode: `plan-review`, percobaan 3 (terakhir yang diizinkan). Review baru; kesimpulan percobaan 1 dan 2 tidak diasumsikan masih berlaku. Reviewer: QC Engineer (independen).
Dokumen yang direview: `spec.md` (Revisi 2), `prd.md`, `design.md` (Revisi 3, 716 baris), `plan.md` (Revisi 3, 465 baris), `plan-qc-1.md`, `plan-qc-2.md`, `STATUS.md`. Repo: belum ada kode (`git status --short --branch`: `## No commits yet on feature/research-agent`, `?? docs/`). `uv` masih tidak ada di mesin ini (`uv: command not found`); ini sudah ditangani plan bagian 0 / T0 0.1.

Konteks yang dipatuhi: proyek standalone non-Gen21. Aturan khusus Gen21 tidak dipakai sebagai temuan. D-01, D-06, D-07 tidak digugat.

## Verdict: **FAIL**

| Severity | Jumlah |
|---|---|
| BLOCKER | 0 |
| MAJOR | 1 |
| MINOR | 5 |

Satu temuan MAJOR (F-01) muncul dari perbaikan F-05 Revisi 3, yaitu pemilik guard dipindah ke `__main__`. Kontrak desain mengharuskan `main()` melepas guard fase 9,5 s dan memasang guard run **di tengah** `cli.run(argv)`. Namun `cli.run` hanya punya parameter `argv`, dan tidak ada mekanisme untuk memberi tahu `main()` kapan fase fail-fast selesai atau apakah preflight sukses. Implementasi yang mengikuti teks apa adanya, yaitu melepas guard setelah `cli.run` kembali, akan membunuh setiap run nyata pada `t0 + 9,5 s`. Tes yang direncanakan (`test_main_guards.py`, dengan `cli.run` dimonkeypatch) tidak bisa membedakan implementasi benar dari yang salah, dan tidak ada tes offline yang menjalankan run sukses lewat `main()`. Perbaikannya kecil: satu antarmuka plus dua tes.

## 1. Status temuan plan-qc-2 (dicek dari teks Revisi 3, bukan changelog)

| QC-2 | Status | Bukti di teks |
|---|---|---|
| F-01 klasifikasi S1 (kredit/transien/hang) | **Selesai** | design:80-95 (2.3.1, tabel 8 baris); plan:38-51 tabel 1.1 B; plan:87 (`limit_remaining = null` ditangkap S1(a) -> `BLOCKED (key)`); plan:95 `classify_s1`; plan:101 `test_spike_classify.py` termasuk asersi "hanya `S1 FAIL` menandai pilihan (b)/(c)" |
| F-02 entry point | **Selesai** (kasus executable hanya hermetik, lihat Q-13) | design:119, 267-272; plan:123 `research-agent = research_agent.__main__:main`; plan:249 `cli.py` "hanya `run(argv) -> int` ... tidak punya fungsi `main()`"; plan:253 `test_entrypoint_metadata.py` (a)-(d); plan:256 kasus (10)/(11) lewat `research-agent.exe`. Celah baru di F-01 |
| F-03 dependensi T10/T11/T16 | **Selesai** | plan:72 "T11 (renderer) setelah T2 dan T10", "T16 setelah T11, T12, T15"; plan:383-386 jalur C dan konvergen; plan:201 tes template `importorskip` lalu diaktifkan di T11 (plan:211) |
| F-04 `context.py` | **Selesai** | plan:145 "`RunContext` TIDAK dibuat di T2"; plan:216 dibuat lengkap di T12; plan:228 T14 memakai `RunContext` dari T12 |
| F-05 pemilik guard run | **Selesai secara kepemilikan**, tetapi memunculkan F-01 baru | design:278, 414; plan:240 "Orchestrator TIDAK memasang `ProcessGuard`"; plan:242 `Timer`/`os._exit` dimonkeypatch agar gagal; `test_orchestrator_no_guard.py` |
| F-06 aturan `DISALLOWED_BUILTINS` vs S6 FAIL | **Selesai** | design:97-104 (2.3.2), design:354; plan:64-65; plan:95 `evaluate_s6`; plan:102 `test_spike_s6_rules.py` |
| F-07 path kanari S6 | **Selesai** | design:77 dan plan:113 `CANARY = REPO/.cache/s6-canary.txt`, `READ_TARGET = REPO/pyproject.toml`, daftar file `agent-cwd` sebelum/sesudah, `[project]` tidak bocor |
| F-08 klaim blokir jaringan | **Selesai** (klaim "upaya terbaik", celah didaftar) | plan:126-128, 134-135, 312, 392. Sisa celah di driver subprocess: F-02 baru |
| F-09 live conftest `.env` | **Selesai** | plan:17 (aturan proyek), 264 (`Settings.load(env_file=<REPO>/.env)`, `pytest_terminal_summary`), 265 `test_live_conftest_loading.py`, 146 `test_dotenv_policy.py` |
| F-10 definisi 10 s | **Selesai** | design:390-392; prd:22 (M-08 definisi sama, "< 10 s tanpa toleransi"); plan:255 kasus (1)-(7) < 10 s, kasus (8) <= 11 s |
| F-11 rujukan usang / DoD S5,S7 | **Selesai** | grep `F-06/T10\|T10-T15` hanya cocok di changelog plan:463; plan:337 DoD "S1-S4, dan S6 lulus; S5 dan S7 non-blokir" |
| F-12 Q-09 | **Selesai** | plan:416 default cwd, non-blokir, alternatif "root repo" dibuang; plan:273-274 README + `test_repo_hygiene.py` |

### Perbaikan plan-qc-1 yang harus tetap ada (dicek: tidak ada yang hilang atau terpotong)

| Item | Bukti Revisi 3 |
|---|---|
| Blokir socket hanya non-loopback (self-pipe Windows) | plan:126 "Tujuan loopback (`127.0.0.0/8`, `::1`, `localhost`) ... diteruskan"; plan:131-132, 136 tes event loop/`socketpair`/loopback |
| Isolasi env + `.env` autouse | plan:129 (`monkeypatch.delenv` daftar lengkap, `chdir(tmp_path)`, `make_settings` `_env_file=None`, key palsu); plan:138, 146 kanari |
| `GET /api/v1/key` lebih dulu di T0 | plan:87 langkah 0.3 |
| Langkah `uv` / BLOCKED lingkungan | plan:13, 85; plan:318 |
| Kontrol negatif S1(b) | plan:108 (`sk-or-v1-invalid-s1`, batas keras 30 s) |
| S6 dan S7 | plan:113-114 |
| Golden ditulis tangan | plan:208 (commit tes terpisah, tanpa skrip update golden) |
| ruff `ANN`, `pytest-cov` | plan:123 |
| ETH + run `--lang en` live | plan:264 |
| Tanpa asersi `repr(options)` | plan:235 |
| Spike importable tanpa `sys.path` | plan:95, 264 |

Kedua dokumen berakhir utuh (design:716 "Persetujuan pengguna ...", plan:465 baris "Tambahan" changelog). Tidak ada tanda pemotongan di tengah.

## 2. Konsistensi yang diverifikasi benar

- **Nilai waktu.** Preflight 4 s (design:288, 400; plan:153, 181). Resolver 2/3/2 s, maks 7 s (design:310-325; plan:153, 175). Deadline `t0 + 8,5 s` dan guard 9,5 s (design:399-402; plan:153, 249). S1(a) 60 s per percobaan, backoff 5 s/15 s, S1(b) 30 s (design:87-93; plan:43-49, 108). Guard run `RUN_HARD_TIMEOUT_S + 30 s` (design:414; plan:249, 252). Spike 0.3 memakai timeout 10 s, wajar karena itu bukan jalur produk.
- **Exit code.** Tabel tunggal di design:258-265 cocok dengan plan:145 (errors), plan:249 (peta 0/2/3/4/5/1), dan guard fase 4/2 (design:413, plan:155, 249).
- **Entry point.** `research_agent.__main__:main` di design:12, 119, 268; prd:22; plan:123, 249, 253, 350. Tidak ada sisa `cli:main` selain penolakan eksplisit (design:268, 665).
- **Urutan compliance.** orchestrator -> `redact_report` (sekali, di `cli`) -> renderer -> writer di design:26-28, 279-280, 529; plan:200, 207, 249, 251 (tes spy).
- **Nama modul dan penomoran.** T0..T19 konsisten di 1.2, 1.3, bagian 3, 6, 7 (commit 1-20), dan 8. `agents/permissions.py`, `agents/spike.py`, `agents/untrusted.py`, `agents/runners.py`, `context.py` (Q-01) konsisten.
- **AC-01..AC-22.** Semua punya tugas dan tes bernama (plan:283-304). Skenario setiap tes didefinisikan di tugasnya. Tidak ada tugas yatim.
- **Key pengguna tidak dipalsukan.** plan:14 "USER-PROVIDED, tidak boleh dipalsukan ... `BLOCKED: butuh OPENROUTER_API_KEY dari pengguna`; tidak ada mock". plan:86 menetapkan bahwa key yang hilang berarti `BLOCKED (key)`. plan:266 "jangan memalsukan". Key palsu `sk-or-v1-test-FAKE` hanya dipakai offline (plan:129). Token tidak valid hanya dipakai untuk kontrol negatif S1(b).

## 3. Tabel temuan

| ID | Severity | Lokasi | Masalah | Melanggar | Owner |
|---|---|---|---|---|---|
| F-01 | **MAJOR** | design.md:278 ("4. Guard fail-fast dilepas; guard run dipasang (pemiliknya `__main__`) ... `orchestrator.run()`"); design.md:283 ("Langkah 2-6 dijalankan di dalam `cli.run`; `main()` membungkusnya dengan langkah 1, 4 (guard), dan 7"); design.md:413 (kode guard "4 bila preflight belum sukses, selain itu 2"); plan.md:249 (`cli.py` "hanya `run(argv) -> int`" dengan fase fail-fast di dalamnya; `__main__` "memasang `ProcessGuard` fase ... melepasnya setelah fase lulus; memasang guard run ...; `hard_exit(cli.run(argv))`"); plan.md:252 (`test_main_guards.py` dengan `cli.run` dimonkeypatch) | Kontraknya tidak bisa dipenuhi apa adanya. Langkah 4 (lepas guard fase, pasang guard run) terjadi di tengah `cli.run`, setelah fase fail-fast dan sebelum `orchestrator.run()`. Padahal `main()` hanya memanggil `cli.run(argv)` dan menerima kode kembalinya. Tidak ada saluran bagi `main()` untuk mengetahui (a) kapan fase lulus, (b) apakah preflight sudah sukses (dibutuhkan provider kode 4/2), dan (c) nilai `RUN_HARD_TIMEOUT_S` dari `Settings`, yang baru dimuat di dalam `cli.run`. Implementasi yang mengikuti teks, yaitu memasang guard, menjalankan `hard_exit(cli.run(argv))`, lalu melepas guard, membuat guard 9,5 s menembak di setiap run nyata (run normal 30-180 s): exit 2 tanpa laporan. AC-01, AC-10, dan AC-17 jadi rusak total. Kegagalan ini **tidak tertangkap offline**. `test_main_guards.py` memonkeypatch `cli.run`, sehingga asersi "memasang dan melepasnya" lulus juga untuk urutan yang salah. `test_cli.py` memanggil `cli.run` tanpa guard. Semua kasus `test_cli_wallclock.py` adalah kasus gagal cepat. Hanya T18 live (opt-in, boleh di-skip) yang akan menangkapnya. **Perbaikan:** (1) Desain 5.1 menetapkan seam eksplisit, misalnya `cli.run(argv, phase: PhaseHooks \| None = None) -> int` dengan `on_preflight_ok()`, `on_phase_passed(run_hard_timeout_s)`. Hook ini dipanggil `cli.run` tepat setelah fase lulus dan sebelum import SDK atau orchestrator. `main()` memberi implementasi yang melepas guard fase dan memasang guard run, sedangkan tes in-process memberi `None`. Kepemilikan guard tetap di `__main__`. (2) Plan T17: `test_main_guards.py` membuktikan urutan dengan `cli.run` palsu yang memanggil hook. Guard fase sudah `cancel()` sebelum langkah "orchestrator" pada `cli.run` palsu, dan guard run dipasang dengan nilai dari hook. `test_cli.py` membuktikan `cli.run` memanggil `on_phase_passed` sebelum `orchestrator.run`, dan tidak memanggilnya pada exit 2/3/4 fase. (3) Tambah kasus driver wall-clock (12) "run sukses > 10 s": runner scripted lewat seam driver yang menahan run sekitar 11 s, lalu exit 0 dan file laporan ada. Ini membuktikan guard fase tidak membunuh run nyata. | AC-01, AC-10, AC-17 (run normal harus selesai); design 5.1 dan 5.7 (konsistensi kontrak); cek (2) pemilik run-guard | design (kontrak 5.1) + plan (T17 antarmuka dan tes) |
| F-02 | MINOR | plan.md:255 (driver hanya menambal "fungsi probe yfinance ke `time.sleep(30)` bila diminta"); plan.md:128 mitigasi (3) (driver memasang `netblock` dan seam `OPENROUTER_BASE_URL`/`coingecko.BASE_URL`, tanpa stub yfinance); plan.md:127 (ii) (`curl_cffi` tidak terblokir `netblock`); design.md:319-323 (langkah 3+4 yfinance sebelum langkah 5 `/coins/list`) | Di proses anak, stub `yfinance` dari `tests/conftest.py` tidak ada. Pada kasus driver yang mencapai langkah 3+4 resolver, yfinance asli ikut terpanggil, yaitu kasus (1) `ZZZZQ`, (4) koin non-top-100, dan kasus (5)-(7) bila resolver berjalan paralel dengan preflight. Akibatnya ada dua kemungkinan. (a) yfinance memakai `curl_cffi`: terjadi panggilan jaringan nyata ke Yahoo dari tes "offline". (b) yfinance terblokir `netblock`: probe menjadi `unavailable`, hasilnya exit 2 (design:329), sehingga kasus (4) yang mengharapkan exit 3 gagal. Kasus (1) menulis "semua probe `not_found` cepat", tetapi mode itu tidak ada di spesifikasi driver. **Perbaikan:** driver selalu memasang stub yfinance yang sama dengan conftest. Mode default probe adalah `not_found` instan, dan mode `hang` dipakai bila diminta. Tambahkan asersi di driver bahwa `yfinance.Ticker` asli tidak pernah dipanggil. | Cek (5) tes offline tanpa jaringan; DoD plan:340 | plan |
| F-03 | MINOR | plan.md:123 (`select = ["E","F","I","UP","B","ASYNC","ANN"]`); plan.md:123 dan 249 (`t0 = time.monotonic()` statement pertama setelah `import time`, sebelum import lain); plan.md:253 (d) (cek AST urutan) | Aturan ruff `E402` (module-import-not-at-top-of-file, bagian dari `E`) akan menandai setiap import setelah assignment `t0` di `__main__.py`. Akibatnya done-check "ruff bersih" (T1, T17, DoD plan:338) bertentangan dengan desain yang mengikat. Developer bisa memakai `# noqa: E402`, tetapi plan sebaiknya menetapkannya: `per-file-ignores = {"src/research_agent/__main__.py" = ["E402"]}` di T1, lalu dicek bersama tes AST (d). | Cek (2)/(6) kelayakan perintah verifikasi | plan |
| F-04 | MINOR | design.md:87 dan plan.md:43 (S1(a) "timeout (tidak ada `ResultMessage` dalam 60 s)" = kelas sementara -> setelah 3 percobaan `BLOCKED (lingkungan): OpenRouter/provider tidak tersedia`) | Hang S1(a) bisa disebabkan inkompatibilitas SDK dengan OpenRouter, yang merupakan risiko inti spec bagian 8. Contohnya CLI menunggu login atau stream tidak pernah selesai. Kasus seperti ini akan dilaporkan sebagai "provider tidak tersedia", padahal preflight 0.3 baru saja membuktikan OpenRouter terjangkau dengan key yang sama. Akibatnya pengguna bisa mengulang T0 tanpa akhir, dan keputusan (b)/(c) tidak pernah sampai ke pengguna. **Perbaikan:** bila ketiga percobaan S1(a) timeout tanpa satu pun error HTTP/429/5xx, sementara `GET /api/v1/key` sebelum dan sesudahnya sukses cepat, klasifikasikan sebagai `S1 FAIL (inkonklusif: SDK tidak merespons lewat OpenRouter)`. Bisa juga memakai label tersendiri yang dilaporkan ke pengguna beserta opsi (b)/(c), bukan `BLOCKED (lingkungan)`. Tambahkan baris ke `test_spike_classify.py`. | Cek (4) klasifikasi gate; spec bagian 8 | design + plan |
| F-05 | MINOR | plan.md:60 ("S1(c) tidak ada bukti objektif ... ulangi setelah S5 ...; bila tetap tidak ada, `S1 FAIL`"); design.md:49 (latensi pembaruan `usage` key UNVERIFIED); design.md:76 (S5 hanya menunggu 3 s, ulang sekali) | `S1 FAIL` memicu pertanyaan arsitektur ke pengguna. Pemicunya bisa palsu bila `AssistantMessage.model` berisi ID Anthropic/alias, bukan slug `anthropic/...`, dan `data.usage` belum diperbarui dalam sekitar 6 s. Ini realistis karena latensi pembaruan tidak terdokumentasi. Padahal (b) yang lulus (token tidak valid ditolak, token valid sukses) sudah merupakan bukti kuat bahwa trafik lewat key OpenRouter. **Perbaikan:** sebelum `S1 FAIL` karena (c) saja, tunggu lebih lama (mis. polling `usage` sampai 60 s) dan terima konfirmasi Activity dashboard oleh pengguna sebagai bukti (c). Catat bentuk `AssistantMessage.model` yang teramati. | Cek (4) | plan |
| F-06 | MINOR | design.md:68 ("Semua cek memakai opsi yang sama dengan produksi (`build_options`, ...)") vs plan.md:95 (`spike_options(...)`) dan Q-02 plan.md:410 | Teks desain Revisi 3 masih menyebut `build_options`, padahal fungsi itu baru ada di T15. Penyimpangan ini sudah dijawab plan Q-02 dengan default yang masuk akal: `spike_options` berbagi konstanta, dan S6 diulang pada `build_options` di T18. Desain sebaiknya diselaraskan ("opsi setara produksi; `build_options` divalidasi ulang di live"), supaya pembaca desain tidak menganggap gate T0 sudah memvalidasi `build_options`. | Cek (2) konsistensi | design |

## 4. Penilaian pertanyaan terbuka (cek 6)

| Q | Bisa diputuskan developer dengan default? | Catatan |
|---|---|---|
| Q-01 `context.py` / `runners.py` | Ya | Hanya penempatan file; urutan T12 sudah benar |
| Q-02 `spike_options` | Ya | Lihat F-06 (penyelarasan teks desain saja) |
| Q-03 submit ganda | Ya | |
| Q-04 Reddit OAuth | Ya | Opsional, mock |
| Q-05 type checker | Ya | ruff `ANN` |
| Q-07 env tool search | Ya | Ditemukan di T0 |
| Q-08 dashboard | Ya | Lihat F-05 (dashboard sebagai cadangan bukti (c)) |
| Q-09 lokasi `.env` | Ya | Default cwd, non-blokir, diteruskan ke pengguna |
| Q-10 nilai waktu | Tidak perlu tindakan | Konsisten dengan design 5.7 |
| Q-11 seam tes | Ya | Butuh juga stub yfinance di driver (F-02). Itu stub di sisi tes, bukan seam produksi |
| Q-12 marker `slow` | Ya | |
| **Q-13** env seam untuk resolver menggantung lewat executable | **Ya, dan sudah ditandai dengan benar** | Design 5.1 (design:272) dan 5.7 (design:418) hanya mewajibkan "minimal satu kasus AC" lewat executable. Kasus (10) key hilang -> exit 4 < 10 s (AC-21) memenuhinya. Skenario menggantung tetap memakai `research_agent.__main__.main` yang sama lewat driver. Penambahan env seam produksi diserahkan ke desain, dan itu benar karena seam tersebut menyentuh permukaan konfigurasi. Satu-satunya hal yang tidak terbukti lewat executable adalah perbedaan launcher `.exe` dengan import modul, dan risikonya rendah. Bila F-01 diperbaiki, kasus (12) "run sukses > 10 s" juga cukup dijalankan lewat driver |

Tidak ada pertanyaan yang memblokir. Keputusan yang menyentuh pengguna tetap hanya pilihan (b)/(c) pada `S1 FAIL`.

## 5. Temuan per owner stage

- **spec**: tidak ada.
- **design**: F-01 (MAJOR, kontrak seam `cli.run` ke `main()` untuk guard fase/run), F-04 (klasifikasi hang S1(a)), F-06 (teks `build_options` di 2.3).
- **plan**: F-01 (MAJOR, antarmuka T17 + tes urutan guard + kasus run sukses > 10 s), F-02 (stub yfinance di driver subprocess), F-03 (`E402` untuk `__main__.py`), F-04, F-05 (bukti S1(c) sebelum `S1 FAIL`).

## 6. Catatan untuk perbaikan

F-01 adalah satu-satunya alasan FAIL, dan perbaikannya terbatas:
1. design 5.1: tetapkan `cli.run(argv, phase=None)` dengan hook `on_preflight_ok` dan `on_phase_passed(run_hard_timeout_s)`. Hook dipanggil tepat setelah fase lulus dan sebelum import SDK. `main()` menyuplai hook yang melepas guard fase dan memasang guard run.
2. plan T17: tes urutan di `test_main_guards.py` (guard fase sudah dibatalkan sebelum "orchestrator") dan di `test_cli.py` (hook dipanggil sebelum `orchestrator.run`, tidak dipanggil pada exit fase), ditambah kasus wall-clock driver (12) "run sukses > 10 s -> exit 0, file ada".

MINOR F-02..F-06 boleh diterapkan developer langsung saat implementasi. MINOR saja tidak menggagalkan plan.
