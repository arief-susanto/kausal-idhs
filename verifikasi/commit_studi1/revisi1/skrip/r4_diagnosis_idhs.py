"""Revisi 1 RESTI (review RIhart A5) - diagnosis aplikasi IDHS 2017 (EKSPLORATIF).

  A. Data hilang: dari kelahiran 5 tahun -> anak hidup dengan data diare -> kasus lengkap; variabel penyebab;
     perbandingan kasus lengkap vs tidak lengkap; sensitivitas (i) kode toilet 'lainnya' (96) sebagai tidak layak,
     (ii) pembobotan invers peluang kasus lengkap (IPCW).
  B. Ketidaksesuaian estimator: g-computation efek utama vs dengan interaksi T x Z vs spline + interaksi; IPW;
     AIPW tanpa dan dengan cross-fitting; AIPW cross-fitting dengan pemodel fleksibel (spline kubik + interaksi).
  C. Overlap dan keseimbangan: sebaran skor kecenderungan, ukuran sampel efektif, SMD sesudah pembobotan untuk
     model kecenderungan efek utama dan spline.
  D. Tabel 6 dengan sampel yang sama: sensitivitas mediator dihitung ulang pada sampel analisis utama.
Semua estimasi memakai himpunan penyesuaian DAG ahli. CI: bootstrap PSU-dalam-strata (B kali) atau linearisasi.
Pakai:  python -u "naskah/01 Resti/revisi1/skrip/r4_diagnosis_idhs.py" [B]
Keluaran: naskah/01 Resti/revisi1/tabel/r4_*.csv"""
import os
import sys
import zlib
from pathlib import Path

import numpy as np
import pandas as pd
import patsy
import statsmodels.api as sm
from scipy import stats

AKAR = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(AKAR))
os.chdir(AKAR)
import config as C  # noqa: E402
import baseline as BL  # noqa: E402
import causal as K  # noqa: E402
import novelty as N  # noqa: E402
import prep  # noqa: E402
import bench_v4 as B4  # noqa: E402
from eda import smd  # noqa: E402

KELUAR = Path(__file__).resolve().parents[1] / "tabel"
KELUAR.mkdir(parents=True, exist_ok=True)


# ------------------------------------------------------------------ pemodel
def basis(d, Z):
    """Spline kubik natural (df 4) untuk kovariat kontinu, apa adanya untuk biner/diskret; distandardisasi."""
    kol = []
    for z in Z:
        x = d[z].astype(float).values
        if len(np.unique(x)) > 5:
            m = np.asarray(patsy.dmatrix("cr(x, df=4) - 1", {"x": x}))
        else:
            m = x[:, None]
        kol.append(m)
    X = np.column_stack(kol) if kol else np.zeros((len(d), 0))
    sd = X.std(0); return (X - X.mean(0)) / np.where(sd > 0, sd, 1)


def fit_pred(y, X, w, Xb):
    try:
        m = K._fit(y, X, w); return np.asarray(m.predict(sm.add_constant(Xb, has_constant='add')))
    except Exception:
        return np.full(len(Xb), np.average(y, weights=w))


def standar(d, Z):
    X = d[Z].astype(float).values; sd = X.std(0); return (X - X.mean(0)) / np.where(sd > 0, sd, 1)


def gcomp(d, X, interaksi):
    t, y, w = d['T'].values, d['Y'].values, d.bobot.values
    if interaksi:                                                   # model terpisah per lengan = interaksi penuh T x Z
        m1 = fit_pred(y[t == 1], X[t == 1], w[t == 1], X); m0 = fit_pred(y[t == 0], X[t == 0], w[t == 0], X)
    else:
        Xo = np.column_stack([X, t])
        m1 = fit_pred(y, Xo, w, np.column_stack([X, np.ones(len(t))]))
        m0 = fit_pred(y, Xo, w, np.column_stack([X, np.zeros(len(t))]))
    return float(np.average(m1, weights=w) - np.average(m0, weights=w))


def ps_model(d, X, trim=True):
    e = fit_pred(d['T'].values, X, d.bobot.values, X)
    return np.clip(e, *np.quantile(e, C.TRIM)) if trim else e


def ipw(d, e):
    t, y, w = d['T'].values, d['Y'].values, d.bobot.values
    a, b = w * t / e, w * (1 - t) / (1 - e)
    return float((a * y).sum() / a.sum() - (b * y).sum() / b.sum())


