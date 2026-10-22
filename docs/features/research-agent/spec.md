# Spesifikasi Fungsional: Stock/Crypto Research Agent (Multi-Agent)

Proyek standalone (bukan bagian dari Gen21). Standar ringan: user story, AC testable, scope, pertanyaan terbuka.

Revisi 2 (2026-10-22): jawaban pengguna untuk Q-01 sampai Q-05 dimasukkan; Q-06 sampai Q-08 diterima sebagai asumsi tercatat. Tidak ada pertanyaan yang memblokir.

## 1. Ringkasan

Pemilik repo ingin riset saham dan kripto yang dikerjakan beberapa agent terpisah: berita, teknikal, fundamental, dan sentimen. Satu agent supervisor menggabungkan hasilnya menjadi satu laporan Markdown. Tujuan utama proyek adalah belajar orkestrasi multi-agent dengan Claude Agent SDK, jadi cakupan dijaga kecil dan bisa dijalankan lokal lewat CLI. Akses LLM memakai API OpenRouter, bukan API key Anthropic langsung. Hasil akhirnya adalah laporan riset berbahasa Indonesia (opsi Inggris) yang bersifat informasi saja, bukan nasihat keuangan.

## 2. Produk dan pemakai

- Platform: aplikasi CLI lokal berbahasa Python (keputusan pengguna), dijalankan di mesin pemilik repo.
- Peran: satu peran, yaitu "peneliti" (pemilik repo, orang IT berbahasa Indonesia). Tidak ada login atau multi-user.
- Sistem pemakai: terminal dan file Markdown. Tidak ada sistem lain yang mengonsumsi.
- Framework orkestrasi: Claude Agent SDK (pilihan pengguna; 1 supervisor + 4 subagent spesialis).
- Akses LLM: lewat OpenRouter, kunci dibaca dari `OPENROUTER_API_KEY` (environment atau `.env`). Bukan `ANTHROPIC_API_KEY` langsung dan bukan langganan Claude.

## 3. User stories

- US-01: Sebagai peneliti, saya ingin memasukkan satu ticker (saham IDX, saham US, atau kripto) lewat CLI, agar saya mendapat laporan riset tanpa mengumpulkan data manual.
- US-02: Sebagai peneliti, saya ingin agent berita merangkum berita terbaru aset tersebut, agar saya tahu katalis dan risiko terkini.
- US-03: Sebagai peneliti, saya ingin agent teknikal menghitung indikator dasar dan menjelaskan kondisi tren, agar saya paham posisi harga.
- US-04: Sebagai peneliti, saya ingin agent fundamental merangkum metrik keuangan (saham) atau metrik on-chain/pasar (kripto), agar saya menilai kualitas aset.
- US-05: Sebagai peneliti, saya ingin agent sentimen merangkum suasana pasar dari sumber publik, agar saya melihat persepsi pelaku pasar.
- US-06: Sebagai peneliti, saya ingin supervisor menggabungkan keempat hasil menjadi satu laporan Markdown yang konsisten, agar mudah dibaca dan disimpan.
- US-07: Sebagai peneliti, saya ingin tetap mendapat laporan parsial jika satu spesialis atau sumber data gagal, agar satu kegagalan tidak membuang seluruh hasil.
- US-08: Sebagai peneliti, saya ingin memilih bahasa laporan (Indonesia default, atau Inggris), agar sesuai kebutuhan.
- US-09: Sebagai peneliti, saya ingin setiap laporan memuat disclaimer riset-saja dan sumber data, agar tidak salah dipakai sebagai nasihat dan bisa diverifikasi.
- US-10: Sebagai pembelajar orkestrasi, saya ingin melihat log langkah per agent (mulai, selesai, gagal, durasi), agar saya paham alur supervisor dan subagent.

## 4. Acceptance criteria

