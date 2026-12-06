"""BFDCN tahap 3 (PROTOTIPE): bobot overlap fuzzy dari posterior propensitas.

Gagasan: bobot fuzzy tidak lagi berupa kepadatan kernel (tahap 1-2), melainkan derajat keanggotaan unit pada
wilayah overlap yang memadai, dihitung dari posterior logit-propensitas:

    w(x) = P( alpha < e(x) < 1 - alpha | data )
         = Phi((eta_hi - eta(x)) / s(x)) - Phi((eta_lo - eta(x)) / s(x)),   eta = logit e,
    s(x) = sqrt(sigma_post^2(x) + h^2)   (varian "posterior");   s = h  (varian "h tetap").

h > 0 adalah lantai penghalusan agar estimand populasi terdefinisi dan reguler:
    theta_h = E[w_h(e(X)) tau(X)] / E[w_h(e(X))],   w_h = w dengan s = h.
Varian posterior = rerata posterior dari w_h(eta(x)) (konvolusi dua normal).

Estimator = solusi persamaan fungsi pengaruh (cross-fit, berbobot survei b):
    IF = { w (psi - theta) + w'(e) (T - e) (tau - theta) } / E[w],   psi = pseudo-outcome AIPW,
suku kedua muncul karena bobot bergantung pada e (sama seperti pada bobot overlap e(1-e)).
SE linearisasi desain dan CI t(df), konvensi CommIT v4.

Pembanding memakai nuisance yang SAMA sehingga yang dibandingkan hanya cara pembobotan:
AIPW tanpa pangkas (ATE), AIPW pangkas persentil 1-99 (CommIT), trimming Crump [alpha, 1-alpha], bobot overlap (ATO).

Modul ini terpisah dari naskah: tidak mengubah bfdcn.py, config.py, maupun berkas terkunci.
    python main.py bfdcn3 [analisis]           -> hasil/bfdcn/tahap3/<analisis>/        (model propensitas RFF+linear)
    python main.py bfdcn3_sens [analisis]      -> hasil/bfdcn/tahap3/<analisis>/sensitivitas_e.csv
    python main.py bfdcn3_sim [S1..S5]         -> hasil/bfdcn/tahap3/simulasi_<skenario>/
Hasil eksploratif sebelum protokol (skenario "sedang" dan "buruk", R = 200) tetap di simulasi_sedang/ dan
simulasi_buruk/ dan tidak ditimpa oleh skenario protokol S1-S5.
"""
import time
import zlib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import stats
from scipy.special import expit, logit
from sklearn.linear_model import LogisticRegression
import config as C
import bfdcn as B

KOEF_SEDANG = (1.5, -1.2, 1.0, 0.5)     # ~13% e > 0,95, ~6% e < 0,05 (mirip IDHS)
KOEF_BURUK = (2.5, -2.0, 1.5, 0.5)      # ~25% e > 0,95, ~17% e < 0,05

OV = dict(
    alpha=0.05,                 # batas wilayah overlap [alpha, 1 - alpha]
    h=0.5,                      # lantai penghalusan pada skala logit
    sim_rep=500, sim_n=4000,    # protokol: R = 500 per skenario
    skenario={
        'S1': dict(koef=KOEF_SEDANG, outcome='linear', icc=0.0, n=4000, ket="overlap sedang (mirip IDHS)"),
        'S2': dict(koef=KOEF_BURUK, outcome='linear', icc=0.0, n=4000, ket="overlap buruk (uji utama)"),
        'S3': dict(koef=KOEF_BURUK, outcome='taklinear', icc=0.0, n=4000, ket="outcome salah spesifikasi"),
        'S4': dict(koef=KOEF_BURUK, outcome='linear', icc=0.5, n=4000, ket="efek acak PSU pada outcome"),
        'S5': dict(koef=KOEF_BURUK, outcome='linear', icc=0.0, n=2000, ket="sampel kecil"),
    },
    # skenario eksploratif sebelum protokol (R = 200), hanya untuk dibaca ulang
    eksplorasi={'sedang': dict(koef=KOEF_SEDANG, outcome='linear', icc=0.0, n=4000, ket="eksploratif, overlap sedang"),
                'buruk': dict(koef=KOEF_BURUK, outcome='linear', icc=0.0, n=4000, ket="eksploratif, overlap buruk")},
    kisi=[(a, h) for a in (0.05, 0.10) for h in (0.25, 0.5, 1.0)],   # sensitivitas sekunder, S2 saja
    kisi_skenario=('S2',),
    model_e=('rff', 'logistik', 'spline'),   # sensitivitas model propensitas IDHS; 'rff' = utama
)
OUT = C.OUT / "bfdcn" / "tahap3"

