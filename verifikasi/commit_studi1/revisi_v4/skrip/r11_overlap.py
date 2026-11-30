"""Review CommIT v3 (28-11-2026) M7 - estimator aplikasi IDHS 2017 pada populasi tumpang-tindih (EKSPLORATIF).

Pertanyaan: apakah selisih AIPW vs g-computation berasal dari misspesifikasi model hasil atau dari positivitas?
  A. Sampel penuh (ulang r4): angka acuan.
  B. Populasi tumpang-tindih: kelahiran dengan skor kecenderungan (model efek utama, tanpa pemangkasan, sampel penuh)
     di [0,05; 0,95]. Semua model (kecenderungan dan hasil) di-fit ulang pada subsampel itu. Estimandnya berubah
     menjadi ATE pada populasi tumpang-tindih.
  C. Bobot tumpang-tindih (ATO; bobot survei x (1 - e) untuk T = 1 dan x e untuk T = 0) pada sampel penuh.
Himpunan penyesuaian = DAG ahli. CI: bootstrap PSU-dalam-strata (B kali), subsampel tetap; AIPW cross-fitting memakai
linearisasi desain. Fungsi estimator diambil apa adanya dari revisi1/skrip/r4_diagnosis_idhs.py.
Pakai:  python -u "naskah/01 Resti/revisi_v4/skrip/r11_overlap.py" [B]
Keluaran: naskah/01 Resti/revisi_v4/tabel/r11_overlap.csv"""
import os
import sys
import zlib
from pathlib import Path

import numpy as np
import pandas as pd

AKAR = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(AKAR))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "revisi1/skrip"))
import r4_diagnosis_idhs as R4  # noqa: E402  (melakukan os.chdir(AKAR))
import config as C  # noqa: E402
import novelty as N  # noqa: E402
import prep  # noqa: E402
import bench_v4 as B4  # noqa: E402

KELUAR = Path(__file__).resolve().parents[1] / "tabel"
KELUAR.mkdir(parents=True, exist_ok=True)
BATAS = (0.05, 0.95)


def ato(d, X):
    t, y, w = d['T'].values, d['Y'].values, d.bobot.values
    e = R4.ps_model(d, X, trim=False)
    a, b = w * t * (1 - e), w * (1 - t) * e
    return float((a * y).sum() / a.sum() - (b * y).sum() / b.sum())


def estimasi(d, Z, nama, populasi, Bn):
    ds = N.Desain(d)
    rng = lambda k: np.random.default_rng([C.SEED, zlib.crc32(f"r11|{nama}|{populasi}|{k}".encode())])
    out = []

    def tambah(label, fn, ci=None):
        rd = fn(d)
        lo, hi = ci if ci is not None else R4.boot(d, fn, Bn, rng(label))
        out.append(dict(analisis=nama, populasi=populasi, estimator=label, n=len(d), RD=rd, RD_lo=lo, RD_hi=hi))
        print(f"  [{populasi}] {label:52s} {rd:+.4f} [{lo:+.4f}; {hi:+.4f}]", flush=True)

    st, bs = (lambda x: R4.standar(x, Z)), (lambda x: R4.basis(x, Z))
    tambah("g-computation, main effects", lambda x: R4.gcomp(x, st(x), False))
    tambah("g-computation, T x Z interactions", lambda x: R4.gcomp(x, st(x), True))
    tambah("g-computation, splines + interactions", lambda x: R4.gcomp(x, bs(x), True))
    tambah("IPW, main-effects propensity", lambda x: R4.ipw(x, R4.ps_model(x, st(x))))
    tambah("AIPW, no cross-fitting, main effects", lambda x: R4.aipw_nocf(x, st(x), st(x), False))
    r = B4.aipw(d, list(Z), ds, d.bobot.values, 5, np.random.default_rng([C.SEED, zlib.crc32(nama.encode())]))
    tambah("AIPW, cross-fitted, main effects (as M0-M6)", lambda x: r[0], ci=(r[2], r[3]))
    r2 = R4.aipw_cf(d, R4.basis(d, Z), ds, np.random.default_rng([C.SEED, zlib.crc32(nama.encode())]), interaksi=True)
    tambah("AIPW, cross-fitted, splines + interactions", lambda x: r2[0], ci=(r2[2], r2[3]))
    if populasi == "full":
        tambah("Overlap weights (ATO), main-effects propensity", lambda x: ato(x, st(x)))
    return out


def main():
    Bn = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[v] = "1"
    df = prep.load()
    hasil, ring = [], []
    for nama in ("sanitasi_diare", "pbi_diare"):
        d, Z, T, Y = R4.sampel(df, nama)
        d = d.rename(columns={T: 'T', Y: 'Y'}).reset_index(drop=True)
        e = R4.ps_model(d, R4.standar(d, Z), trim=False)
        m = (e >= BATAS[0]) & (e <= BATAS[1])
        t = d['T'].values
        ring.append(dict(analisis=nama, n=len(d), n_tumpang=int(m.sum()), buang_T1=int((~m & (t == 1)).sum()),
                         buang_T0=int((~m & (t == 0)).sum()), pct_buang=float((~m).mean() * 100)))
        print(nama, ring[-1], flush=True)
        hasil += estimasi(d, Z, nama, "full", Bn)
        dt = d[m].reset_index(drop=True)
        hasil += estimasi(dt, Z, nama, "overlap [0.05, 0.95]", Bn)
    pd.DataFrame(hasil).to_csv(KELUAR / "r11_overlap.csv", index=False)
    pd.DataFrame(ring).to_csv(KELUAR / "r11_overlap_sampel.csv", index=False)


if __name__ == "__main__":
    main()
