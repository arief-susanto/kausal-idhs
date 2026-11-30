"""Revisi 1 RESTI (review RIhart A3) - skenario EKSPLORATIF di luar rencana terkunci rencana-v4.

Graf dasar = bench_v4.dag_teridentifikasi (ICC heterogen, beta_TY = -0,15), lalu ditambah salah satu struktur:
  kolider   : U1 -> C <- U2, U1 -> T, U2 -> Y; U1, U2 laten, C teramati di tier pra-perlakuan (bias M).
              Menyesuaikan C membuka jalur T <- U1 -> C <- U2 -> Y.
  mediator  : T -> Med -> Y, Med kontinu dan teramati. Dianalisis dua kali pada data yang SAMA:
              'mediator_tier_benar' (Med di tier antara T dan Y) dan 'mediator_salah_tier' (Med dikira pra-perlakuan).
Efek benar = efek TOTAL (RD kondisional sampel; Med ikut berubah di bawah do(T)), dihitung eksak dari model probit.
Metode sama dengan bench_v4 (M0, M1 30%, M2, M3, M4 alpha_T 0,10, M5, M6) ditambah:
  M6-pra : induk T atau induk Y dari graf M3, induk Y dibatasi ke tier < tier T (kriteria penyebab disjungtif
           hanya memakai penyebab pra-perlakuan; versi ini yang dipakai pada aplikasi IDHS)
  oracle : induk teramati T atau Y yang bukan keturunan T (sah karena konstruksi)
Semua himpunan diestimasi dengan AIPW yang sama pada lipatan bersama.
Pakai:  python -u "naskah/01 Resti/revisi1/skrip/r2_mediator_kolider.py" --pekerja 4
Keluaran: naskah/01 Resti/revisi1/tabel/r2_mediator_kolider.csv (dapat dilanjutkan)."""
import argparse
import os
import sys
import time
import zlib
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd
from scipy import stats

AKAR = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(AKAR))
import config as C  # noqa: E402
import baseline as BL  # noqa: E402
import novelty as N  # noqa: E402
import bench_v4 as B  # noqa: E402

KELUAR = Path(__file__).resolve().parents[1] / "tabel"
REP, BETA = 100, -0.15
SEL = [dict(dgp=g, kuat=k, p=p) for g in ("kolider", "mediator") for k in ("lemah", "kuat") for p in (15, 30)]


def sid(s):
    return f"{s['dgp']}|{s['kuat']}|p={s['p']}"


def buat(s, rng):
    """Graf dasar bench_v4 + struktur tambahan. Mengembalikan g dengan tier BENAR."""
    for _ in range(50):
        g = B.dag_teridentifikasi(s['p'], s['kuat'], BETA, rng)
        G, b = g['G'], g['b']
        sg = lambda: rng.choice([-1, 1])
        if s['dgp'] == "kolider":
            G.add_nodes_from(["U1", "U2", "C"])
            for a, c, lo, hi in [("U1", "C", .4, .6), ("U2", "C", .4, .6), ("U1", "T", .3, .5), ("U2", "Y", .3, .5)]:
                G.add_edge(a, c); b[a, c] = rng.uniform(lo, hi) * sg()
            g['urut'] = ["U1", "U2"] + g['X'] + ["C", "T", "Y"]
            g['tier'].update(U1=0, U2=0, C=2)
            g['jenis'].update(U1="kontinu", U2="kontinu", C="biner" if rng.random() < .5 else "kontinu")
            g['pi'].update(U1=.5, U2=.5, C=rng.uniform(.2, .6))
            g['laten'] = g['laten'] + ["U1", "U2"]; g['obs'] = g['obs'] + ["C"]
        else:
            G.add_node("Med")
            G.add_edge("T", "Med"); b["T", "Med"] = rng.uniform(.4, .6) * sg()
            G.add_edge("Med", "Y"); b["Med", "Y"] = rng.uniform(.3, .5) * sg()
            g['urut'] = g['X'] + ["T", "Med", "Y"]
            g['tier'].update(T=3, Med=4, Y=5)
            g['jenis']['Med'] = "kontinu"; g['pi']['Med'] = .5
            g['obs'] = g['obs'] + ["Med"]
        de_T = nx.descendants(G, 'T')
        anc = (nx.ancestors(G, 'T') | nx.ancestors(G, 'Y')) - {'T', 'Y'} - de_T
        oracle = [v for v in g['obs'] if v in anc]
        if B.adjustment_sah(G, 'T', 'Y', oracle):
            g['oracle'] = oracle
            return g
    raise RuntimeError("gagal membangkitkan graf teridentifikasi")


