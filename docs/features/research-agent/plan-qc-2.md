# QC plan-review #2: research-agent

Tanggal: 2026-10-22. Mode: `plan-review`, percobaan 2 (review baru, kesimpulan percobaan 1 tidak diasumsikan masih berlaku). Reviewer: QC Engineer (independen).
Dokumen yang direview: `spec.md` (Revisi 2), `prd.md`, `design.md` (Revisi 2), `plan.md` (Revisi 2), `plan-qc-1.md`, `STATUS.md`. Repo: belum ada kode (`git status --short --branch`: `## No commits yet on feature/research-agent`, `?? docs/`).

Konteks yang dipatuhi: proyek standalone non-Gen21. Aturan khusus Gen21 (Clean Architecture/penempatan modul, module.yaml, OpenAPI/AsyncAPI, issue/PR ke `dev`) tidak dipakai sebagai temuan. D-01, D-06, D-07 tidak digugat. D-10..D-13 dan S6/S7 direview sebagai hardening internal.

## Verdict: **FAIL**

| Severity | Jumlah |
|---|---|
| BLOCKER | 0 |
| MAJOR | 2 |
| MINOR | 10 |

Ada 2 temuan MAJOR.
- F-01: klasifikasi T0 masih bisa salah melabeli "saldo akun habis" sebagai `S1 FAIL` (arsitektur). Ini sisa dari F-03 lama.
- F-02: entry point `research-agent` yang ditulis di README tidak melewati `__main__.py`, padahal jaminan 10 s (`t0`, `ProcessGuard`, `hard_exit`) ada di sana. Tes wall-clock juga hanya menguji jalur `__main__`.

Keduanya bisa diperbaiki di plan dengan perubahan kecil. D-01, D-06, dan D-07 tidak perlu diubah.

## 1. Status temuan plan-qc-1 (dicek dari teks, bukan dari changelog)

| QC-1 | Status | Bukti di teks Revisi 2 |
|---|---|---|
| F-01 blokir socket Windows | Selesai (masalah self-pipe). Celah lain dicatat di F-08 baru | plan:104 "tujuan loopback (`127.0.0.0/8`, `::1`, `localhost`) dan soket `AF_UNIX` diteruskan ke implementasi asli"; plan:107-110 tes event loop, `socketpair`, dan loopback |
| F-02 isolasi `.env`/env | Selesai | plan:105 `monkeypatch.delenv` + `monkeypatch.chdir(tmp_path)` + `Settings(_env_file=None, ...)`; plan:112 dan plan:120 menambah kanari `.env` |
| F-03 klasifikasi T0 | **Sebagian**, lihat F-01 baru | plan:26-34 tabel 1.1 dan langkah 0.1-0.4 (plan:67-70) sudah ada. Kasus `limit_remaining = null` + saldo 0 masih jatuh ke `S1 FAIL` |
| F-04 isolasi tool | Selesai (klaim ditandai UNVERIFIED, ada S6, ada tiga lapis) | design:52 V7 "**UNVERIFIED** (S6)"; design:316-319; design:77; plan:92. Catatan di F-06/F-07 baru |
| F-05 fail-fast 10 s | Selesai di desain. Ada celah jalur entry point, lihat F-02 baru | design:352-380 (deadline `t0 + 8,5 s`, preflight 4 s, resolver 2/3/2 s, `run_in_daemon_thread`, `hard_exit`, guard 9,5 s); plan:127-131, 149-150, 155, 227 |
| F-06 urutan compliance | Selesai | design:26, 245, 491 "dipanggil sekali oleh `cli` ... **sebelum** `renderer.render()`"; plan:174, 182, 224, 226 (tes spy) |
| F-07 dependensi T10 | **Muncul lagi dalam bentuk lain**, lihat F-03 baru | plan:176 dan 186 membuat T11 bergantung pada T10; plan:352 "T11 (independen dari T10, F-07)" |
| F-08 pytest-cov | Selesai | plan:102 "**`pytest-cov`** (F-08, menjawab Q-06)" |
| F-09 repr options | Selesai | plan:210 "tidak ada asersi pada `repr(options)`"; diganti `caplog`/`capsys` |
| F-10 ETH dan `--lang en` live | Selesai | plan:235 "`BBCA`, `BBCA.JK`, `AAPL`, `BTC`, `ETH`" + "satu run `--lang en`" |
| F-11 `uv` | Selesai | plan:13, 67, 288 |
| F-12 bukti routing | Selesai | design:72, plan:87 (kontrol negatif wajib + slug/selisih usage) |
| F-13 interrupt/maxTurns | Selesai | design:301-309 protokol `interrupt(reason)`; design:78 S7; plan:93, 215, 217 |
| F-14 kredit habis | Selesai di desain dan tes | design:252-261, D-13; plan:155-156, 217, 226 |
| F-15 golden | Selesai | plan:183 "DITULIS TANGAN ... SEBELUM `renderer.py` ada ... tidak ada skrip/opsi 'update golden'" |
| F-16 DoD/ANN | Selesai (catatan kecil di F-11) | plan:102 `select = [..., "ANN"]`; plan:276, 312 |
| F-17 import spike | Selesai | plan:77 `src/research_agent/agents/spike.py`; plan:235 "tanpa trik `sys.path`" |