- AC-01 (US-01): Given ticker valid (mis. `BBCA`, `BBCA.JK`, `AAPL`, `BTC`), When CLI dijalankan dengan ticker itu, Then file Markdown laporan dibuat di folder output dan path-nya dicetak di terminal.
- AC-02 (US-01): Given ticker tidak dikenal, When CLI dijalankan, Then CLI berhenti dengan pesan error jelas dan kode keluar non-nol dalam 10 detik, tanpa memanggil keempat spesialis.
- AC-03 (US-01): Given input ticker, When tipe aset belum disebut, Then sistem menentukan tipe (saham IDX, saham US, kripto) dan menuliskannya di header laporan; pengguna dapat menimpanya dengan opsi `--type`.
- AC-04 (US-02): Given berita tersedia, When agent berita selesai, Then bagiannya memuat minimal 3 butir berita (jika ada) dengan judul, tanggal, dan URL sumber, dari 7 hari terakhir (asumsi).
- AC-05 (US-03): Given data harga historis tersedia, When agent teknikal selesai, Then bagiannya memuat nilai SMA 50/200, RSI 14, dan MACD yang dihitung dari data, bukan dikarang model, plus periode data yang dipakai.
- AC-06 (US-04): Given data fundamental tersedia, When agent fundamental selesai, Then bagian saham memuat minimal P/E, EPS, market cap, dan pertumbuhan pendapatan; bagian kripto memuat market cap, suplai beredar, dan volume 24 jam. Metrik yang tidak tersedia ditulis "tidak tersedia", bukan ditebak.
- AC-07 (US-05): Given sumber sentimen tersedia, When agent sentimen selesai, Then bagiannya memuat label (positif/netral/negatif), dasar penilaian, dan jumlah item yang dianalisis.
- AC-08 (US-06): Given keempat spesialis selesai, When supervisor menyusun laporan, Then laporan memuat bagian: Ringkasan, Berita, Teknikal, Fundamental, Sentimen, Sumber data, Disclaimer, dalam urutan tetap.
- AC-09 (US-06): Given hasil spesialis saling bertentangan (mis. teknikal bullish, sentimen negatif), When supervisor merangkum, Then ringkasan menyebut ketidaksesuaian itu secara eksplisit dan tidak memberi perintah beli/jual.
- AC-10 (US-07): Given satu spesialis gagal atau timeout, When run berjalan, Then laporan tetap dibuat, bagian terkait berisi pesan "gagal: <alasan singkat>", header menandai laporan "PARSIAL", dan kode keluar adalah 0.
- AC-11 (US-07): Given semua spesialis gagal, When run berjalan, Then tidak ada laporan dibuat, error dicetak, dan kode keluar non-nol.
- AC-12 (US-07): Given satu panggilan data eksternal gagal sementara, When agent memanggilnya, Then dicoba ulang maksimal 2 kali sebelum dianggap gagal.
- AC-13 (US-08): Given opsi `--lang en`, When laporan dibuat, Then seluruh teks naratif dan judul bagian berbahasa Inggris; tanpa opsi, berbahasa Indonesia. Identifier, ticker, dan angka tidak diterjemahkan.
- AC-14 (US-09): Given laporan apa pun (penuh atau parsial), When dibuat, Then disclaimer "bukan nasihat keuangan, hanya riset informasi" muncul di bagian atas dan bawah, serta daftar sumber data dengan waktu pengambilan.
- AC-15 (US-09): Given laporan dibuat, When dibaca, Then tidak ada kalimat rekomendasi tindakan langsung ("beli", "jual", "tahan") dan tidak ada target harga sebagai janji; sistem tidak memiliki fungsi eksekusi order.
- AC-16 (US-10): Given run berjalan, When setiap agent mulai/selesai/gagal, Then satu baris log dengan nama agent, status, dan durasi tercetak (verbose default, dapat dimatikan dengan `--quiet`).
- AC-17 (NFR): Given koneksi normal, When run penuh untuk satu ticker, Then selesai dalam 180 detik (asumsi, target lunak), dan keempat spesialis dijalankan paralel, bukan berurutan.
- AC-18 (US-01): Given input `BBCA` dan `BBCA.JK`, When tanpa `--type`, Then keduanya diperlakukan sebagai saham IDX yang sama dan laporan mencatat ticker kanonik `BBCA.JK`; Given `BBCA` ambigu dengan simbol di bursa lain, Then `--type idx|us|crypto` menentukan hasilnya dan header menampilkan tipe yang dipakai.
- AC-19 (US-01): Given ticker kripto di luar top 100 CoinGecko, When CLI dijalankan tanpa `--type` yang cocok, Then CLI berhenti dengan pesan "di luar cakupan (top 100)" dan kode keluar non-nol, tanpa memanggil spesialis.
- AC-20 (US-05): Given tipe aset saham IDX, When agent sentimen berjalan, Then penilaian hanya berasal dari berita; Given kripto, Then Fear & Greed Index disertakan. Given sumber ber-key (mis. Reddit) tanpa key terkonfigurasi, Then sumber itu dilewati dan dicatat "tidak dipakai: key tidak ada", bukan dianggap kegagalan.
- AC-21 (NFR): Given `OPENROUTER_API_KEY` tidak ada atau ditolak, When CLI dijalankan, Then CLI berhenti dalam 10 detik dengan pesan yang menyebut variabel yang hilang (tanpa menampilkan nilai kunci) dan kode keluar non-nol.
- AC-22 (NFR): Given run selesai, When ringkasan akhir dicetak, Then memuat total token dan estimasi biaya USD; biaya diambil dari data pemakaian OpenRouter bila tersedia, jika tidak, dari estimasi token x harga model dan diberi label "estimasi".