def bangkit(g, ds, icc, rng):
    """Seperti bench_v4.bangkit, tetapi efek benar = efek total (Med kontinu ikut berubah di bawah do(T))."""
    n, pc = len(ds.pc), ds.pc
    val, inp = {}, {}
    for v in g['urut']:
        pa = list(g['G'].predecessors(v))
        mu = sum(g['b'][a, v] * inp[a] for a in pa) if pa else np.zeros(n)
        r = icc[v]; s = np.sqrt(max(1 - np.var(mu), 0.2))
        u = rng.standard_normal(ds.npsu)[pc]; e = rng.standard_normal(n)
        z = mu + s * (np.sqrt(r) * u + np.sqrt(1 - r) * e)
        if g['jenis'][v] == "biner":
            kappa = stats.norm.ppf(1 - g['pi'][v]); val[v] = (z > kappa).astype(float); inp[v] = val[v] - g['pi'][v]
        else:
            val[v] = z; inp[v] = z
        if v == 'Y':
            ada_med = 'Med' in pa
            bM = g['b']['Med', 'Y'] if ada_med else 0.0
            sisa = mu - g['b']['T', 'Y'] * inp['T'] - bM * (inp['Med'] if ada_med else 0.0)
            simpan = dict(sisa=sisa, s=s, r=r, u=u, kappa=kappa)

    def pr(t):
        k = simpan; tt = t - g['pi']['T']
        med = 0.0
        if 'Med' in val:
            med = g['b']['Med', 'Y'] * (inp['Med'] + g['b']['T', 'Med'] * (tt - inp['T']))
        return stats.norm.cdf((k['sisa'] + g['b']['T', 'Y'] * tt + med + k['s'] * np.sqrt(k['r']) * k['u'] - k['kappa'])
                              / (k['s'] * np.sqrt(1 - k['r'])))
    return pd.DataFrame({v: val[v] for v in g['obs'] + ['T', 'Y']}), pr(1.0), pr(0.0)


def himpunan(g, d, ds, tier_a, rng):
    """Himpunan tiap metode menurut tier ANALIS tier_a (dict)."""
    V = g['obs'] + ['T', 'Y']; tier = [tier_a[v] for v in V]; tT = tier_a['T']
    Zs = {'M0': [v for v in g['obs'] if tier_a[v] < tT]}
    Gp = B.perturbasi(g['G'].subgraph(V).copy(), V, tier_a, 0.30, rng)
    Zs['M1'] = [v for v in Gp.predecessors('T')]
    Zs['M2'], _, _ = B.pc_induk(BL.UjiCI(d, V, "campuran"), V, tier)
    des = B.Memo(N.UjiDesain(d, V, "desain", ds, C.NOVELTY['sd_rs_orde']))
    paT3, paY3, _ = B.pc_induk(des, V, tier)
    Zs['M3'] = paT3
    Zs['M4(aT=0.1)'], _, _ = B.pc_induk(B.Longgar(des, [V.index('T'), V.index('Y')], B.P['alpha'], 0.10), V, tier)
    Zs['M5'] = sorted(set(paT3) | set(Zs['M1']))
    Zs['M6'] = sorted(set(paT3) | set(paY3))
    Zs['M6-pra'] = sorted(set(paT3) | {v for v in paY3 if tier_a[v] < tT})
    Zs['oracle'] = list(g['oracle'])
    return Zs


