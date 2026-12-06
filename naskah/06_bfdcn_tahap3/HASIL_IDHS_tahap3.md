# Hasil IDHS BFDCN tahap 3 (PROTOKOL_tahap3_v1.md bagian 5)

Dijalankan 6 Desember 2026 setelah atestasi Bitcoin stempel manifest diverifikasi (blok 978921, merkle root
364431b5…a374 dicocokkan dengan mempool.space) dan hash kesembilan berkas manifest dicek ulang (semua OK).
Sumber: `hasil/bfdcn/tahap3/<analisis>/sensitivitas_e.csv` (`python main.py bfdcn3_sens`).
Aturan bagian 5 tidak dikodekan di skrip analisis; rasio di bawah dihitung langsung dari berkas sumber.

## Aturan keputusan sanitasi_diare

Kesimpulan "efek sanitasi pada wilayah overlap lebih kecil daripada ATE" hanya dinyatakan bila rasio
θ̂_h / AIPW pangkas 1–99 ≤ 2/3 pada ketiga model propensitas.

| Model propensitas | Status | θ̂_h [CI 95%] | AIPW pangkas 1–99 [CI 95%] | Rasio | ≤ 2/3 | Porsi | ê > 0,95 |
|---|---|---|---|---|---|---|---|
| RFF + linear | sudah teramati | −0,0213 [−0,0445; 0,0020] | −0,0466 [−0,0836; −0,0097] | 0,456 | ya | 72,0% | 25,8% |
| Logistik efek utama (CommIT) | konfirmatori | −0,0266 [−0,0479; −0,0053] | −0,0343 [−0,0569; −0,0118] | 0,774 | tidak | 79,6% | 18,0% |
| Spline natural df 4 (DML CommIT) | konfirmatori | −0,0251 [−0,0463; −0,0039] | −0,0316 [−0,0566; −0,0067] | 0,793 | tidak | 76,9% | 21,1% |

**Putusan: TIDAK DIDUKUNG.** Selisih antara efek pada wilayah overlap dan ATE **bergantung model**. Rasio yang
besar (0,456) hanya muncul pada model RFF, yang sudah teramati sebelum penguncian.

## Catatan eksploratif (tidak diprarencanakan)

- θ̂_h sanitasi_diare stabil lintas model propensitas (−0,021 s.d. −0,027), sedangkan ATE AIPW berubah lebih besar
  (−0,032 s.d. −0,047). Pada model logistik dan spline, CI θ̂_h tidak memuat nol.
- sanitasi_diare_ctps menunjukkan pola yang sama: θ̂_h −0,021/−0,027/−0,024, AIPW −0,047/−0,033/−0,031.
- PBI (pbi_diare, pbi_diare_biaya, pbi_neonatal): overlap baik (ê > 0,95 = 0%; porsi 95–99%), sehingga θ̂_h ≈ ATE
  pada ketiga model.
- fasilitas_neonatal: ê > 0,95 sebesar 35–44%, porsi 56–64%; semua estimasi sekitar nol. Tetap dibaca sebagai
  asosiasi tersesuaikan (confounder laten, bagian 5 butir 3).