M_RAW = "AIPW tanpa pangkas"
M_TRIM = "AIPW pangkas persentil 1-99 (CommIT)"
M_CRUMP = "Trimming Crump [alpha, 1-alpha]"
M_ATO = "Bobot overlap e(1-e) (ATO)"
M_T3H = "BFDCN tahap 3 (overlap fuzzy, h tetap)"
M_T3P = "BFDCN tahap 3 (overlap fuzzy, posterior)"
UTAMA = (M_RAW, M_TRIM, M_CRUMP, M_ATO, M_T3H, M_T3P)
NAMA_E = {'rff': "RFF + linear (prototipe)", 'logistik': "logistik efek utama (CommIT)",
          'spline': "spline natural df 4 (DML CommIT)"}


def label_kisi(a, h):
    return f"BFDCN tahap 3 posterior (alpha={a:g}, h={h:g})"


def estimand_kisi(a, h):
    return f"theta_h[alpha={a:g},h={h:g}]"


# ================================================================== nuisance
def logit_laplace(Fa, ta, ba, Fb, Cpen):
    """Logistik berbobot + aproksimasi Laplace: rerata dan varians posterior eta = logit e di Fb."""
    lr = LogisticRegression(C=Cpen, max_iter=5000).fit(Fa, ta, sample_weight=ba)
    F1a = np.hstack([np.ones((len(Fa), 1)), Fa]); F1b = np.hstack([np.ones((len(Fb), 1)), Fb])
    pa = lr.predict_proba(Fa)[:, 1]
    H = (F1a * (ba * pa * (1 - pa))[:, None]).T @ F1a + np.diag(np.r_[1e-6, np.full(Fa.shape[1], 1 / Cpen)])
    Sig = np.linalg.pinv(H)
    mu = np.r_[lr.intercept_, lr.coef_.ravel()]
    return F1b @ mu, np.einsum('ij,jk,ik->i', F1b, Sig, F1b)


def nuisance_cf(X, t, y, b, ds, rng, Fe=None):
    """Posterior nuisance cross-fit (PSU-dalam-strata): rerata m, tau; rerata dan varians posterior eta = logit e.

    Outcome dan (default) propensitas: GP lewat kernel linear + RBF (fitur RFF ditambah X mentah). RFF saja terlalu
    halus untuk propensitas yang tajam (uji 20 replikasi overlap buruk: bias +0,012 s.d. +0,017; dengan suku linear ~0).
    Fe = matriks fitur lain untuk propensitas (sensitivitas model e): logistik berbobot + Laplace pada Fe.
    """
    n, p = X.shape; S, D, K = B.BFDCN['S'], B.BFDCN['D'], B.BFDCN['K']
    g, l2 = B.hiper(p)
    F = np.hstack([B.RFF(p, D, g + 1 / l2, rng)(X), X])
    lip = B.lipatan(ds, K, rng)
    m, tau, eta, s2 = (np.empty(n) for _ in range(4))
    for k in range(K):
        tr, te = lip != k, lip == k
        ms, ts, es = B.posterior_nuisance(F[tr], t[tr], y[tr], b[tr], F[te], S, rng)
        m[te], tau[te] = ms.mean(1), ts.mean(1)
        if Fe is None:
            L = logit(np.clip(es, 1e-6, 1 - 1e-6))
            eta[te], s2[te] = L.mean(1), L.var(1)
        else:
            eta[te], s2[te] = logit_laplace(Fe[tr], t[tr], b[tr], Fe[te], 1e4)
    return dict(m=m, tau=tau, eta=eta, s2=s2)