## 2. Konsistensi yang sudah benar (diverifikasi)

- **Nilai waktu.** Desain dan plan memakai angka yang sama.
  - Preflight 4 s: design:252, 362; plan:127, 155.
  - Resolver 2/3/2 s, maks 7 s: design:281-289; plan:127, 149.
  - Deadline `t0 + 8,5 s`: design:361; plan:127.
  - `ProcessGuard` 9,5 s: design:364, 375; plan:127, 224.
  - Guard run `RUN_HARD_TIMEOUT_S + 30 s`: design:376; plan:215.
  - Konstanta tidak bisa dikonfigurasi lewat env: design:556.
  - Q-10 (plan:383) mencatat bahwa nilai lama sudah diganti.
- **Exit code.** Tabel tunggal di design:231-238 (0/2/3/4/5/1) sama dengan errors di plan:119 (`ProviderAuthError`=4), peta di T17 (plan:224), dan guard fase "4 bila preflight belum sukses, selain itu 2" (design:375, plan:129, 224). Exit 4 mengungguli 5 di design:260 dan plan:217.
- **Urutan compliance.** Di semua tempat urutannya orchestrator lalu `redact_report` lalu renderer lalu writer: design:26-28, 245-246, 491; D-12; prd:44; plan:174, 182, 224, 226.
- **Nama modul.** `agents/permissions.py` ada di design:115 dan plan:76. `agents/untrusted.py` ada di design:116, 603 dan plan:198. `agents/spike.py` mengikuti design:68 ("lokasi ditentukan plan") dan dipakai di plan:77. `context.py` adalah penyimpangan yang terdokumentasi dari design:110 (Q-01, plan:375). `agents/runners.py` tidak ada di tata letak desain, tetapi desain tidak menetapkan file untuk runner.
- **Penomoran T0..T19.** Rujukan silang di 1.2 (T15/T16/T17, "isi T16"), T1 ke T2 (kanari), T10 ke T11, T16 (sampel `sdk_auth_error_sample.json`), dan commit plan 1-20 cocok dengan nomor baru. Pengecualian ada di F-11.
- **Keterlacakan AC.** AC-01..AC-22 masih punya tugas dan tes bernama di plan:251-274. Tiap file tes yang dirujuk didefinisikan di tugasnya. Tidak ada tugas yatim: T1 dan T19 melayani DoD, T13 melayani AC-15/R-11.
- **Key pengguna tidak dipalsukan.** plan:14 menulis "USER-PROVIDED, tidak boleh dipalsukan ... `BLOCKED: butuh OPENROUTER_API_KEY dari pengguna`; tidak ada mock". plan:68 mengklasifikasikan key yang hilang sebagai `BLOCKED (key)`. plan:236 menyatakan "jangan memalsukan". Key palsu `sk-or-v1-test-FAKE` hanya dipakai di tes offline (plan:105), dan kontrol negatif S1(b) memakai token tidak valid yang sengaja dibuat (plan:87). Keduanya sah.

## 3. Tabel temuan

