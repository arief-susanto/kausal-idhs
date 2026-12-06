# Catatan deviasi BFDCN tahap 3

Setiap penyimpangan dari PROTOKOL_tahap3_v1.md setelah penguncian dicatat di sini: tanggal, apa yang berubah, alasan,
dan dampaknya terhadap putusan.

| Kode | Tanggal | Perubahan | Alasan | Dampak |
|---|---|---|---|---|
| – | – | belum ada | – | – |

## Catatan teknis (bukan deviasi)

| Kode | Tanggal | Catatan | Dampak |
|---|---|---|---|
| T1 | 6 Desember 2026 | Hash di MANIFEST_TAHAP3.txt dihitung dari byte di salinan kerja Windows (git core.autocrlf=true): PROTOKOL_tahap3_v1.md, novelty.py, config.py, main.py, dan requirements-lock.txt berakhiran CRLF; empat berkas lain berakhiran LF. Manifest sendiri dan berkas arsip_hasil/ berakhiran CRLF. Git menormalkan semuanya ke LF, sehingga salinan di GitHub (commit 65603ac) tidak cocok byte demi byte dengan hash. Ditambahkan .gitattributes (-text) agar manifest dan arsip_hasil/ disimpan apa adanya, serta skrip/verifikasi_manifest.py yang mencocokkan hash dengan toleransi akhir baris. | Tidak ada pada isi: selain akhir baris, kesembilan berkas identik dengan manifest (diverifikasi pada berkas yang diunduh dari GitHub). Berkas manifest, protokol, kode, dan putusan tidak diubah. |
