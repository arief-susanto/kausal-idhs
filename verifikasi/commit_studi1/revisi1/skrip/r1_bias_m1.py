"""Revisi 1 RESTI (review RIhart A2, A4) - analisis EKSPLORATIF di luar rencana terkunci rencana-v4.

Untuk setiap replikasi sel ICC heterogen benchmark v4 (2.400 replikasi):
  1. Data dibangkitkan ulang PERSIS seperti bench_v4.satu (benih dan urutan pemanggilan rng sampai bangkit() sama),
     jadi graf benar, data, dan RD benar identik dengan baris di per_rep.csv.
  2. Variasi gangguan DAG ahli M1: 0%, 10%, 20%, 30% panah diganti. Semua variasi memakai salinan rng pada keadaan
     yang sama dengan pemanggilan perturbasi() asli, sehingga M1 30% harus identik dengan M1 di per_rep.csv (validasi).
  3. Bias penyesuaian: himpunan M0-M6 (dibaca dari per_rep.csv), himpunan oracle (induk teramati T atau Y; sah karena
     konstruksi), dan variasi M1 diestimasi dengan AIPW pada data dan lipatan cross-fitting yang SAMA. Selisih
     RD(Z) - RD(oracle) menghilangkan galat sampling bersama dan mengukur bias yang berasal dari pilihan himpunan.
Pakai (dari folder proyek):  python -u "naskah/01 Resti/revisi1/skrip/r1_bias_m1.py" --pekerja 3
Keluaran: naskah/01 Resti/revisi1/tabel/r1_bias_m1.csv (dapat dilanjutkan bila terputus)."""
import argparse
import copy
import os
import sys
import time
import zlib
from pathlib import Path

import numpy as np
import pandas as pd

AKAR = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(AKAR))
import config as C  # noqa: E402
import novelty as N  # noqa: E402
import bench_v4 as B  # noqa: E402

KELUAR = Path(__file__).resolve().parents[1] / "tabel"
FRAK = [0.0, 0.10, 0.20, 0.30]


def satu(tugas):
    s, r, Zlama = tugas
    rng = np.random.default_rng([C.SEED, r, zlib.crc32(B.sel_id(s).encode())])
    ds_df = B.buat_desain(np.random.default_rng([C.SEED, 99]))
    ds = N.Desain(ds_df); w = ds_df.bobot.values
    g = B.dag_teridentifikasi(s['p'], s['kuat'], s['beta_ty'], rng)
    icc = {v: (rng.uniform(0.1, 0.8) if s['icc'] == "heterogen" else float(s['icc'])) for v in g['urut']}
    dat, p1, p0 = B.bangkit(g, ds, icc, rng)
    rd_benar = float(np.average(p1 - p0, weights=w))
    d = pd.concat([ds_df, dat], axis=1)
    V = g['obs'] + ['T', 'Y']
    Gv = g['G'].subgraph(V).copy()
    Zs = dict(Zlama)
    Zs['oracle'] = list(g['oracle'])
    for f in FRAK:
        Gp = B.perturbasi(Gv.copy(), V, g['tier'], f, copy.deepcopy(rng))
        Zs[f"M1({int(f * 100)}%)"] = [v for v in Gp.predecessors('T')]
    cocok_m1 = sorted(Zs["M1(30%)"]) == sorted(Zlama['M1'])
    rng_lip = np.random.default_rng([C.SEED, r, zlib.crc32(B.sel_id(s).encode()), 11])   # lipatan bersama
    lip_state = rng_lip.bit_generator.state
    hasil = {}
    for nama, Z in Zs.items():
        rng_lip.bit_generator.state = lip_state                                          # lipatan sama untuk semua Z
        hasil[nama] = B.aipw(d, list(Z), ds, w, B.P['K'], rng_lip)
    rd_or = hasil['oracle'][0]
    baris = []
    for nama, (rd, se, lo, hi) in hasil.items():
        Z = Zs[nama]
        baris.append(dict(sel=B.sel_id(s), **s, rep=r, metode=nama, n_Z=len(Z), Z=";".join(Z),
                          valid=bool(B.adjustment_sah(g['G'], 'T', 'Y', Z)), RD_benar=rd_benar, RD_hat=rd, se=se,
                          RD_lo=lo, RD_hi=hi, cakup=bool(lo <= rd_benar <= hi), bias_Z=rd - rd_or,
                          m1_30_cocok=cocok_m1))
    return baris


def main():
    from concurrent.futures import ProcessPoolExecutor, as_completed
    ap = argparse.ArgumentParser()
    ap.add_argument("--pekerja", type=int, default=3)
    ap.add_argument("--maks", type=int, default=0, help="batasi jumlah tugas (uji coba)")
    a = ap.parse_args()
    KELUAR.mkdir(parents=True, exist_ok=True)
    f = KELUAR / "r1_bias_m1.csv"
    pr = pd.read_csv(AKAR / "hasil/benchmark_v4/per_rep.csv", dtype={'icc': str}, keep_default_na=False)
    pr = pr[pr.icc == "heterogen"]
    sudah = set()
    if f.exists():
        lama = pd.read_csv(f, usecols=['sel', 'rep']); sudah = set(zip(lama.sel, lama.rep))
    tugas = []
    for s in B.sel_list():
        if s['icc'] != "heterogen":
            continue
        sid = B.sel_id(s); x = pr[pr.sel == sid]
        for r in range(B.P['rep']):
            if (sid, r) in sudah:
                continue
            xr = x[x.rep == r]
            Zlama = {m: ([v for v in z.split(";") if v] if isinstance(z, str) else []) for m, z in zip(xr.metode, xr.Z)}
            tugas.append((s, r, Zlama))
    if a.maks:
        tugas = tugas[:a.maks]
    print(f"{len(tugas)} tugas ({len(sudah)} sudah ada), {a.pekerja} pekerja", flush=True)
    for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[v] = "1"
    t0, selesai, gagal = time.time(), 0, []
    with ProcessPoolExecutor(max_workers=a.pekerja) as ex:
        fut = {ex.submit(satu, t): t for t in tugas}
        for fu in as_completed(fut):
            try:
                pd.DataFrame(fu.result()).to_csv(f, mode="a", index=False, header=not f.exists())
            except Exception as e:
                gagal.append(f"{B.sel_id(fut[fu][0])} rep {fut[fu][1]}: {e!r}")
            selesai += 1
            if selesai % 20 == 0 or selesai == len(tugas):
                el = time.time() - t0
                print(f"{selesai}/{len(tugas)}, {el / 60:.1f} menit, sisa ~{el / selesai * (len(tugas) - selesai) / 60:.0f} menit,"
                      f" gagal {len(gagal)}", flush=True)
    if gagal:
        (KELUAR / "r1_bias_m1_gagal.txt").write_text("\n".join(gagal), encoding="utf-8")


if __name__ == "__main__":
    main()