# ================================================================== bobot dan estimator
def bobot_overlap_fuzzy(eta, s, alpha=None):
    """w = P(alpha < e < 1-alpha) dengan eta ~ N(eta_hat, s^2); kembalikan w dan dw/d eta."""
    a = logit(alpha or OV['alpha'])
    za, zb = (a - eta) / s, (-a - eta) / s
    w = stats.norm.cdf(zb) - stats.norm.cdf(za)
    dw = (stats.norm.pdf(za) - stats.norm.pdf(zb)) / s
    return w, dw


def dr_berbobot(nu, e, t, y, b, ds, w, w_e):
    """theta = E[w tau]/E[w] via fungsi pengaruh; w_e = dw/de (0 bila bobot tidak dianggap fungsi halus dari e)."""
    mu0, mu1 = nu['m'], nu['m'] + nu['tau']
    psi = mu1 - mu0 + t * (y - mu1) / e - (1 - t) * (y - mu0) / (1 - e)
    bw = b * w; W = bw.sum()
    th0 = bw @ psi / W
    kor = b * w_e * (t - e) * (mu1 - mu0 - th0)
    est = float(th0 + kor.sum() / W)
    u = bw * (psi - est) + kor
    se, lo, hi = B.se_ci(ds, u, W, est)
    return dict(est=est, se=se, lo=lo, hi=hi, porsi=float(W / b.sum()))


def semua_bobot(X, t, y, b, ds, rng, kisi=(), Fe=None):
    b = b / b.mean()
    nu = nuisance_cf(X, t, y, b, ds, rng, Fe)
    e = np.clip(expit(nu['eta']), 1e-3, 1 - 1e-3)
    a, h = OV['alpha'], OV['h']
    satu, nol = np.ones_like(e), np.zeros_like(e)
    deta = 1 / (e * (1 - e))
    hasil = {}

    def simpan(lab, est, r):
        r['estimand'] = est; hasil[lab] = r
    simpan(M_RAW, "ATE", dr_berbobot(nu, e, t, y, b, ds, satu, nol))
    simpan(M_TRIM, "ATE", dr_berbobot(nu, B.pangkas(e), t, y, b, ds, satu, nol))
    ind = ((e > a) & (e < 1 - a)).astype(float)
    simpan(M_CRUMP, "theta_crump", dr_berbobot(nu, e, t, y, b, ds, ind, nol))
    simpan(M_ATO, "theta_ato", dr_berbobot(nu, e, t, y, b, ds, e * (1 - e), 1 - 2 * e))
    for lab, s in ((M_T3H, np.full_like(e, h)), (M_T3P, np.sqrt(nu['s2'] + h ** 2))):
        w, dw = bobot_overlap_fuzzy(nu['eta'], s)
        simpan(lab, "theta_h", dr_berbobot(nu, e, t, y, b, ds, w, dw * deta))
        hasil[lab]['w'] = w
    for a_, h_ in kisi:
        if (a_, h_) == (a, h):
            continue
        w, dw = bobot_overlap_fuzzy(nu['eta'], np.sqrt(nu['s2'] + h_ ** 2), a_)
        simpan(label_kisi(a_, h_), estimand_kisi(a_, h_), dr_berbobot(nu, e, t, y, b, ds, w, dw * deta))
    return hasil, nu, e


def tabel(hasil):
    return pd.DataFrame([dict(metode=k, estimand=v['estimand'], RD=v['est'], se=v['se'], ci_bawah=v['lo'],
                              ci_atas=v['hi'], porsi_bobot=v['porsi']) for k, v in hasil.items()])