def satu(tugas):
    s, r = tugas
    rng = np.random.default_rng([C.SEED, r, zlib.crc32(("revisi1|" + sid(s)).encode())])
    ds_df = B.buat_desain(np.random.default_rng([C.SEED, 99]))
    ds = N.Desain(ds_df); w = ds_df.bobot.values
    g = buat(s, rng)
    icc = {v: rng.uniform(0.1, 0.8) for v in g['urut']}
    dat, p1, p0 = bangkit(g, ds, icc, rng)
    rd_benar = float(np.average(p1 - p0, weights=w))
    d = pd.concat([ds_df, dat], axis=1)
    varian = {"kolider": g['tier']} if s['dgp'] == "kolider" else \
        {"mediator_tier_benar": g['tier'], "mediator_salah_tier": {**g['tier'], 'Med': 2}}
    baris = []
    for struktur, tier_a in varian.items():
        rng_m1 = np.random.default_rng([C.SEED, r, zlib.crc32(("m1|" + sid(s)).encode())])   # M1 sama untuk kedua varian
        t0 = time.time(); Zs = himpunan(g, d, ds, tier_a, rng_m1); t_pen = time.time() - t0
        rng_lip = np.random.default_rng([C.SEED, r, zlib.crc32(("lip|" + sid(s)).encode())])
        st = rng_lip.bit_generator.state; hasil = {}
        for nama, Z in Zs.items():
            rng_lip.bit_generator.state = st
            hasil[nama] = B.aipw(d, list(Z), ds, w, B.P['K'], rng_lip)
        rd_or = hasil['oracle'][0]
        for nama, (rd, se, lo, hi) in hasil.items():
            Z = Zs[nama]
            baris.append(dict(struktur=struktur, kuat=s['kuat'], p=s['p'], rep=r, metode=nama, n_Z=len(Z),
                              Z=";".join(Z), valid=bool(B.adjustment_sah(g['G'], 'T', 'Y', Z)), RD_benar=rd_benar,
                              RD_hat=rd, se=se, RD_lo=lo, RD_hi=hi, cakup=bool(lo <= rd_benar <= hi),
                              bias_Z=rd - rd_or, detik_penemuan=t_pen,
                              pakai_C=("C" in Z), pakai_Med=("Med" in Z)))
    return baris


def main():
    from concurrent.futures import ProcessPoolExecutor, as_completed
    ap = argparse.ArgumentParser()
    ap.add_argument("--pekerja", type=int, default=4)
    ap.add_argument("--rep", type=int, default=REP)
    ap.add_argument("--maks", type=int, default=0)
    a = ap.parse_args()
    KELUAR.mkdir(parents=True, exist_ok=True)
    f = KELUAR / "r2_mediator_kolider.csv"
    sudah = set()
    if f.exists():
        lama = pd.read_csv(f, usecols=['struktur', 'kuat', 'p', 'rep'])
        lama['dgp'] = np.where(lama.struktur == "kolider", "kolider", "mediator")
        sudah = set(zip(lama.dgp, lama.kuat, lama.p, lama.rep))
    tugas = [(s, r) for r in range(a.rep) for s in SEL if (s['dgp'], s['kuat'], s['p'], r) not in sudah]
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
                gagal.append(f"{sid(fut[fu][0])} rep {fut[fu][1]}: {e!r}")
            selesai += 1
            if selesai % 20 == 0 or selesai == len(tugas):
                el = time.time() - t0
                print(f"{selesai}/{len(tugas)}, {el / 60:.1f} menit, sisa ~{el / selesai * (len(tugas) - selesai) / 60:.0f} menit,"
                      f" gagal {len(gagal)}", flush=True)
    if gagal:
        (KELUAR / "r2_gagal.txt").write_text("\n".join(gagal), encoding="utf-8")


if __name__ == "__main__":
    main()