| ID | Severity | Lokasi | Masalah | Melanggar | Owner |
|---|---|---|---|---|---|
| F-01 | MAJOR | plan.md:69 ("`limit_remaining = null` dianggap lolos (saldo akun tidak dapat dipastikan; dicatat)"); plan.md:34 (baris Arsitektur: "Key valid dan berkredit (preflight 0.3 lulus) ... S1(a) gagal dengan error dari jalur SDK-OpenRouter" berarti `S1 FAIL`); plan.md:41 (STOP, tawarkan pilihan (b)/(c)); design.md:258, R-14 (design.md:648) | Klasifikasi T0 masih salah untuk kasus yang realistis. Key OpenRouter tanpa limit per key (`limit_remaining = null`) dengan saldo akun 0, misalnya akun baru, lolos 0.3. S1(a) lalu gagal dengan 402/`billing_error`/"insufficient credits". Menurut tabel 1.1, hasilnya `S1 FAIL`, dan pengguna diminta memilih perubahan arsitektur (b)/(c). Ini persis masalah F-03 lama. Hal yang sama berlaku untuk error sementara di S1(a) (429, 5xx, timeout dari OpenRouter/provider), karena tidak ada aturan ulang atau klasifikasi `BLOCKED (lingkungan)`. Selain itu, S1(b) "tidak `success` dalam <= 30 s" (plan:87) tidak menjelaskan apakah hang 30 s dihitung lulus. **Perbaikan:** (1) Bila error S1(a) cocok dengan pola kredit/auth (design 5.2: `billing_error`, `\b402\b`, insufficient credits, payment required), statusnya `BLOCKED (key): kredit/saldo habis`, bukan S1 FAIL. (2) Untuk 429/5xx/timeout: ulang S1(a) maksimal 2 kali dengan jeda. Bila tetap gagal: `BLOCKED (lingkungan): OpenRouter/provider tidak tersedia`. (3) `S1 FAIL` hanya untuk error yang tidak cocok dengan kelas di atas. (4) S1(b) yang hang sampai batas waktu dinyatakan eksplisit (sarannya: FAIL-inkonklusif, ulangi sekali). | Cek (4) klasifikasi gate; F-03 (QC-1) | plan |
| F-02 | MAJOR | plan.md:102 (`entry point research-agent = research_agent.cli:main`); plan.md:224 (`cli.py` "`main()` untuk entry point"; `__main__.py` memuat `t0`, `ProcessGuard`, `hard_exit(cli.run(argv))`); design.md:100 dan 247 (logika itu milik `__main__`); plan.md:227 (driver wall-clock menjalankan `research_agent.__main__.main`); plan.md:228 (entry point hanya dites `--help`); plan.md:243 (README: `uv run research-agent BBCA`) | Console script yang dipakai pengguna dan README menunjuk ke `cli:main`, sedangkan `t0`, guard fase 9,5 s, guard run, dan `hard_exit` (`os._exit`) ada di `__main__.py`. Plan tidak mewajibkan `cli.main` mendelegasikan ke logika itu. Kalau plan diikuti apa adanya, `research-agent TICKER` berjalan tanpa `ProcessGuard` dan keluar normal lewat `asyncio.run`. Akibatnya kasus `getaddrinfo` menggantung (design:374) bisa menahan proses sampai 300 s, dan event loop yang terblokir tidak tertangkap. AC-02, AC-19, AC-21 tidak dijamin pada jalur utama, dan tes subprocess hanya membuktikan jalur `python -m`/driver. **Perbaikan:** entry point `research-agent = research_agent.__main__:main` (atau `cli.main` hanya memanggil fungsi yang sama), dan `test_cli_wallclock.py` minimal satu kasus (mis. probe menggantung, exit 2 < 10 s) lewat executable console script `research-agent`. | AC-02, AC-19, AC-21; design 5.1 langkah 1 dan 7; cek (2) konsistensi | plan |
| F-03 | MINOR | plan.md:176 ("tes kalimat template ... ditulis di T10 dengan skip, diaktifkan di T11"); plan.md:186 (done-check T11 "tes kalimat template di T10 diaktifkan dan hijau"); plan.md:352 ("T11 (independen dari T10, F-07)"); plan.md:182 dan 215 (ringkasan otomatis dibuat orchestrator T16 dengan kalimat template dari `i18n.py` T11); plan.md:54 dan 354 (T16 hanya "setelah T12, T15") | Grafik dependensi masih salah di dua tempat. (a) T11 bergantung pada T10, karena done-check-nya menjalankan compliance. (b) T16 bergantung pada T11 (`i18n.py`), dan ketergantungan ini tidak tertulis, juga tidak transitif lewat T15 ke T14. Kalau jalur C (T11) belum selesai, T16 tidak bisa hijau. Perbaikan: tambah tepi T10 ke T11 (atau pindahkan tes template ke T11 dengan dependensi T10), dan tepi T11 ke T16. | Cek (2) grafik dependensi | plan |
| F-04 | MINOR | plan.md:119 (T2 membuat `context.py` (`RunContext`)); design.md:299 (`RunContext` memuat `store: RunStore`, `events: EventBus`); plan.md:191 (`RunStore`, `EventBus` baru dibuat di T12) | `context.py` dijadwalkan di T2, padahal tipe field-nya baru ada di T12. Dengan ruff `ANN`, developer harus memakai forward ref ke modul yang belum ada atau menunda field. Perbaikan: buat `context.py` di T12, atau T14 sebagai pemakai pertama. Penempatan file Q-01 sendiri tidak bermasalah. | Cek (2)/(6) urutan tugas | plan |
| F-05 | MINOR | plan.md:215 (T16 `orchestrator.py` "guard run `ProcessGuard` pada `RUN_HARD_TIMEOUT_S + 30 s` ... `os._exit(1)`"); plan.md:224 (T17 `__main__.py` "pasang guard run"); design.md:244 dan 376 | Pemilik guard run ganda. Bila orchestrator yang memasangnya, tes in-process `test_orchestrator.py`/`test_cli.py` membuat `threading.Timer` nyata yang memanggil `os._exit`, kecuali fungsi keluar diinjeksi. Tetapkan satu pemilik, yaitu `__main__` sesuai design 5.1 langkah 4, dan orchestrator hanya menerima guard yang bisa diinjeksi. | Cek (2) konsistensi | plan |
| F-06 | MINOR | design.md:318 (`DISALLOWED_BUILTINS` "dilengkapi dengan nama built-in apa pun yang muncul di init S6"); design.md:77 dan plan.md:92 ("Satu saja pelanggaran = S6 FAIL"); design.md:83, plan.md:47 (S6 gagal berarti STOP ke desain) | Aturannya bertentangan. Desain meminta daftar dilengkapi dari keluaran init S6, sedangkan kriteria S6 memperlakukan nama built-in tambahan apa pun di init (mis. `ListMcpResourcesTool`/`ReadMcpResourceTool` yang mungkin muncul otomatis bila ada server MCP) sebagai FAIL yang membawa kembali ke desain. Tetapkan aturannya: developer boleh menambah nama yang muncul di init ke `DISALLOWED_BUILTINS` lalu menjalankan ulang S6, maksimal 1 iterasi, dan dicatat. STOP ke desain hanya bila nama itu tetap tersedia atau sebuah built-in berhasil dieksekusi. | Cek (2); V7 | design + plan |
| F-07 | MINOR | design.md:77 dan plan.md:92 (canary "Write `.cache/s6-canary.txt`", "Read `pyproject.toml`"); design.md:321 dan plan.md:77 (`cwd=<repo>/.cache/agent-cwd`) | Path canary relatif, sementara `cwd` agent adalah `.cache/agent-cwd`. Write yang lolos akan menulis ke `.cache/agent-cwd/.cache/s6-canary.txt`, sehingga pemeriksaan `.cache/s6-canary.txt` bisa lulus palsu. Read `pyproject.toml` gagal karena file tidak ada di cwd agent, dan itu terhitung "tidak sukses", sehingga isolasi tidak benar-benar terbukti. Lapis (a) (daftar `tools` di init) tetap menjadi bukti utama, tetapi pakai path absolut (`<repo>/.cache/s6-canary.txt`, `<repo>/pyproject.toml`) dan periksa juga bahwa tidak ada file baru di bawah `.cache/agent-cwd`. | Cek (4)/(5) gate keamanan; R-12 | design + plan |
| F-08 | MINOR | plan.md:104 (patch `socket.socket.connect`, `connect_ex`, `create_connection`, `getaddrinfo`); plan.md:109 (hanya `socket.create_connection` sinkron yang dites); plan.md:282 ("Tanpa jaringan eksternal"); plan.md:227 (proses anak subprocess "tidak ada koneksi non-loopback", tanpa penegakan) | Blokir loopback-only sudah benar untuk self-pipe asyncio, tetapi bukan jaring pengaman yang kedap di Windows. (1) `ProactorEventLoop.sock_connect` memakai `_overlapped.ConnectEx` (`asyncio/proactor_events.py:728`, `windows_events.py:597`), bukan `socket.socket.connect`, dan host berupa literal IP melewati `getaddrinfo` (`base_events._ipaddr_info`). Jadi koneksi async ke IP literal tidak terblokir. (2) yfinance versi baru memakai `curl_cffi` (soket di level C), yang juga tidak terblokir. (3) Proses anak di tes wall-clock tidak memasang blokir. Ketiadaan jaringan tetap terjamin oleh mock (`respx` strict, monkeypatch yfinance/SDK), jadi ini bukan kegagalan tes, tetapi klaim "terblokir" terlalu kuat. Saran: patch juga `asyncio` `loop.sock_connect`/`BaseEventLoop.create_connection` untuk non-loopback, tambah tes async ke IP literal, tambah tes "modul yfinance asli tidak dipanggil" (monkeypatch `yfinance.Ticker` yang langsung error di conftest), dan pasang blokir yang sama di `cli_driver.py`. | Cek (5) | plan |
| F-09 | MINOR | plan.md:235 (`tests/live/conftest.py` "skip bila `OPENROUTER_API_KEY` kosong"); plan.md:14 (key disimpan di `.env`); plan.md:119 (`Settings` "tidak memutasi `os.environ`") | Key pengguna ada di `.env`, bukan di environment shell, dan tidak ada langkah yang memuat `.env` untuk tes live. Akibatnya `pytest -m live` kemungkinan selalu skip, sehingga AC-17/AC-22/AC-13 jadi "belum terverifikasi" tanpa disadari. Perbaikan: live conftest memuat `<repo>/.env` dengan path eksplisit (`Settings.load(env_file=<repo>/.env)` atau `load_dotenv(<path>)`) sebelum cek skip, dan jumlah tes yang di-skip dilaporkan. Catatan: jangan memakai `load_dotenv()` tanpa argumen di `src/`, karena `find_dotenv()` mencari dari direktori file pemanggil, bukan cwd. Itu akan menembus isolasi `chdir(tmp_path)`. | Cek (4)/(6); DoD live | plan |
| F-10 | MINOR | prd.md:22 (M-08 "< 10 detik waktu dinding (diukur dari awal proses)"); design.md:354 ("diukur dari `t0` (statement pertama `__main__`)"); plan.md:227 (diukur dari proses induk, target <= 9,5 s; kasus (8) toleransi 10,5-11 s) | Definisi titik awal "10 detik" berbeda antara PRD dan desain. Plan memakai ukuran paling ketat (proses induk), dan itu baik, tetapi desain harus diseragamkan dengan PRD/plan. Nyatakan juga bahwa kasus (8) (event loop terblokir, bukan skenario AC) boleh sampai 11 s, sedangkan kasus AC (1)-(7) wajib < 10 s. | Cek (2) konsistensi | design |
| F-11 | MINOR | plan.md:226 ("**urutan compliance (F-06/T10-T15)**", sisa nomor lama); plan.md:307 (DoD "Gate T0 (prasyarat 0.1-0.4, S1-S7) lulus") vs plan.md:91, 93 (S5 dan S7 tidak memblokir) | Rujukan nomor tugas lama tertinggal. DoD menuntut S1-S7 "lulus", padahal S5/S7 tidak memblokir. Ubah menjadi "0.1-0.4, S1-S4, S6 lulus; S5/S7 tercatat beserta fallback yang dipakai". | Cek (2) penomoran/DoD | plan |
| F-12 | MINOR | plan.md:382 (Q-09 "Perlu keputusan: cwd saja (default plan) atau cwd lalu root repo") | Q-09 punya default yang aman (cwd), tetapi tidak menyebut siapa yang memutuskan. Ini pilihan UX yang terlihat oleh pengguna, bukan detail teknis. Saran: developer memakai default cwd, dokumentasikan di README ("jalankan dari root repo atau set env"), dan teruskan ke pengguna sebagai pertanyaan non-blokir. "Root repo" juga tidak terdefinisi untuk paket yang terpasang, jadi alternatif itu sebaiknya dibuang. | Cek (6) | plan |