def aipw_nocf(d, X, Xps, interaksi, trim=True):
    t, y, w = d['T'].values, d['Y'].values, d.bobot.values
    e = ps_model(d, Xps, trim)
    if interaksi:
        m1 = fit_pred(y[t == 1], X[t == 1], w[t == 1], X); m0 = fit_pred(y[t == 0], X[t == 0], w[t == 0], X)
    else:
        Xo = np.column_stack([X, t])
        m1 = fit_pred(y, Xo, w, np.column_stack([X, np.ones(len(t))]))
        m0 = fit_pred(y, Xo, w, np.column_stack([X, np.zeros(len(t))]))
    psi = m1 - m0 + t * (y - m1) / e - (1 - t) * (y - m0) / (1 - e)
    return float(np.average(psi, weights=w))


def aipw_cf(d, X, ds, rng, K_=5, interaksi=True):
    """AIPW cross-fitting per PSU (lipatan seperti bench_v4.aipw) dengan matriks fitur X; SE linearisasi desain."""
    t, y, w = d['T'].values, d['Y'].values, d.bobot.values
    lip_psu = np.empty(ds.npsu, dtype=int)
    for h in range(len(ds.nh)):
        ix = np.flatnonzero(ds.h == h); lip_psu[ix] = rng.permutation(len(ix)) % K_
    lip = lip_psu[ds.pc]; m1, m0, e = (np.zeros(len(d)) for _ in range(3))
    for k in range(K_):
        tr, te = lip != k, lip == k
        e[te] = fit_pred(t[tr], X[tr], w[tr], X[te])
        if interaksi:
            a, b = tr & (t == 1), tr & (t == 0)
            m1[te] = fit_pred(y[a], X[a], w[a], X[te]); m0[te] = fit_pred(y[b], X[b], w[b], X[te])
        else:
            Xo = np.column_stack([X, t])
            m1[te] = fit_pred(y[tr], Xo[tr], w[tr], np.column_stack([X[te], np.ones(te.sum())]))
            m0[te] = fit_pred(y[tr], Xo[tr], w[tr], np.column_stack([X[te], np.zeros(te.sum())]))
    e = np.clip(e, *np.quantile(e, C.TRIM))
    psi = m1 - m0 + t * (y - m1) / e - (1 - t) * (y - m0) / (1 - e)
    rd = float(np.average(psi, weights=w)); se = float(np.sqrt(ds.var_total(w * (psi - rd) / w.sum())[0]))
    q = stats.t.ppf(0.975, ds.df); return rd, se, rd - q * se, rd + q * se


def boot(d, fn, B, rng):
    psus = {s: g.psu.unique() for s, g in d.groupby('strata')}
    idx = {k: g.index.values for k, g in d.groupby(['strata', 'psu'])}
    out = []
    for _ in range(B):
        take = np.concatenate([idx[(s, p)] for s, ps_ in psus.items() for p in rng.choice(ps_, len(ps_))])
        try:
            out.append(fn(d.loc[take].reset_index(drop=True)))
        except Exception:
            pass
    return np.quantile(out, [0.025, 0.975]) if out else (np.nan, np.nan)


def ess(wt):
    return float(wt.sum() ** 2 / (wt ** 2).sum())


# ------------------------------------------------------------------ jalankan
def sampel(df, nama):
    spec = C.ANALISIS[nama]; T, Y = spec['T'], spec['Y']
    G = K.build_dag(spec); Z, _, _ = K.adjustment(G, T, Y, spec['laten'])
    d, V, _ = BL.siapkan(df, spec)
    return d, Z, T, Y