# ================================================================== IDHS
def gambar_bobot(e, nu, hasil, path, judul):
    fig, ax = plt.subplots(1, 2, figsize=(11, 3.8))
    ax[0].hist(e, bins=60, color='#bfbfbf', label=r'$\hat e(x)$')
    ax[0].set_xlabel(r'propensitas $\hat e(x)$'); ax[0].set_ylabel('frekuensi')
    a2 = ax[0].twinx()
    o = np.argsort(e)
    a2.plot(e[o], hasil[M_T3H]['w'][o], color='#c55a11', lw=1.5, label='w, h tetap')
    a2.scatter(e, hasil[M_T3P]['w'], s=2, color='#1f4e79', alpha=.3, label='w, posterior')
    a2.set_ylim(0, 1.05); a2.set_ylabel('bobot overlap fuzzy w')
    a2.legend(loc='upper center', fontsize=8)
    ax[0].set_title(judul, fontsize=10)
    tab = tabel({k: hasil[k] for k in UTAMA})
    yy = np.arange(len(tab))[::-1]
    ax[1].errorbar(tab.RD, yy, xerr=[tab.RD - tab.ci_bawah, tab.ci_atas - tab.RD], fmt='o', color='#1f4e79', capsize=3)
    ax[1].axvline(0, color='#888', lw=.8)
    ax[1].set_yticks(yy); ax[1].set_yticklabels([f"{m}\n(porsi {p:.0%})" for m, p in zip(tab.metode, tab.porsi_bobot)],
                                                fontsize=7)
    ax[1].set_xlabel('Risk difference')
    fig.tight_layout(); fig.savefig(path, dpi=300, bbox_inches='tight'); plt.close(fig)


def _siapkan(df, n, spec):
    import baseline
    from causal import adjustment
    d, V, G = baseline.siapkan(df, spec)
    T, Y = spec['T'], spec['Y']
    Z, ok, med = adjustment(G, T, Y, spec['laten'])
    X = B.standar(d[Z].values); t = d[T].values.astype(float); y = d[Y].values.astype(float)
    return d, Z, ok, X, t, y, d.bobot.values.astype(float), B.desain(d)


def fitur_e(model, d, Z, X):
    """Matriks fitur propensitas untuk sensitivitas: None = RFF+linear (utama)."""
    if model == 'rff':
        return None
    if model == 'logistik':
        return X
    if model == 'spline':
        return B._basis(d, Z)
    raise ValueError(model)


def diagnostik(e, nu, hasil, b, n_, Z, ok):
    bb = b / b.mean()
    return dict(n=n_, Z=len(Z), teridentifikasi=bool(ok),
                e_lebih_095=float(np.average(e > .95, weights=bb)), e_kurang_005=float(np.average(e < .05, weights=bb)),
                w_lebih_05=float(np.average(hasil[M_T3P]['w'] > .5, weights=bb)),
                sigma_post_median=float(np.median(np.sqrt(nu['s2']))))


def run(df, nama=None):
    lines = []
    for n, spec in C.ANALISIS.items():
        if nama and n != nama:
            continue
        rng = np.random.default_rng([C.SEED, zlib.crc32(("bfdcn3:" + n).encode())])
        out = OUT / n; out.mkdir(parents=True, exist_ok=True)
        d, Z, ok, X, t, y, b, ds = _siapkan(df, n, spec)
        t0 = time.time()
        hasil, nu, e = semua_bobot(X, t, y, b, ds, rng)
        tab = tabel(hasil); tab.insert(0, 'analisis', n); tab['detik'] = time.time() - t0
        tab.to_csv(out / "estimasi.csv", index=False)
        info = diagnostik(e, nu, hasil, b, len(d), Z, ok)
        pd.DataFrame({'e': e, 'w_h': hasil[M_T3H]['w'], 'w_post': hasil[M_T3P]['w'], 'sigma_post': np.sqrt(nu['s2']),
                      'tau': nu['tau'], 'bobot': b}).to_csv(out / "bobot.csv", index=False)
        (out / "info.txt").write_text(f"{info}\nOV={ {k: v for k, v in OV.items() if k in ('alpha', 'h')} }\n",
                                      encoding="utf-8")
        gambar_bobot(e, nu, hasil, out / "bobot_overlap.png", f"{spec['T']} -> {spec['Y']} (n={len(d)})")
        lines.append(f"BFDCN3[{n}] n={len(d)} e>0,95={info['e_lebih_095']:.1%} e<0,05={info['e_kurang_005']:.1%} "
                     f"w>0,5={info['w_lebih_05']:.1%} sigma_post(median)={info['sigma_post_median']:.3f}")
        lines += [f"BFDCN3[{n}]   {r.metode:<42} RD={r.RD:+.4f} [{r.ci_bawah:+.4f},{r.ci_atas:+.4f}] "
                  f"porsi={r.porsi_bobot:.0%}" for r in tab.itertuples()]
    return lines


