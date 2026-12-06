# Protokol konfirmatori BFDCN tahap 3 (bobot overlap fuzzy), versi 1

Status: versi final untuk penguncian (6 Desember 2026). Protokol berlaku sejak MANIFEST_TAHAP3.txt yang memuat hash
berkas ini distempel OpenTimestamps; run konfirmatori dimulai hanya setelah atestasi Bitcoin stempel itu diverifikasi.

Dokumen teori: Claude Docs "BFDCN Tahap 3: Bobot Overlap Fuzzy — Teori dan Protokol Simulasi"
(https://claude.ai/artifact/RPMccjiToiGJJPVBq1oDeN). Kode: `bfdcn_overlap.py` (prototipe tahap 3), memakai
`bfdcn.py` (nuisance posterior, lipatan, SE desain), `novelty.py` (desain survei), dan `config.py` (benih, pemangkasan).

## 1. Riwayat sebelum penguncian (pengungkapan)

Sebelum protokol ini ditulis, analisis berikut sudah dijalankan dan hasilnya sudah dilihat penulis:

- Simulasi eksploratif R = 200, skenario "sedang" (= koefisien S1) dan "buruk" (= koefisien S2), di
  `hasil/bfdcn/tahap3/simulasi_sedang/` dan `simulasi_buruk/`, dengan benih berbeda dari benih konfirmatori.
- Uji pendahuluan 20 replikasi yang memicu penambahan suku linear pada kernel nuisance (RFF saja: bias +0,012 s.d. +0,017).
- Analisis IDHS 2017 keenam analisis dengan model propensitas RFF + linear (`hasil/bfdcn/tahap3/<analisis>/estimasi.csv`).

Akibatnya, bagian IDHS dengan model RFF + linear **tidak buta** dan dilaporkan sebagai analisis yang telah ditetapkan
tetapi sudah teramati. Bagian konfirmatori adalah simulasi S1–S5 (benih baru) dan sensitivitas model propensitas
logistik dan spline pada IDHS (belum dijalankan).

Kekuatan konfirmatori tidak sama di semua skenario. S1 dan S2 memakai koefisien yang sama dengan skenario eksploratif,
sehingga walaupun datanya baru, hasilnya dapat diduga dari simulasi eksploratif; S1–S2 karena itu konfirmatori dengan
kekuatan sedang. S3, S4, dan S5 belum pernah dijalankan dengan R yang bermakna (hanya uji kode 2–3 replikasi yang
keluarannya dihapus) dan merupakan uji konfirmatori penuh, bersama sensitivitas IDHS logistik dan spline.

## 2. Estimand, estimator, dan pengaturan tetap

- Estimand: θ_h = E[w_h(η(X)) τ(X)] / E[w_h(η(X))], w_h(η) = Φ((η_hi − η)/h) − Φ((η_lo − η)/h), η_lo = logit α, η_hi = −η_lo.
- Pengaturan utama: **α = 0,05; h = 0,5; varian posterior** (s = √(σ̂² + h²)).
- Nuisance: kernel linear + RBF (RFF D = 300 + kovariat mentah), S = 200 sampel posterior, prior logit C = 4,
  cross-fitting K = 5 lipatan PSU-dalam-strata. Propensitas utama: RFF + linear.
- Estimator: satu langkah fungsi pengaruh dengan suku w′(e)(T − e)(τ − θ); SE linearisasi desain; CI t(df), df = #PSU − #strata.
- Pembanding (nuisance sama): AIPW tanpa pangkas; AIPW pangkas persentil 1–99 (CommIT v4); trimming Crump [α, 1 − α];
  bobot overlap e(1 − e) (ATO); tahap 3 h tetap.
- Breunig, Liu & Yu (2025): **dikeluarkan** karena implementasinya (prior GP yang disesuaikan propensitas + koreksi
  posterior) tidak tersedia sebelum penguncian (keputusan penulis, 6 Desember 2026). Dibahas sebagai pembanding
  teoretis terdekat, bukan pembanding empiris.

## 3. Skenario simulasi (R = 500 per skenario)

Data: 5 kovariat (x5 biner), 20 unit per PSU, 20 strata, bobot sampling seragam. Efek bersyarat τ = 0,6 + 0,4·x1 (logit).

| Kode | logit e | Outcome (logit dasar) | Efek acak PSU | n |
|---|---|---|---|---|
| S1 | 1,5x1 − 1,2x2 + 1,0x3 + 0,5 | −1 + 0,5x1 + 0,4x2 − 0,3x4 + 0,3x5 | – | 4.000 |
| S2 | 2,5x1 − 2,0x2 + 1,5x3 + 0,5 | sama dengan S1 | – | 4.000 |
| S3 | sama dengan S2 | −1,2 + 0,5(x1² − 1) + 0,6 sin(1,5x2) + 0,4x3x4 + 0,3x5 | – | 4.000 |
| S4 | sama dengan S2 | sama dengan S1 + u_PSU | u ~ N(0; 0,5²) pada outcome | 4.000 |
| S5 | sama dengan S2 | sama dengan S1 | – | 2.000 |

Nilai benar tiap estimand dihitung Monte Carlo (2 juta titik) dalam fungsi `nilai_benar`. Benih skenario:
`[2017, crc32("bfdcn3:simulasi:<kode>")]`. Sensitivitas sekunder (S2 saja): α ∈ {0,05; 0,10} × h ∈ {0,25; 0,5; 1,0},
varian posterior; dilaporkan apa adanya dan tidak dipakai untuk memilih α atau h.

## 4. Hipotesis dan aturan keputusan

Dihitung oleh `skrip/analisis_tahap3.py` dari `per_rep.csv` (T3P = tahap 3 posterior, T3H = tahap 3 h tetap).

| Kode | Hipotesis | Aturan keputusan |
|---|---|---|
| H1 | T3P valid | cakupan CI 95% di [93%; 97%] pada S1–S5 |
| H2 | T3P lebih tepat daripada Crump | RMSE(T3P)/RMSE(Crump) dengan batas atas CI 95% bootstrap berpasangan (B = 2.000, resampel replikasi, benih 20261206) < 1 pada S2, S3, S4 |
| H3 | T3P jauh lebih stabil daripada AIPW CommIT | RMSE(T3P) ≤ 0,5 × RMSE(AIPW pangkas 1–99) pada S2–S5 |
| H4 | Bias T3P dapat diabaikan | \|bias\| < 0,25 × SD pada S1–S5 |
| H5 | T3P lebih baik daripada T3H | eksploratif; rasio RMSE dan CI bootstrap dilaporkan tanpa putusan |

Klaim "lebih unggul daripada trimming" hanya dibuat bila H1 dan H2 didukung. Hipotesis yang gagal dilaporkan sebagai
keterbatasan, tanpa mengubah α, h, skenario, atau aturan.

## 5. Analisis IDHS yang ditetapkan

1. Utama: keenam analisis, α = 0,05, h = 0,5, varian posterior, propensitas RFF + linear (sudah teramati, lihat bagian 1).
2. Sensitivitas model propensitas (konfirmatori, belum dijalankan): logistik efek utama (CommIT) dan spline natural df 4
   (DML CommIT), dengan model outcome tetap. Dilaporkan θ̂_h, CI, porsi, dan % ê > 0,95 per model.
   Kesimpulan "efek sanitasi pada wilayah overlap lebih kecil daripada ATE" hanya dinyatakan bila pada ketiga model
   rasio θ̂_h / AIPW pangkas 1–99 (keduanya dari model propensitas yang sama) untuk sanitasi_diare ≤ 2/3; bila tidak,
   dilaporkan sebagai bergantung model.
3. fasilitas_neonatal tetap dibaca sebagai asosiasi tersesuaikan (confounder laten).

## 6. Urutan kerja dan perintah

1. Commit kode; buat manifest: `python naskah/06_bfdcn_tahap3/skrip/buat_manifest.py`.
2. Stempel: `E:\app_dhs\alat\otsvenv\Scripts\python.exe E:\app_dhs\alat\ots_jalan.py stamp naskah/06_bfdcn_tahap3/MANIFEST_TAHAP3.txt`.
3. Tunggu dan verifikasi atestasi Bitcoin (`ots upgrade`, lalu `ots info` memuat BitcoinBlockHeaderAttestation).
4. Simulasi: `python main.py bfdcn3_sim` (S1–S5, ±3 jam).
5. Putusan: `python naskah/06_bfdcn_tahap3/skrip/analisis_tahap3.py` → HASIL_tahap3.md, putusan_tahap3.csv.
6. IDHS: `python main.py bfdcn3_sens` → `hasil/bfdcn/tahap3/<analisis>/sensitivitas_e.csv`.

## 7. Larangan setelah penguncian

Tidak mengubah berkas di manifest, α, h, skenario, metode, R, benih, atau aturan keputusan; tidak menjalankan ulang
dengan benih lain; tidak membuang replikasi yang gagal (replikasi gagal dicatat). Setiap penyimpangan dicatat di
CATATAN_DEVIASI.md dengan tanggal, alasan, dan dampaknya.