def diagnosis(df, nama, Bn):
    d, Z, T, Y = sampel(df, nama)
    d = d.rename(columns={T: 'T', Y: 'Y'})
    ds = N.Desain(d); Xm, Xs = standar(d, Z), basis(d, Z)
    rng = lambda k: np.random.default_rng([C.SEED, zlib.crc32(f"r4|{nama}|{k}".encode())])
    baris = []

    def tambah(label, fn, ci=None):
        rd = fn(d)
        lo, hi = ci if ci is not None else boot(d, fn, Bn, rng(label))
        baris.append(dict(analisis=nama, estimator=label, n=len(d), RD=rd, RD_lo=lo, RD_hi=hi))
        print(f"  {label:58s} {rd:+.4f} [{lo:+.4f}; {hi:+.4f}]", flush=True)

    print(nama, "n =", len(d), "| Z =", len(Z), flush=True)
    tambah("g-computation, efek utama (naskah)", lambda x: gcomp(x, standar(x, Z), False))
    tambah("g-computation, interaksi T x Z", lambda x: gcomp(x, standar(x, Z), True))
    tambah("g-computation, spline + interaksi T x Z", lambda x: gcomp(x, basis(x, Z), True))
    tambah("IPW, kecenderungan efek utama", lambda x: ipw(x, ps_model(x, standar(x, Z))))
    tambah("IPW, kecenderungan spline", lambda x: ipw(x, ps_model(x, basis(x, Z))))
    tambah("AIPW tanpa cross-fitting, efek utama (naskah)", lambda x: aipw_nocf(x, standar(x, Z), standar(x, Z), False))
    tambah("AIPW tanpa cross-fitting, tanpa pemangkasan",
           lambda x: aipw_nocf(x, standar(x, Z), standar(x, Z), False, trim=False))
    tambah("AIPW tanpa cross-fitting, spline + interaksi",
           lambda x: aipw_nocf(x, basis(x, Z), basis(x, Z), True))
    r = B4.aipw(d, list(Z), ds, d.bobot.values, 5, np.random.default_rng([C.SEED, zlib.crc32(nama.encode())]))
    tambah("AIPW cross-fitting, logistik efek utama (M0-M6)", lambda x: r[0], ci=(r[2], r[3]))
    r2 = aipw_cf(d, Xs, ds, np.random.default_rng([C.SEED, zlib.crc32(nama.encode())]), interaksi=True)
    tambah("AIPW cross-fitting, spline + interaksi (pemodel fleksibel)", lambda x: r2[0], ci=(r2[2], r2[3]))
    est = pd.DataFrame(baris)
    # overlap dan keseimbangan
    ov = []
    for label, X in [("efek utama", Xm), ("spline", Xs)]:
        e_raw = ps_model(d, X, trim=False); e = np.clip(e_raw, *np.quantile(e_raw, C.TRIM))
        t, w = d['T'].values, d.bobot.values; wt = w * (t / e + (1 - t) / (1 - e))
        sm_ = {z: smd(d.assign(bobot=wt), 'T', z) for z in Z}
        ov.append(dict(analisis=nama, model_kecenderungan=label,
                       ps_min_T1=e_raw[t == 1].min(), ps_maks_T0=e_raw[t == 0].max(),
                       pct_ps_lt_005=float(np.mean(e_raw < .05) * 100), pct_ps_gt_095=float(np.mean(e_raw > .95) * 100),
                       ps_q01=float(np.quantile(e_raw, .01)), ps_q99=float(np.quantile(e_raw, .99)),
                       ess_T1=ess(wt[t == 1]), ess_T0=ess(wt[t == 0]), n_T1=int(t.sum()), n_T0=int((1 - t).sum()),
                       smd_maks=max(abs(v) for v in sm_.values()), smd_maks_var=max(sm_, key=lambda k: abs(sm_[k])),
                       smd_kekayaan=sm_.get('skor_kekayaan_nonwash', np.nan)))
    awal = {z: smd(d, 'T', z) for z in Z}
    ov.append(dict(analisis=nama, model_kecenderungan="tanpa pembobotan", smd_maks=max(abs(v) for v in awal.values()),
                   smd_maks_var=max(awal, key=lambda k: abs(awal[k])), smd_kekayaan=awal.get('skor_kekayaan_nonwash')))
    return est, pd.DataFrame(ov)