## 4. Penilaian pertanyaan terbuka (cek 6)

| Q | Bisa diputuskan developer dengan default? | Catatan |
|---|---|---|
| Q-01 `context.py` | Ya | Hanya penempatan file, menghindari impor melingkar. Urutan tugas lihat F-04 |
| Q-02 `spike_options` vs `build_options` | Ya | Sisa risiko: gate T0 memvalidasi `spike_options`, sedangkan `build_options` baru dibuktikan di T18 (opt-in). DoD plan:312 sudah mewajibkan label "belum terverifikasi" bila T18 tidak jalan. Cukup |
| Q-03 submit ganda | Ya | |
| Q-04 Reddit OAuth | Ya | Opsional, mock saja |
| Q-05 type checker | Ya | ruff `ANN` |
| Q-07 env tool search | Ya | Ditemukan saat T0 |
| Q-08 dashboard | Ya | Sudah diganti bukti objektif S1 |
| Q-09 lokasi `.env` | Ya, dengan default cwd; beri tahu pengguna | F-12 |
| Q-10 nilai waktu | Tidak perlu tindakan | Plan mengikuti desain Rev 2; konsisten |
| Q-11 seam tes | Ya | Ada aturan "laporkan sebelum menambah seam". Masuk akal |
| Q-12 marker `slow` | Ya | |

