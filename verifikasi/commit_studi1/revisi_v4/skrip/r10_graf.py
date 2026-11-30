"""Review CommIT v3 (28-11-2026) M1, M4, minor 10 - analisis EKSPLORATIF tingkat graf, tanpa estimasi efek.

Untuk setiap replikasi sel ICC heterogen dan sel ICC 0,15 benchmark v4 (4.800 replikasi):
  1. Graf benar dan data dibangkitkan ulang PERSIS seperti bench_v4.satu (benih dan urutan rng sampai bangkit() sama;
     bangkit() perlu dijalankan agar keadaan rng untuk perturbasi() sama). Validasi: M1(30%) == M1 di per_rep.csv.
  2. Dekomposisi invaliditas M2, M3, M4(aT=0.1) (himpunan dibaca dari per_rep.csv): induk teramati T yang benar tetapi
     tidak terpilih (hilang) dan anggota yang bukan induk benar T (palsu); apakah menambah yang hilang atau membuang
     yang palsu memulihkan validitas.
  3. M1 dengan aturan M6: induk T ∪ induk Y (selain T) pada graf ahli terganggu 0%, 10%, 20%, 30%; validitas saja.
Pakai (dari folder proyek):  python -u "naskah/01 Resti/revisi_v4/skrip/r10_graf.py" --pekerja 6
Keluaran: naskah/01 Resti/revisi_v4/tabel/r10_graf.csv (satu baris per replikasi x himpunan)."""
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
DEKOMP = ['M2', 'M3', 'M4(aT=0.1)']


def satu(tugas):
    s, r, Zlama = tugas
    rng = np.random.default_rng([C.SEED, r, zlib.crc32(B.sel_id(s).encode())])
    ds_df = B.buat_desain(np.random.default_rng([C.SEED, 99]))
    ds = N.Desain(ds_df)
    g = B.dag_teridentifikasi(s['p'], s['kuat'], s['beta_ty'], rng)
    icc = {v: (rng.uniform(0.1, 0.8) if s['icc'] == "heterogen" else float(s['icc'])) for v in g['urut']}
    B.bangkit(g, ds, icc, rng)                                     # hanya untuk memajukan rng
    V = g['obs'] + ['T', 'Y']
    Gv = g['G'].subgraph(V).copy()
    sah = lambda Z: bool(B.adjustment_sah(g['G'], 'T', 'Y', list(Z)))
    paT = set(g['G'].predecessors('T')) & set(g['obs'])
    baris = []
    for f in FRAK:
        Gp = B.perturbasi(Gv.copy(), V, g['tier'], f, copy.deepcopy(rng))
        pT = [v for v in Gp.predecessors('T')]
        pY = [v for v in Gp.predecessors('Y') if v != 'T']
        if f == 0.30:
            cocok = sorted(pT) == sorted(Zlama['M1'])
        for nama, Z in ((f"M1({int(f * 100)}%)", pT), (f"M1-M6({int(f * 100)}%)", sorted(set(pT) | set(pY)))):
            baris.append(dict(metode=nama, n_Z=len(Z), valid=sah(Z)))
    for m in DEKOMP:
        Z = set(Zlama[m]); hilang = paT - Z; palsu = Z - paT
        baris.append(dict(metode=m, n_Z=len(Z), valid=sah(Z), n_hilang=len(hilang), n_palsu=len(palsu),
                          valid_tambah_hilang=sah(Z | hilang), valid_buang_palsu=sah(Z - palsu)))
    baris.append(dict(metode='M0', n_Z=len(g['obs']), valid=sah(g['obs'])))
    baris.append(dict(metode='paT_benar', n_Z=len(paT), valid=sah(paT)))
    for b in baris:
        b.update(sel=B.sel_id(s), icc=s['icc'], kuat=s['kuat'], p=s['p'], beta_ty=s['beta_ty'], rep=r,
                 n_laten=len(g['laten']), m1_30_cocok=cocok)
    return baris


def main():
    from concurrent.futures import ProcessPoolExecutor, as_completed
    ap = argparse.ArgumentParser()
    ap.add_argument("--pekerja", type=int, default=6)
    ap.add_argument("--maks", type=int, default=0, help="batasi jumlah tugas (uji coba)")
    a = ap.parse_args()
    KELUAR.mkdir(parents=True, exist_ok=True)
    f = KELUAR / "r10_graf.csv"
    pr = pd.read_csv(AKAR / "hasil/benchmark_v4/per_rep.csv", dtype={'icc': str}, keep_default_na=False)
    sudah = set()
    if f.exists():
        lama = pd.read_csv(f, usecols=['sel', 'rep']); sudah = set(zip(lama.sel, lama.rep))
    tugas = []
    for s in B.sel_list():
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
            if selesai % 200 == 0 or selesai == len(tugas):
                el = time.time() - t0
                print(f"{selesai}/{len(tugas)}, {el / 60:.1f} menit, sisa ~{el / selesai * (len(tugas) - selesai) / 60:.0f} menit,"
                      f" gagal {len(gagal)}", flush=True)
    if gagal:
        (KELUAR / "r10_graf_gagal.txt").write_text("\n".join(gagal), encoding="utf-8")


if __name__ == "__main__":
    main()