def data_hilang(df, Bn):
    spec = C.ANALISIS["sanitasi_diare"]; T, Y = spec['T'], spec['Y']
    d_cc, V, _ = BL.siapkan(df, spec)
    hidup = df[df[Y].notna()].copy()
    lengkap = hidup[V].notna().all(axis=1)
    ring = [dict(tahap="kelahiran hidup 5 tahun sebelum wawancara", n=len(df)),
            dict(tahap="anak masih hidup dengan data diare", n=len(hidup)),
            dict(tahap="kasus lengkap pada semua variabel DAG", n=int(lengkap.sum()))]
    for v in V:
        ring.append(dict(tahap=f"hilang: {v}", n=int(hidup[v].isna().sum())))
    w = hidup.bobot
    banding = []
    for nm, m in [("lengkap", lengkap), ("tidak lengkap", ~lengkap)]:
        x = hidup[m]; ww = w[m]
        banding.append(dict(kelompok=nm, n=int(m.sum()),
                            diare_pct=float(np.average(x[Y], weights=ww) * 100),
                            perdesaan_pct=float(np.average(x.perdesaan, weights=ww) * 100),
                            kekayaan_rerata=float(np.average(x.skor_kekayaan_nonwash.fillna(x.skor_kekayaan_nonwash.mean()),
                                                             weights=ww)),
                            pend_ibu_rerata=float(np.average(x.pend_ibu_thn.fillna(x.pend_ibu_thn.mean()), weights=ww))))
    # sensitivitas: toilet kode 96 (lainnya) dianggap tidak layak -> T terdefinisi; air 96 dianggap tidak layak
    br = prep._dta("IDBR71", ['caseid', 'bidx', 'v113', 'v116', 'v008', 'b3'])
    br = br[(br.v008 - br.b3) < 60][['caseid', 'bidx', 'v113', 'v116']]
    alt = df.merge(br, on=['caseid', 'bidx'], how='left')
    alt.loc[alt.T_sanitasi.isna() & (alt.v116 == 96), 'T_sanitasi'] = 0.0
    alt.loc[alt.air_layak.isna() & (alt.v113 == 96), 'air_layak'] = 0.0
    hasil = []
    for label, data in [("kasus lengkap (naskah)", df), ("kode 'lainnya' (96) = tidak layak", alt)]:
        d, Z, T_, Y_ = sampel(data, "sanitasi_diare"); d = d.rename(columns={T_: 'T', Y_: 'Y'})
        ds = N.Desain(d)
        r = B4.aipw(d, list(Z), ds, d.bobot.values, 5, np.random.default_rng([C.SEED, zlib.crc32(b"sanitasi_diare")]))
        hasil.append(dict(sensitivitas=label, n=len(d), RD=r[0], RD_lo=r[2], RD_hi=r[3]))
    # IPCW: peluang kasus lengkap dari variabel yang lengkap pada anak hidup
    pred = ['perdesaan', 'umur_anak_bln', 'anak_laki', 'Y_diare', 'kembar', 'urutan_lahir', 'kk_perempuan', 'jml_art']
    pred = [p for p in pred if hidup[p].notna().all()]
    Xc = standar(hidup, pred)
    pc = fit_pred(lengkap.astype(float).values, Xc, w.values, Xc)
    hidup['w_ipcw'] = hidup.bobot / pc
    d = hidup[lengkap].copy().reset_index(drop=True)
    Z = sampel(df, "sanitasi_diare")[1]
    d = d.rename(columns={T: 'T', Y: 'Y'}); ds = N.Desain(d)
    r = B4.aipw(d, list(Z), ds, d.w_ipcw.values, 5, np.random.default_rng([C.SEED, zlib.crc32(b"sanitasi_diare")]))
    hasil.append(dict(sensitivitas="IPCW (bobot x 1/P(kasus lengkap))", n=len(d), RD=r[0], RD_lo=r[2], RD_hi=r[3]))
    return pd.DataFrame(ring), pd.DataFrame(banding), pd.DataFrame(hasil), pred


def sampel_sama(df, Bn):
    """Baris DAG ahli (bootstrap Bn) untuk versi utama dan versi mediator pada sampel analisis utama yang sama."""
    out = []
    for utama, med in [("sanitasi_diare", "sanitasi_diare_ctps"), ("pbi_diare", "pbi_diare_biaya")]:
        d0, _, T, Y = sampel(df, utama)                              # sampel utama (kasus lengkap pada V)
        for nama in (utama, med):
            spec = C.ANALISIS[nama]; G = K.build_dag(spec); Z, _, _ = K.adjustment(G, T, Y, spec['laten'])
            est, _, _ = K.estimate(d0, T, Y, Z)
            rng = np.random.default_rng([C.SEED, zlib.crc32(nama.encode())])
            bs = K.bootstrap(d0, T, Y, Z, Bn, rng)
            out.append(dict(analisis=nama, n=len(d0), Z=len(Z), RD=est['aipw_RD'],
                            RD_lo=bs.aipw_RD.quantile(.025), RD_hi=bs.aipw_RD.quantile(.975),
                            gcomp_RD=est['gcomp_RD'], ipw_RD=est['ipw_RD']))
            print("  sampel sama:", out[-1], flush=True)
    return pd.DataFrame(out)


if __name__ == "__main__":
    Bn = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[v] = "1"
    df = prep.load()
    ring, banding, sens, pred = data_hilang(df, Bn)
    ring.to_csv(KELUAR / "r4_data_hilang_alur.csv", index=False)
    banding.to_csv(KELUAR / "r4_data_hilang_banding.csv", index=False)
    sens.to_csv(KELUAR / "r4_data_hilang_sensitivitas.csv", index=False)
    print(ring.head(3).to_string(), banding.to_string(), sens.to_string(), "prediktor IPCW:", pred, sep="\n", flush=True)
    E, O = [], []
    for nama in ("sanitasi_diare", "pbi_diare"):
        e, o = diagnosis(df, nama, Bn); E.append(e); O.append(o)
    pd.concat(E).to_csv(KELUAR / "r4_estimator.csv", index=False)
    pd.concat(O).to_csv(KELUAR / "r4_overlap_keseimbangan.csv", index=False)
    print(pd.concat(O).to_string(), flush=True)
    if not (KELUAR / "r4_tabel6_sampel_sama.csv").exists():
        sampel_sama(df, 500).to_csv(KELUAR / "r4_tabel6_sampel_sama.csv", index=False)