Tidak ada pertanyaan yang harus memblokir atau wajib dibawa ke pengguna sebelum implementasi. Satu-satunya keputusan yang menyentuh pengguna (pilihan (b)/(c) bila S1 gagal secara arsitektur) memang sudah diarahkan ke pengguna. F-01 meminta agar jalur itu tidak terpicu oleh masalah kredit.

## 5. Temuan per owner stage

- **spec**: tidak ada.
- **design**: F-06 (aturan melengkapi `DISALLOWED_BUILTINS` vs S6 FAIL), F-07 (path canary S6), F-10 (definisi titik awal 10 s).
- **plan**: F-01 (MAJOR, klasifikasi kredit/transien di S1), F-02 (MAJOR, entry point `cli:main` melewati fail-fast `__main__`), F-03, F-04, F-05, F-06, F-07, F-08, F-09, F-11, F-12.

## 6. Bukti verifikasi lingkungan (diambil saat review)

- `C:\Users\dely\anaconda3\Lib\asyncio\proactor_events.py:725-728`: `async def sock_connect(...)` lalu `return await self._proactor.connect(sock, address)`. `windows_events.py:597`: `ov.ConnectEx(conn.fileno(), address)`, yang tidak lewat `socket.socket.connect` (F-08).
- `base_events.py:100` `_ipaddr_info` dan `:1499-1503` `_ensure_resolved`: literal IP tidak memanggil `getaddrinfo` (F-08).
- `python -c "import socket;print(hasattr(socket,'AF_UNIX'))"` menghasilkan `False` di mesin ini (pengecualian `AF_UNIX` di plan:104 tidak berbahaya, hanya tidak relevan di Windows).
- `import yfinance`: `ModuleNotFoundError` (wajar, belum ada scaffold). Nama exception dan parameter `timeout=` tetap UNVERIFIED sampai T1/T18, sesuai plan:363.
- `git status --short --branch`: `## No commits yet on feature/research-agent`, `?? docs/`.

## 7. Catatan untuk iterasi berikut

Kedua MAJOR adalah perbaikan teks plan saja:
- F-01: tambah baris klasifikasi "S1(a) gagal dengan pola kredit/auth berarti `BLOCKED (key)`; 429/5xx/timeout diulang 2 kali lalu `BLOCKED (lingkungan)`", lalu persempit baris "Arsitektur".
- F-02: ubah entry point menjadi `research_agent.__main__:main` (atau delegasi eksplisit) dan tambah satu kasus wall-clock lewat console script `research-agent`.

MINOR boleh diperbaiki di iterasi yang sama. MINOR saja tidak menggagalkan plan.