## 5. Kebutuhan non-fungsional

- Latensi: total run satu ticker target di bawah 180 detik, target lunak (asumsi diterima); per spesialis timeout 60 detik (asumsi).
- Biaya: target di bawah USD 0,50 per laporan, target lunak (asumsi diterima), diukur dari data pemakaian OpenRouter bila tersedia (lihat AC-22); model spesialis dapat lebih murah daripada supervisor. Model dipilih lewat slug OpenRouter; harga per model berbeda dan harus dicatat di desain.
- Volume: pemakaian pribadi, satu run pada satu waktu, sekitar puluhan laporan per hari paling banyak (asumsi).
- Tenant isolation: tidak berlaku (single user lokal).
- Retensi data: laporan disimpan sebagai file lokal tanpa batas waktu; cache data mentah opsional, maksimal 24 jam (asumsi).
- Keamanan: `OPENROUTER_API_KEY` dan key data lain dibaca dari environment variable atau `.env` yang di-gitignore; tidak pernah ditulis ke laporan atau log.
- Determinisme: angka teknikal dihitung kode, bukan oleh LLM.
- Platform: berjalan di Windows tanpa GPU.

## 6. Scope

In scope:
- CLI satu ticker per run, output Markdown ke folder lokal (Python).
- Supervisor + 4 subagent (berita, teknikal, fundamental, sentimen) dengan Claude Agent SDK, LLM lewat OpenRouter.
- Saham IDX (`BBCA` atau `BBCA.JK`), saham US, dan kripto top 100 CoinGecko.
- Bahasa laporan Indonesia dan Inggris.
- Laporan parsial saat sebagian gagal, log langkah agent, disclaimer.
- Sumber data tanpa key atau key gratis saja.

Out of scope:
- Eksekusi trade, koneksi broker/exchange, manajemen portofolio.
- Rekomendasi beli/jual, target harga, sinyal trading otomatis.
- Backtesting, alert/real-time streaming, penjadwalan.
- UI web, bot chat, multi-user, autentikasi.
- Perbandingan banyak ticker dalam satu laporan (kandidat fase berikutnya).
- Kripto di luar top 100, sumber sentimen berbayar (X/Twitter berbayar dll.), format output selain Markdown.
- Fine-tuning model, deployment cloud.
- Implementasi dengan LangGraph/CrewAI (hanya Claude Agent SDK).
- API key Anthropic langsung atau login langganan Claude sebagai jalur akses.

## 7. Keterkaitan

- Tidak ada modul, kontrak, atau data milik Gen21 yang disentuh.
- Bergantung pada layanan eksternal: OpenRouter API (inferensi LLM, butuh `OPENROUTER_API_KEY`), sumber data harga/fundamental/berita/sentimen.
- Asumsi sumber data (belum dikunci, desain yang memilih): yfinance atau setara untuk harga dan fundamental saham IDX/US (tanpa key, tidak resmi); CoinGecko API publik untuk kripto (tier gratis, key demo opsional); RSS/Google News atau sumber berita publik; Fear and Greed Index untuk kripto; Reddit read-only hanya bila key gratis tersedia. Sentimen IDX dari berita saja. Sumber yang wajib key ditandai di desain.
- Inferensi AI: ya, via OpenRouter (bukan lokal). GPU: tidak perlu. Media klien: tidak ada.

## 8. Risiko dan blocker

