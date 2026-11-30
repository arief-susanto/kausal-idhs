"""Review Studi 1 (29-11-2026) butir 2 - stabilitas himpunan penyesuaian di SDKI 2017 (EKSPLORATIF).

Bootstrap PSU-dalam-strata (B replikasi; PSU yang terambil lebih dari sekali diberi ID baru sehingga dihitung sebagai
klaster terpisah). Pada tiap replikasi, himpunan M2 (uji naif), M3 (uji terkoreksi desain), M4 (alpha_T) dan M6
dihitung dengan fungsi aplikasi apa adanya (idhs_m0m6.himpunan), lalu dicatat kovariat terpilih.
Pakai (dari folder proyek):  python -u "naskah/01 Resti/revisi_v4/skrip/r14_stabilitas.py" [B] [pekerja] [analisis ...]
Keluaran: naskah/01 Resti/revisi_v4/tabel/r14_stabilitas.csv (satu baris per analisis x replikasi x metode)."""
import os
import sys
import time
import zlib
from pathlib import Path

import numpy as np
import pandas as pd

AKAR = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(AKAR))
os.chdir(AKAR)
import config as C  # noqa: E402
import baseline as BL  # noqa: E402
import prep  # noqa: E402
import idhs_m0m6 as A  # noqa: E402

KELUAR = Path(__file__).resolve().parents[1] / "tabel"
METODE = ['M2', 'M3', 'M4(aT=0.1)', 'M6']
_DATA = {}


def siapkan(nama):
    spec = C.ANALISIS[nama]; T, Y = spec['T'], spec['Y']
    d, V, G = BL.siapkan(prep.load(), spec)
    return d.rename(columns={T: 'T', Y: 'Y'}).reset_index(drop=True), V, G, T, Y


def resample(d, rng):
    bag = []
    nid = 0
    for s, g in d.groupby('strata'):
        ps = g.psu.unique()
        for p in rng.choice(ps, len(ps)):
            x = g[g.psu == p].copy(); x['psu'] = nid; nid += 1; bag.append(x)
    return pd.concat(bag, ignore_index=True)


def satu(tugas):
    nama, b = tugas
    if nama not in _DATA:
        _DATA[nama] = siapkan(nama)
    d, V, G, T, Y = _DATA[nama]
    if b >= 0:
        d = resample(d, np.random.default_rng([C.SEED, zlib.crc32(f"r14|{nama}".encode()), b]))
    t0 = time.time()
    Zs, _ = A.himpunan(d, V, G, T, Y)
    return [dict(analisis=nama, rep=b, metode=m, n_Z=len(Zs[m]), Z=";".join(sorted(Zs[m])), detik=time.time() - t0)
            for m in METODE]


def main():
    from concurrent.futures import ProcessPoolExecutor, as_completed
    B = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    pek = int(sys.argv[2]) if len(sys.argv) > 2 else 6
    nama_list = sys.argv[3:] or ["sanitasi_diare", "pbi_diare"]
    for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[v] = "1"
    f = KELUAR / "r14_stabilitas.csv"
    sudah = set()
    if f.exists():
        lama = pd.read_csv(f, usecols=['analisis', 'rep']); sudah = set(zip(lama.analisis, lama.rep))
    tugas = [(n, b) for n in nama_list for b in range(-1, B) if (n, b) not in sudah]   # rep -1 = sampel asli
    print(f"{len(tugas)} tugas, {pek} pekerja", flush=True)
    t0, selesai, gagal = time.time(), 0, []
    with ProcessPoolExecutor(max_workers=pek) as ex:
        fut = {ex.submit(satu, t): t for t in tugas}
        for fu in as_completed(fut):
            try:
                pd.DataFrame(fu.result()).to_csv(f, mode="a", index=False, header=not f.exists())
            except Exception as e:
                gagal.append(f"{fut[fu]}: {e!r}")
            selesai += 1
            if selesai % 10 == 0 or selesai == len(tugas):
                el = time.time() - t0
                print(f"{selesai}/{len(tugas)}, {el / 60:.1f} menit, sisa ~{el / selesai * (len(tugas) - selesai) / 60:.0f}"
                      f" menit, gagal {len(gagal)}", flush=True)
    if gagal:
        (KELUAR / "r14_stabilitas_gagal.txt").write_text("\n".join(gagal), encoding="utf-8")


if __name__ == "__main__":
    main()
