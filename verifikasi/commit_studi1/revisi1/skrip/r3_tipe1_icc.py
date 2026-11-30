"""Revisi 1 RESTI (review RIhart A7) - galat tipe I dan daya uji pada beberapa nilai ICC (EKSPLORATIF).

Memakai novelty.simulasi_uji apa adanya (fungsi yang menghasilkan Gambar 2 naskah, ICC 0,40) dengan desain IDHS
nyata (bobot, PSU, strata) dari sampel analisis sanitasi_diare. ICC: 0,05; 0,15 (setara diare IDHS); 0,40 (naskah);
0,70. 1.000 replikasi per pengaturan; benih per ICC.
Pakai:  python -u "naskah/01 Resti/revisi1/skrip/r3_tipe1_icc.py"
Keluaran: naskah/01 Resti/revisi1/tabel/r3_tipe1_icc.csv"""
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

AKAR = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(AKAR))
os.chdir(AKAR)
import config as C  # noqa: E402
import baseline as BL  # noqa: E402
import novelty as N  # noqa: E402
import prep  # noqa: E402

KELUAR = Path(__file__).resolve().parents[1] / "tabel"
ICC = [0.05, 0.15, 0.40, 0.70]

if __name__ == "__main__":
    rep = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    d, V, G = BL.siapkan(prep.load(), C.ANALISIS["sanitasi_diare"])
    hasil = []
    for k, icc in enumerate(ICC):
        t0 = time.time()
        s = N.simulasi_uji(d, rep, icc, (0.0, 0.05), rng=np.random.default_rng([C.SEED, 31, k]))
        s.insert(0, "icc", icc); hasil.append(s)
        print(f"ICC {icc}: {time.time() - t0:.0f} detik", flush=True)
        print(s[["uji", "efek", "naif (B2)", "terkoreksi orde 2"]].to_string(index=False), flush=True)
    KELUAR.mkdir(parents=True, exist_ok=True)
    pd.concat(hasil).to_csv(KELUAR / "r3_tipe1_icc.csv", index=False)
    print("n =", len(d), "| PSU =", d.groupby(['strata', 'psu']).ngroup().max() + 1)