def sensitivitas(df, nama=None):
    """Sensitivitas model propensitas (protokol, analisis IDHS butir 2): theta_h, porsi, % e ekstrem per model."""
    lines = []
    for n, spec in C.ANALISIS.items():
        if nama and n != nama:
            continue
        out = OUT / n; out.mkdir(parents=True, exist_ok=True)
        d, Z, ok, X, t, y, b, ds = _siapkan(df, n, spec)
        rows = []
        for model in OV['model_e']:
            rng = np.random.default_rng([C.SEED, zlib.crc32(("bfdcn3:" + n).encode())])   # nuisance outcome sama
            hasil, nu, e = semua_bobot(X, t, y, b, ds, rng, Fe=fitur_e(model, d, Z, X))
            inf = diagnostik(e, nu, hasil, b, len(d), Z, ok)
            for lab in (M_TRIM, M_CRUMP, M_ATO, M_T3P):
                r = hasil[lab]
                rows.append(dict(analisis=n, model_e=NAMA_E[model], metode=lab, estimand=r['estimand'], RD=r['est'],
                                 se=r['se'], ci_bawah=r['lo'], ci_atas=r['hi'], porsi_bobot=r['porsi'],
                                 e_lebih_095=inf['e_lebih_095'], e_kurang_005=inf['e_kurang_005']))
            r = hasil[M_T3P]
            lines.append(f"BFDCN3-SENS[{n}] e={model:<8} e>0,95={inf['e_lebih_095']:.1%} theta_h={r['est']:+.4f} "
                         f"[{r['lo']:+.4f},{r['hi']:+.4f}] porsi={r['porsi']:.0%}")
        pd.DataFrame(rows).to_csv(out / "sensitivitas_e.csv", index=False)
    return lines


# ================================================================== simulasi
def _model(X, sk, u=None):
    c1, c2, c3, c0 = sk['koef']
    eta = c1 * X[:, 0] + c2 * X[:, 1] + c3 * X[:, 2] + c0
    if sk['outcome'] == 'linear':
        base = -1.0 + 0.5 * X[:, 0] + 0.4 * X[:, 1] - 0.3 * X[:, 3] + 0.3 * X[:, 4]
    else:   # tak linear: kuadrat, sinus, interaksi (model outcome RFF+linear tetap dipakai -> salah spesifikasi)
        base = -1.2 + 0.5 * (X[:, 0] ** 2 - 1) + 0.6 * np.sin(1.5 * X[:, 1]) + 0.4 * X[:, 2] * X[:, 3] + 0.3 * X[:, 4]
    if u is not None:
        base = base + u
    tau_lin = 0.6 + 0.4 * X[:, 0]
    return eta, base, tau_lin


def bangkit(n, rng, sk, psu_ukuran=20, strata=20):
    X = rng.standard_normal((n, 5)); X[:, 4] = (X[:, 4] > 0).astype(float)
    psu = np.arange(n) // psu_ukuran
    u = rng.normal(0, sk['icc'], psu.max() + 1)[psu] if sk['icc'] > 0 else None
    eta, base, tau_lin = _model(X, sk, u)
    t = rng.binomial(1, expit(eta)).astype(float)
    y = rng.binomial(1, expit(base + tau_lin * t)).astype(float)
    d = pd.DataFrame(X, columns=[f"x{i + 1}" for i in range(5)]).assign(T=t, Y=y, bobot=1.0)
    d['psu'] = psu; d['strata'] = d.psu % strata
    return d, X, t, y


def nilai_benar(rng, sk, kisi=(), N=2_000_000):
    X = rng.standard_normal((N, 5)); X[:, 4] = (X[:, 4] > 0)
    u = rng.normal(0, sk['icc'], N) if sk['icc'] > 0 else None
    eta, base, tau_lin = _model(X, sk, u)
    cate = expit(base + tau_lin) - expit(base)
    e = expit(eta); a = OV['alpha']
    rata = lambda w: float(np.sum(w * cate) / np.sum(w))
    hasil = dict(ATE=float(cate.mean()), theta_crump=rata((e > a) & (e < 1 - a)), theta_ato=rata(e * (1 - e)),
                 theta_h=rata(bobot_overlap_fuzzy(eta, np.full(N, OV['h']))[0]),
                 e_lebih_095=float(np.mean(e > .95)), e_kurang_005=float(np.mean(e < .05)))
    for a_, h_ in kisi:
        hasil[estimand_kisi(a_, h_)] = rata(bobot_overlap_fuzzy(eta, np.full(N, h_), a_)[0])
    return hasil