- Risiko hukum/kepatuhan: konten dapat dikira nasihat keuangan. Mitigasi: disclaimer wajib (AC-14) dan larangan rekomendasi (AC-15).
- Kualitas dan keandalan sumber gratis: yfinance tidak resmi dan dapat berubah/diblokir; data IDX kadang tidak lengkap; rate limit CoinGecko. Mitigasi: retry, laporan parsial, label "tidak tersedia".
- Halusinasi LLM pada angka keuangan. Mitigasi: angka berasal dari tool/kode, LLM hanya merangkum; sumber dicantumkan.
- Ketentuan penggunaan sumber (scraping berita/media sosial). Mitigasi: pakai API/RSS resmi, simpan hanya judul, ringkasan, dan URL.
- Biaya token bila prompt berita/sentimen besar. Mitigasi: batasi jumlah item dan cetak estimasi biaya.
- KENDALA / RISIKO UTAMA (baru): Claude Agent SDK dirancang untuk model Anthropic, sedangkan akses diputuskan lewat OpenRouter. Hal yang HARUS diverifikasi pada tahap desain (belum terbukti bekerja):
  1. SDK dapat diarahkan ke endpoint OpenRouter yang kompatibel Anthropic (override base URL dan token auth lewat environment), tanpa memerlukan `ANTHROPIC_API_KEY` asli.
  2. Model ID memakai slug OpenRouter, bukan ID Anthropic; slug dan ketersediaannya harus dicek.
  3. Tool-calling dan perilaku subagent berjalan benar dengan model yang dipilih, terutama bila bukan model Anthropic (format tool call, streaming, batas konteks bisa berbeda).
  4. Pelaporan token/biaya dari SDK dapat tidak akurat pada jalur ini; cadangan: baca data pemakaian OpenRouter (AC-22).
  Fallback yang wajib dinyatakan desain bila SDK tidak bisa memakai OpenRouter: (a) pakai model Anthropic lewat OpenRouter bila hanya model non-Anthropic yang bermasalah; (b) bila SDK sama sekali tidak kompatibel, orkestrasi supervisor/subagent dibangun sendiri di atas klien OpenAI-compatible OpenRouter dengan pola yang sama (keputusan ini dikembalikan ke pengguna karena mengubah tujuan belajar Agent SDK); (c) atau pengguna menyediakan key Anthropic langsung. Hasil verifikasi dicatat di dokumen desain sebelum implementasi.
- Ketergantungan pada pihak ketiga tambahan (OpenRouter): ketersediaan, rate limit, dan kebijakan data prompt; data yang dikirim hanya data publik pasar, tanpa data pribadi.
- Blocker keras: tidak ada untuk spesifikasi ini. Kelayakan jalur OpenRouter + Agent SDK adalah gerbang verifikasi desain, bukan blocker spesifikasi.

## 9. Feature flag usulan

Tidak diperlukan untuk aplikasi CLI standalone. Jika tetap ingin: `FEATURE_RESEARCH_AGENT` (tidak direkomendasikan).

## 10. Pertanyaan terbuka dan keputusan

Tidak ada pertanyaan terbuka yang memblokir. Status tiap pertanyaan:

- Q-01 (SELESAI, jawaban pengguna): Akses LLM lewat API OpenRouter (`OPENROUTER_API_KEY`), bukan key Anthropic langsung atau langganan Claude. Dampak tercatat di bagian 5, 7, dan 8; verifikasi kelayakan dan fallback menjadi item wajib desain.
- Q-02 (SELESAI, jawaban pengguna): Python.
- Q-03 (SELESAI, jawaban pengguna): Sumber sentimen tanpa key atau key gratis saja: Fear and Greed Index (kripto), berita/RSS, Reddit read-only hanya bila key gratis tersedia; sentimen IDX dari berita saja (AC-20).
- Q-04 (SELESAI, jawaban pengguna): Kripto = top 100 CoinGecko (AC-19).
- Q-05 (SELESAI, jawaban pengguna): Ticker IDX diterima sebagai `BBCA` maupun `BBCA.JK`, `--type` menyelesaikan ambiguitas (AC-18).
- Q-06 (ASUMSI DITERIMA, tidak dijawab): USD 0,50 per laporan dan 180 detik sebagai target lunak, bukan pemblokir.
- Q-07 (ASUMSI DITERIMA, tidak dijawab): Laporan disimpan di `reports/<TICKER>_<YYYYMMDD-HHMM>.md`, folder di-gitignore.
- Q-08 (ASUMSI DITERIMA, tidak dijawab): Output hanya Markdown (tanpa JSON/HTML).
