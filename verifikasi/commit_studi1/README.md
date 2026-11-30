# Bahan naskah CommIT (Studi 1): kalibrasi uji versus identifikasi konfounder

Analisis eksploratori yang ditambahkan saat revisi naskah, sesudah run utama `bench_v4.py` (rencana: `RENCANA_ANALISIS_v4.md`). Analisis ini tidak termasuk rencana yang dikunci. Modul yang diimpor (`config`, `novelty`, `bench_v4`, `baseline`, `prep`, `causal`, `idhs_m0m6`, `eda`) identik dengan modul di akar repositori dan tidak diubah.

| Skrip | Isi | Keluaran | Di naskah |
|---|---|---|---|
| `revisi1/skrip/r1_bias_m1.py` | bias per himpunan penyesuaian dan M1 dengan gangguan graf ahli | `revisi1/tabel/r1_bias_m1.csv` | Tabel S3 |
| `revisi1/skrip/r2_mediator_kolider.py` | struktur dengan kolider/mediator | `revisi1/tabel/r2_mediator_kolider.csv` | Tabel S4 |
| `revisi1/skrip/r3_tipe1_icc.py` | galat tipe I uji naif vs terkoreksi per ICC | `revisi1/tabel/r3_tipe1_icc.csv` | Gambar galat tipe I |
| `revisi1/skrip/r4_diagnosis_idhs.py` | estimator, tumpang-tindih, data hilang di SDKI | `revisi1/tabel/r4_*.csv` | Bagian III.F |
| `revisi_v4/skrip/r10_graf.py` | dekomposisi invaliditas (sisi hilang/palsu), M1 dengan aturan M6 | `revisi_v4/tabel/r10_graf.csv` | Tabel S5–S6 |
| `revisi_v4/skrip/r11_overlap.py` | estimator pada populasi PS 0,05–0,95 dan ATO | `revisi_v4/tabel/r11_overlap*.csv` | Tabel S7 |
| `revisi_v4/skrip/r14_stabilitas.py` | stabilitas himpunan: bootstrap PSU-dalam-strata, B = 200 | `revisi_v4/tabel/r14_stabilitas.csv` | Tabel S8 |
| `revisi_v4/skrip/r15_gambar_arsitektur.py` | gambar arsitektur pipeline (nilai dibaca dari `config.py`) | `revisi_v4/gambar/G1_arsitektur.png` | Gambar 1 |

Menjalankan dari akar repositori, misalnya `python -u verifikasi/commit_studi1/revisi_v4/skrip/r14_stabilitas.py 200 6 sanitasi_diare pbi_diare`. Skrip ditulis untuk struktur repositori pribadi, dengan dua padanan:
- `hasil/benchmark_v4/per_rep.csv` = `luaran/benchmark_v4/per_rep.csv` (isinya identik);
- path `naskah/01 Resti/...` di docstring = folder ini.

r4, r11, dan r14 membutuhkan mikrodata SDKI 2017 (`python main.py prep`), yang tidak disertakan karena lisensi DHS Program. Semua tabel di sini berisi hasil agregat, bukan data per individu.