def daftar_skenario():
    return {**OV['eksplorasi'], **OV['skenario']}


def simulasi(skenario='S1', R=None, progress=None):
    sk = daftar_skenario()[skenario]
    R, n = R or OV['sim_rep'], sk['n']
    kisi = OV['kisi'] if skenario in OV['kisi_skenario'] else ()
    nama_benih = ("bfdcn3:simulasi:" + skenario)
    rng = np.random.default_rng([C.SEED, zlib.crc32(nama_benih.encode())])
    out = OUT / f"simulasi_{skenario}"; out.mkdir(parents=True, exist_ok=True)
    benar = nilai_benar(rng, sk, kisi)
    rows = []
    for rep in range(R):
        d, X, t, y = bangkit(n, rng, sk)
        ds = B.desain(d)
        t0 = time.time()
        hasil, _, _ = semua_bobot(B.standar(X), t, y, np.ones(n), ds, rng, kisi)
        tab = tabel(hasil); tab['detik'] = time.time() - t0
        tab['benar'] = tab.estimand.map(benar); tab['rep'] = rep
        rows.append(tab)
        if progress:
            progress(rep + 1, R)
    pr = pd.concat(rows, ignore_index=True)
    pr['galat'] = pr.RD - pr.benar
    pr['cakup'] = (pr.ci_bawah <= pr.benar) & (pr.benar <= pr.ci_atas)
    pr['lebar'] = pr.ci_atas - pr.ci_bawah
    ring = pr.groupby('metode', sort=False).agg(
        estimand=('estimand', 'first'), benar=('benar', 'first'), rerata=('RD', 'mean'), bias=('galat', 'mean'),
        sd=('RD', 'std'), rmse=('galat', lambda g: np.sqrt(np.mean(g ** 2))), se_rerata=('se', 'mean'),
        cakupan=('cakup', 'mean'), lebar_ci=('lebar', 'mean'), porsi=('porsi_bobot', 'mean'),
        detik=('detik', 'mean')).reset_index()
    pr.to_csv(out / "per_rep.csv", index=False); ring.to_csv(out / "ringkasan.csv", index=False)
    (out / "info.txt").write_text(f"skenario={skenario} ({sk['ket']}) R={R} n={n} sk={sk} alpha={OV['alpha']} "
                                  f"h={OV['h']} benih=[{C.SEED}, crc32('{nama_benih}')]\nnilai benar: {benar}\n",
                                  encoding="utf-8")
    lines = [f"BFDCN3-SIM[{skenario}] R={R} n={n} e>0,95={benar['e_lebih_095']:.1%} e<0,05={benar['e_kurang_005']:.1%} "
             f"ATE={benar['ATE']:.4f} theta_h={benar['theta_h']:.4f} theta_crump={benar['theta_crump']:.4f} "
             f"theta_ato={benar['theta_ato']:.4f}"]
    lines += [f"BFDCN3-SIM[{skenario}] {r.metode:<42} bias={r.bias:+.4f} SD={r.sd:.4f} RMSE={r.rmse:.4f} "
              f"SE={r.se_rerata:.4f} cakupan={r.cakupan:.1%} porsi={r.porsi:.0%}" for r in ring.itertuples()]
    return lines


def hasil_simulasi():
    """Ringkasan simulasi yang sudah ada (eksploratif dan protokol), urut: eksplorasi lalu S1-S5."""
    urut = list(daftar_skenario())
    ada = {p.name[len("simulasi_"):]: p for p in OUT.glob("simulasi_*") if (p / "ringkasan.csv").exists()}
    return {k: pd.read_csv(ada[k] / "ringkasan.csv") for k in urut if k in ada}


if __name__ == "__main__":
    import sys
    print("\n".join(simulasi(sys.argv[1] if len(sys.argv) > 1 else 'S1', R=int(sys.argv[2]) if len(sys.argv) > 2 else 5)))
