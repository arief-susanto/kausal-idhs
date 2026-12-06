"""MENU BFDCN & BASELINE: Bayesian Fuzzy Debiased Causal Network + pembanding, SELARAS dengan naskah CommIT v4.

Modul TAMBAHAN. Tidak mengubah causal.py, baseline.py, config.py, maupun hasil/kausal/; keluaran ke hasil/bfdcn/.
Memakai ulang DAG pakar dan himpunan backdoor Z dari config.ANALISIS (causal.build_dag + causal.adjustment) dan
sampel kasus lengkap baseline.siapkan, sama dengan Studi 1 (CommIT v4).

Konvensi CommIT v4 yang diikuti (Bagian II, Tabel 6):
  * propensitas dipangkas pada persentil ke-1 dan ke-99 (config.TRIM, kuantil, bukan batas tetap);
  * cross-fitting 5 lipatan; lipatan = PSU utuh yang diacak DI DALAM strata (bench_v4.aipw);
  * SE fungsi pengaruh dengan linearisasi desain PSU-dalam-strata (novelty.Desain.var_total), CI = t(df desain),
    df = #PSU - #strata;
  * angka acuan AIPW / g-komputasi = angka beku naskah (naskah/01 Resti/data/kausal/<analisis>/estimasi.csv,
    bootstrap PSU-dalam-strata 500 replikasi). Analisis tanpa angka beku dihitung ulang dengan konvensi yang sama.

Dua tahap BFDCN (dokumen "04 (BFDCN) Bayesian Fuzzy Debiased Causal Network.pdf"):
  TAHAP 1 "pdf"     : rumus APA ADANYA: r_i = Y_i - m(X_i); psi_i = w_i [ (T_i - e)/(e(1-e)) r_i + tau(X_i) ];
                      w_i = (1/n) sum_j mu_ij; theta^(s) = rerata psi_i^(s); Var = varians theta^(s).
  TAHAP 2 "koreksi" : skor AIPW CommIT (Persamaan 2) dengan nuisance posterior Bayes: mu0 = m, mu1 = m + tau,
                      psi_i = mu1 - mu0 + T(Y - mu1)/e - (1-T)(Y - mu0)/(1-e)
                            = tau + (T - e)/(e(1-e)) (Y - m - tau T)          [residual dikurangi tau T]
                      theta_w = sum b w~ psi / sum b w~ (Persamaan 3 dengan bobot fuzzy w~ dinormalisasi);
                      gamma = 0 -> ATE; cross-fitting + SE desain; varians posterior hanya diagnostik.
Pembanding:
  DAG-SCM          : SEM rekursif pada DAG pakar, efek total probit + g-komputasi (baseline.b1_inti), bootstrap PSU.
  Do-calculus      : penyesuaian backdoor = g-komputasi efek utama (CommIT: "main-effects g-computation").
  AIPW (acuan)     : AIPW logistik efek utama, bootstrap PSU 500 (estimator utama CommIT).
  DML-IRM          : AIPW cross-fit dengan pemodel fleksibel (spline kubik natural df 4 + interaksi T x Z), identik
                     dengan baris "cross-fitted AIPW, flexible learners" CommIT (r4_diagnosis_idhs.aipw_cf).

  python main.py bfdcn [analisis] | bfdcn_sim | bfdcn_laporan
"""
import time
import warnings
import zlib
import numpy as np
import pandas as pd
import networkx as nx
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import patsy
import statsmodels.api as sm
from scipy import stats
from scipy.special import expit
from sklearn.linear_model import BayesianRidge, LogisticRegression
import config as C
from causal import build_dag, adjustment, estimate as estimate_backdoor, _fit

warnings.filterwarnings("ignore")

# Pengaturan menu ini sengaja disimpan di sini (bukan config.py) agar berkas sumber angka naskah tidak berubah.
BFDCN = dict(
    gamma=None,        # parameter fuzzy; None -> 1/p (p = |Z|, X distandardisasi)
    ell2=None,         # lengthscale^2 kernel GP; None -> p
    D=300,             # banyak random Fourier features
    S=200,             # banyak sampel posterior
    C_logit=4.0,       # varians prior koefisien logit-GP (amplitudo kernel propensity)
    K=5,               # lipatan cross-fitting (CommIT: 5)
    boot=500,          # bootstrap PSU-dalam-strata (CommIT: 500)
    acuan_beku=True,   # pakai angka beku CommIT untuk do-calculus dan AIPW acuan bila tersedia
    sim_rep=200, sim_n=4000, sim_boot=100,
)
BEKU = C.ROOT / "naskah" / "01 Resti" / "data"


# ================================================================== alat bersama
def standar(X):
    X = np.asarray(X, float)
    sd = X.std(0); sd[sd == 0] = 1
    return (X - X.mean(0)) / sd


def hiper(p):
    g = BFDCN['gamma'] if BFDCN['gamma'] is not None else 1.0 / p
    l2 = BFDCN['ell2'] if BFDCN['ell2'] is not None else float(p)
    return g, l2


def pangkas(e):
    """Pemangkasan propensitas pada persentil config.TRIM (CommIT: ke-1 dan ke-99); matriks -> per kolom."""
    lo, hi = np.quantile(e, C.TRIM, axis=0)
    return np.clip(e, lo, hi)


def desain(d):
    import novelty
    return novelty.Desain(d)


def lipatan(ds, K, rng):
    """Lipatan cross-fitting = PSU utuh diacak di dalam strata (identik dengan bench_v4.aipw)."""
    lip_psu = np.empty(ds.npsu, dtype=int)
    for h in range(len(ds.nh)):
        ix = np.flatnonzero(ds.h == h); lip_psu[ix] = rng.permutation(len(ix)) % K
    return lip_psu[ds.pc]


def se_ci(ds, u, W, est):
    """SE linearisasi desain dari kontribusi u_i (total sum u_i / W) + CI t(df desain), seperti CommIT."""
    se = float(np.sqrt(ds.var_total(u / W)[0]))
    q = stats.t.ppf(0.975, ds.df)
    return se, est - q * se, est + q * se


def bobot_fuzzy(X, gamma, b=None, blok=500):
    """w_i = sum_j b_j mu_ij / sum_j b_j, mu_ij = exp(-gamma |x_i - x_j|^2); b = None -> (1/n) sum_j mu_ij (PDF)."""
    n = len(X)
    if gamma == 0:
        return np.ones(n)
    b = np.ones(n) if b is None else np.asarray(b, float)
    sq = (X ** 2).sum(1); w = np.empty(n)
    for i in range(0, n, blok):
        d2 = np.maximum(sq[i:i + blok, None] + sq[None, :] - 2 * X[i:i + blok] @ X.T, 0)
        w[i:i + blok] = np.exp(-gamma * d2) @ b / b.sum()
    return w


class RFF:
    """phi(x) = sqrt(2/D) cos(W'x + c), W ~ N(0, 2*laju I): k(x,x') ~ exp(-laju |x-x'|^2)."""
    def __init__(self, p, D, laju, rng):
        self.W = rng.normal(0, np.sqrt(2 * laju), (p, D)); self.c = rng.uniform(0, 2 * np.pi, D); self.D = D

    def __call__(self, X):
        return np.sqrt(2 / self.D) * np.cos(X @ self.W + self.c)


def chol(M):
    M = (M + M.T) / 2
    for e in (0, 1e-10, 1e-8, 1e-6, 1e-4):
        try:
            return np.linalg.cholesky(M + e * np.eye(len(M)))
        except np.linalg.LinAlgError:
            pass
    v, Q = np.linalg.eigh(M)
    return Q * np.sqrt(np.clip(v, 0, None))


def posterior_nuisance(Fa, ta, ya, ba, Fb, S, rng):
    """Latih posterior pada (Fa, ta, ya, bobot ba); kembalikan sampel m, tau, e MENTAH di Fb (n_b x S)."""
    D = Fa.shape[1]
    G = np.hstack([Fa, Fa * ta[:, None], ta[:, None]])
    br = BayesianRidge(fit_intercept=True, max_iter=500, compute_score=False).fit(G, ya, sample_weight=ba)
    Bs = br.coef_[:, None] + chol(br.sigma_) @ rng.standard_normal((G.shape[1], S))
    y_off = br.intercept_ + br.X_offset_ @ br.coef_
    a_s = y_off - br.X_offset_ @ Bs
    m = Fb @ Bs[:D] + a_s
    tau = Fb @ Bs[D:2 * D] + Bs[2 * D]
    Cl = BFDCN['C_logit']
    lr = LogisticRegression(C=Cl, max_iter=2000).fit(Fa, ta, sample_weight=ba)
    F1 = np.hstack([np.ones((len(Fa), 1)), Fa])
    pa = lr.predict_proba(Fa)[:, 1]
    H = (F1 * (ba * pa * (1 - pa))[:, None]).T @ F1 + np.diag(np.r_[1e-6, np.full(D, 1 / Cl)])
    mu = np.r_[lr.intercept_, lr.coef_.ravel()]
    Th = mu[:, None] + chol(np.linalg.inv(H)) @ rng.standard_normal((D + 1, S))
    e = expit(np.hstack([np.ones((len(Fb), 1)), Fb]) @ Th)
    return m, tau, e


def baris(metode, estimand, est, se=np.nan, lo=np.nan, hi=np.nan, **kw):
    return dict(metode=metode, estimand=estimand, RD=est, se=se, ci_bawah=lo, ci_atas=hi, **kw)


# ================================================================== BFDCN tahap 1 (rumus PDF apa adanya)
def bfdcn_pdf(X, t, y, rng):
    n, p = X.shape; S, D = BFDCN['S'], BFDCN['D']
    g, l2 = hiper(p)
    w = bobot_fuzzy(X, g)                                     # langkah 1: w_i = (1/n) sum_j mu_ij
    F = RFF(p, D, g + 1 / l2, rng)(X)                         # langkah 2: prior GP berkernel fuzzy
    m, tau, e = posterior_nuisance(F, t, y, np.ones(n), F, S, rng)   # langkah 3: sampel posterior (data penuh)
    e = pangkas(e)                                            # penjaga positivitas, konvensi CommIT
    r = y[:, None] - m                                        # langkah 4: r_i = Y_i - m^(s)(X_i)
    psi = w[:, None] * ((t[:, None] - e) / (e * (1 - e)) * r + tau)
    th = psi.mean(0)
    est, var = th.mean(), th.var()                            # langkah 5-6
    info = dict(gamma=g, ell2=l2, w_rerata=w.mean(), w_min=w.min(), w_maks=w.max())
    return dict(est=est, se=np.sqrt(var), lo=np.quantile(th, .025), hi=np.quantile(th, .975),
                theta_s=th, w=w, info=info)


# ================================================================== BFDCN tahap 2 (skor AIPW CommIT + posterior)
def bfdcn_koreksi(X, t, y, b, ds, rng):
    n, p = X.shape; S, D = BFDCN['S'], BFDCN['D']
    g, l2 = hiper(p)
    b = b / b.mean()
    w = bobot_fuzzy(X, g, b)                                  # KDE berbobot survei
    w = w / np.average(w, weights=b)                          # normalisasi: rerata berbobot = 1
    F = RFF(p, D, g + 1 / l2, rng)(X)
    lip = lipatan(ds, BFDCN['K'], rng)                        # PSU utuh di dalam strata
    m, tau, e = (np.empty((n, S)) for _ in range(3))
    for k in range(BFDCN['K']):
        tr, te = lip != k, lip == k
        m[te], tau[te], e[te] = posterior_nuisance(F[tr], t[tr], y[tr], b[tr], F[te], S, rng)
    e = pangkas(e)                                            # persentil 1-99 per sampel posterior
    mu0, mu1 = m, m + tau
    pseudo = mu1 - mu0 + t[:, None] * (y[:, None] - mu1) / e - (1 - t[:, None]) * (y[:, None] - mu0) / (1 - e)
    hasil = {}
    for nama, ww in (('fuzzy', w), ('ate', np.ones(n))):
        bw = b * ww
        th = bw @ pseudo / bw.sum()
        est = float(th.mean())
        se, lo, hi = se_ci(ds, bw * (pseudo.mean(1) - est), bw.sum(), est)
        hasil[nama] = dict(est=est, se=se, lo=lo, hi=hi, theta_s=th, se_sampling=se, se_posterior=float(th.std()))
    hasil['w'] = w
    hasil['info'] = dict(gamma=g, ell2=l2, w_min=w.min(), w_maks=w.max())
    return hasil


# ================================================================== pembanding
def _basis(d, Z):
    """Spline kubik natural (df 4) untuk kovariat kontinu, apa adanya untuk diskret; distandardisasi (CommIT r4)."""
    kol = []
    for z in Z:
        x = d[z].astype(float).values
        kol.append(np.asarray(patsy.dmatrix("cr(x, df=4) - 1", {"x": x})) if len(np.unique(x)) > 5 else x[:, None])
    X = np.column_stack(kol) if kol else np.zeros((len(d), 0))
    sd = X.std(0)
    return (X - X.mean(0)) / np.where(sd > 0, sd, 1)


def _fit_pred(y, X, w, Xb):
    try:
        return np.asarray(_fit(y, X, w).predict(sm.add_constant(Xb, has_constant='add')))
    except Exception:
        return np.full(len(Xb), np.average(y, weights=w))


def dml_fleksibel(d, T, Y, Z, ds, nama):
    """AIPW cross-fit, pemodel fleksibel (spline + interaksi T x Z per lengan), lipatan PSU-dalam-strata, SE desain.
    Benih [SEED, crc32(nama)] sama dengan r4_diagnosis_idhs.py, sehingga angka IDHS identik dengan CommIT v4."""
    t, y, w = d[T].values.astype(float), d[Y].values.astype(float), d.bobot.values.astype(float)
    X = _basis(d, Z)
    lip = lipatan(ds, BFDCN['K'], np.random.default_rng([C.SEED, zlib.crc32(nama.encode())]))
    m1, m0, e = (np.zeros(len(d)) for _ in range(3))
    for k in range(BFDCN['K']):
        tr, te = lip != k, lip == k
        e[te] = _fit_pred(t[tr], X[tr], w[tr], X[te])
        a, b_ = tr & (t == 1), tr & (t == 0)
        m1[te] = _fit_pred(y[a], X[a], w[a], X[te]); m0[te] = _fit_pred(y[b_], X[b_], w[b_], X[te])
    e = pangkas(e)
    psi = m1 - m0 + t * (y - m1) / e - (1 - t) * (y - m0) / (1 - e)
    rd = float(np.average(psi, weights=w))
    se, lo, hi = se_ci(ds, w * (psi - rd), w.sum(), rd)
    return dict(est=rd, se=se, lo=lo, hi=hi)


def acuan_beku(nama):
    """Angka beku CommIT (bootstrap PSU 500) untuk g-komputasi dan AIPW, atau None."""
    f = BEKU / "kausal" / nama / "estimasi.csv"
    if not (BFDCN['acuan_beku'] and f.exists()):
        return None
    t = pd.read_csv(f, index_col=0)
    return {k: dict(est=t.loc[k, 'estimasi'], se=t.loc[k, 'se_boot'], lo=t.loc[k, 'ci_bawah'], hi=t.loc[k, 'ci_atas'])
            for k in ('gcomp_RD', 'aipw_RD')}


def backdoor_boot(d, T, Y, Z, B, rng):
    """g-komputasi dan AIPW logistik efek utama (causal.estimate) + bootstrap PSU-dalam-strata."""
    import baseline
    r0 = estimate_backdoor(d, T, Y, Z)[0]
    bs = baseline.boot(d, lambda x: {k: estimate_backdoor(x, T, Y, Z)[0][k] for k in ('gcomp_RD', 'aipw_RD')},
                       B, rng) if B else pd.DataFrame()
    out = {}
    for k in ('gcomp_RD', 'aipw_RD'):
        out[k] = dict(est=r0[k]) if bs.empty else dict(est=r0[k], se=bs[k].std(), lo=bs[k].quantile(.025),
                                                      hi=bs[k].quantile(.975))
    out['boot'] = len(bs)
    return out


def dag_scm(d, V, Ge, T, Y, B, rng):
    """SEM rekursif pada DAG pakar; efek total skala probabilitas (probit + g-komputasi lewat mediator)."""
    import baseline
    f = lambda x: {'RD': baseline.b1_inti(x, V, Ge, T, Y)[0]['probit_RD']}
    est = f(d)['RD']
    bs = baseline.boot(d, f, B, rng) if B else None
    if bs is None or bs.empty:
        return dict(est=est)
    return dict(est=est, se=bs.RD.std(), lo=bs.RD.quantile(.025), hi=bs.RD.quantile(.975), boot=len(bs))


# ================================================================== semua metode pada satu dataset
def semua_metode(d, V, G, T, Y, Z, rng, B, nama):
    X = standar(d[Z].values); t = d[T].values.astype(float); y = d[Y].values.astype(float)
    b = d.bobot.values.astype(float)
    ds = desain(d)
    Ge = G.subgraph(V).copy()
    rows = []
    t0 = time.time(); r = dag_scm(d, V, Ge, T, Y, B, rng)
    rows.append(baris('DAG-SCM (SEM probit, DAG pakar)', 'ATE (efek total)', r['est'], r.get('se', np.nan),
                      r.get('lo', np.nan), r.get('hi', np.nan), detik=time.time() - t0,
                      catatan=f"bootstrap PSU {r.get('boot', 0)}", sumber="dihitung"))
    t0 = time.time(); beku = acuan_beku(nama)
    if beku is None:
        bb = backdoor_boot(d, T, Y, Z, B, rng); src, cat = "dihitung", f"bootstrap PSU {bb['boot']}"
    else:
        bb = beku; src, cat = "angka beku CommIT v4", "bootstrap PSU 500 (naskah/01 Resti/data/kausal)"
    dt = time.time() - t0
    for k, lab in (('gcomp_RD', 'Do-calculus (backdoor g-komputasi efek utama)'),
                   ('aipw_RD', 'AIPW logistik (estimator utama CommIT)')):
        q = bb[k]
        rows.append(baris(lab, 'ATE', q['est'], q.get('se', np.nan), q.get('lo', np.nan), q.get('hi', np.nan),
                          detik=dt, catatan=cat, sumber=src))
    t0 = time.time(); r = dml_fleksibel(d, T, Y, Z, ds, nama)
    rows.append(baris('DML-IRM (AIPW cross-fit, spline + interaksi)', 'ATE', r['est'], r['se'], r['lo'], r['hi'],
                      detik=time.time() - t0, catatan="K=5 PSU-dalam-strata, SE desain, CI t(df)", sumber="dihitung"))
    t0 = time.time(); r1 = bfdcn_pdf(X, t, y, rng)
    rows.append(baris('BFDCN tahap 1 (rumus PDF)', 'tidak jelas (lihat catatan)', r1['est'], r1['se'], r1['lo'], r1['hi'],
                      detik=time.time() - t0, sumber="dihitung",
                      catatan=f"w rerata={r1['info']['w_rerata']:.3f}; CI = kuantil posterior theta^(s)"))
    t0 = time.time(); r2 = bfdcn_koreksi(X, t, y, b, ds, rng); dt = time.time() - t0
    for k, lab, est_ in (('fuzzy', 'BFDCN tahap 2 (koreksi, fuzzy)', 'theta_w (ATE berbobot kepadatan)'),
                         ('ate', 'BFDCN tahap 2 (koreksi, gamma=0)', 'ATE')):
        q = r2[k]
        rows.append(baris(lab, est_, q['est'], q['se'], q['lo'], q['hi'], detik=dt, sumber="dihitung",
                          catatan=f"SE desain, CI t(df); se posterior (diagnostik)={q['se_posterior']:.4f}"))
    return pd.DataFrame(rows), dict(t1=r1, t2=r2)


def forest(tab, judul, path, benar=None):
    fig, ax = plt.subplots(figsize=(8, 0.55 * len(tab) + 1.2))
    yy = np.arange(len(tab))[::-1]
    ax.errorbar(tab.RD, yy, xerr=[tab.RD - tab.ci_bawah, tab.ci_atas - tab.RD], fmt='o', color='#1f4e79', capsize=3)
    ax.axvline(0, color='#888', lw=.8)
    if benar is not None:
        ax.axvline(benar, color='#c00000', ls='--', lw=1, label='efek benar'); ax.legend(loc='best', fontsize=8)
    ax.set_yticks(yy); ax.set_yticklabels(tab.metode, fontsize=8); ax.set_xlabel('Risk difference')
    ax.set_title(judul, fontsize=10); fig.tight_layout(); fig.savefig(path, dpi=150); plt.close(fig)


def gambar_posterior(tamb, path, dpi=400):
    fig, ax = plt.subplots(1, 3, figsize=(13, 3.8))
    ax[0].hist(tamb['t1']['theta_s'], bins=30, color='#7f7f7f')
    ax[0].set_title(r'Tahap 1: $\theta^{(s)}$', fontsize=11); ax[0].set_xlabel('RD', fontsize=9)
    ax[0].set_ylabel('frekuensi', fontsize=9)
    ax[1].hist(tamb['t2']['fuzzy']['theta_s'], bins=30, color='#1f4e79', alpha=.7, label=r'fuzzy ($\theta_w$)')
    ax[1].hist(tamb['t2']['ate']['theta_s'], bins=30, color='#c55a11', alpha=.6, label=r'$\gamma=0$ (ATE)')
    ax[1].legend(fontsize=9); ax[1].set_title(r'Tahap 2: $\theta^{(s)}$', fontsize=11); ax[1].set_xlabel('RD', fontsize=9)
    ax[2].hist(tamb['t1']['w'], bins=40, color='#7f7f7f', alpha=.7, label='tahap 1 (mentah)')
    ax[2].hist(tamb['t2']['w'], bins=40, color='#1f4e79', alpha=.6, label='tahap 2 (dinormalisasi)')
    ax[2].legend(fontsize=9); ax[2].set_title(r'Bobot fuzzy $w_i$', fontsize=11); ax[2].set_xlabel(r'$w_i$', fontsize=9)
    from matplotlib.ticker import MaxNLocator
    for a in ax:
        a.tick_params(labelsize=8.5); a.grid(alpha=.25)
        a.xaxis.set_major_locator(MaxNLocator(5))
    for a in ax[1:]:
        a.set_ylim(0, a.get_ylim()[1] * 1.3)      # ruang untuk legenda
    fig.tight_layout(); fig.savefig(path, dpi=dpi, bbox_inches='tight'); plt.close(fig)


# ================================================================== IDHS
def run(df, nama=None, progress=None):
    import baseline
    lines = []
    for n, spec in C.ANALISIS.items():
        if nama and n != nama:
            continue
        rng = np.random.default_rng([C.SEED, zlib.crc32(("bfdcn:" + n).encode())])
        out = C.OUT / "bfdcn" / n; out.mkdir(parents=True, exist_ok=True)
        d, V, G = baseline.siapkan(df, spec)        # kasus lengkap pada node teramati DAG pakar (sama untuk semua metode)
        T, Y = spec['T'], spec['Y']
        Z, ok, med = adjustment(G, T, Y, spec['laten'])
        if progress:
            progress(n)
        tab, tamb = semua_metode(d, V, G, T, Y, Z, rng, BFDCN['boot'], n)
        tab.insert(0, 'analisis', n)
        tab.to_csv(out / "estimasi.csv", index=False)
        pd.DataFrame({'tahap1': tamb['t1']['theta_s'], 'tahap2_fuzzy': tamb['t2']['fuzzy']['theta_s'],
                      'tahap2_gamma0': tamb['t2']['ate']['theta_s']}).to_csv(out / "posterior_theta.csv", index=False)
        forest(tab, f"{T} -> {Y} (n={len(d)})", out / "forest.png")
        gambar_posterior(tamb, out / "posterior.png")
        (out / "info.txt").write_text(
            f"n={len(d)} |Z|={len(Z)} teridentifikasi={ok}\nZ: {', '.join(Z)}\nmediator: {', '.join(med) or '-'}\n"
            f"BFDCN={BFDCN}\ntahap1: {tamb['t1']['info']}\ntahap2: {tamb['t2']['info']}\n", encoding="utf-8")
        lines.append(f"BFDCN[{n}] {T}->{Y} n={len(d)} |Z|={len(Z)} identifikasi={'YA' if ok else 'TIDAK'}")
        lines += [f"BFDCN[{n}]   {r.metode:<46} RD={r.RD:+.4f} [{r.ci_bawah:+.4f},{r.ci_atas:+.4f}]"
                  for r in tab.itertuples()]
    return lines


# ================================================================== simulasi validasi (efek benar diketahui)
def bangkit(n, rng, p=5, psu_ukuran=20, strata=20):
    X = rng.standard_normal((n, p))
    X[:, 4] = (X[:, 4] > 0).astype(float)
    e = expit(0.6 * X[:, 0] - 0.5 * X[:, 1] + 0.4 * X[:, 2] - 0.3)
    t = rng.binomial(1, e).astype(float)
    base = -1.0 + 0.5 * X[:, 0] + 0.4 * X[:, 1] - 0.3 * X[:, 3] + 0.3 * X[:, 4]
    tau_lin = 0.6 + 0.4 * X[:, 0]
    cate = expit(base + tau_lin) - expit(base)
    y = rng.binomial(1, expit(base + tau_lin * t)).astype(float)
    cols = [f"x{i + 1}" for i in range(p)]
    d = pd.DataFrame(X, columns=cols).assign(T=t, Y=y, bobot=1.0)
    d['psu'] = np.arange(n) // psu_ukuran
    d['strata'] = d.psu % strata
    return d, cols, cate


def ate_benar(rng, N=2_000_000):
    X = rng.standard_normal((N, 5)); X[:, 4] = (X[:, 4] > 0)
    base = -1.0 + 0.5 * X[:, 0] + 0.4 * X[:, 1] - 0.3 * X[:, 3] + 0.3 * X[:, 4]
    return float(np.mean(expit(base + 0.6 + 0.4 * X[:, 0]) - expit(base)))


def simulasi(R=None, n=None, B=None, progress=None):
    R, n, B = R or BFDCN['sim_rep'], n or BFDCN['sim_n'], BFDCN['sim_boot'] if B is None else B
    rng = np.random.default_rng([C.SEED, zlib.crc32(b"bfdcn:simulasi")])
    out = C.OUT / "bfdcn" / "simulasi"; out.mkdir(parents=True, exist_ok=True)
    ate = ate_benar(rng)
    G0 = nx.DiGraph()
    rows = []
    for rep in range(R):
        d, cols, cate = bangkit(n, rng)
        G = G0.copy()
        G.add_edges_from([(c, 'T') for c in ('x1', 'x2', 'x3')] + [(c, 'Y') for c in ('x1', 'x2', 'x4', 'x5')]
                         + [('T', 'Y')]); G.add_nodes_from(cols)
        V = cols + ['T', 'Y']
        tab, tamb = semua_metode(d, V, G, 'T', 'Y', cols, rng, B, 'simulasi')
        # theta_w benar (bersyarat pada X sampel): rerata CATE berbobot w~ tahap 2
        w = tamb['t2']['w']; thw = float(np.average(cate, weights=w))
        tab['benar'] = np.where(tab.estimand.str.startswith('theta_w'), thw, ate)
        tab['rep'] = rep
        rows.append(tab)
        if progress:
            progress(rep + 1, R)
    pr = pd.concat(rows, ignore_index=True)
    pr['galat'] = pr.RD - pr.benar
    pr['cakup'] = (pr.ci_bawah <= pr.benar) & (pr.benar <= pr.ci_atas)
    ring = pr.groupby('metode', sort=False).agg(
        estimand=('estimand', 'first'), benar=('benar', 'mean'), rerata=('RD', 'mean'), bias=('galat', 'mean'),
        sd=('RD', 'std'), rmse=('galat', lambda g: np.sqrt(np.mean(g ** 2))), se_rerata=('se', 'mean'),
        cakupan=('cakup', 'mean'), detik=('detik', 'mean')).reset_index()
    pr.to_csv(out / "per_rep.csv", index=False); ring.to_csv(out / "ringkasan.csv", index=False)
    t0 = pr[pr.rep == 0].reset_index(drop=True)
    forest(t0, f"Simulasi replikasi 1 (n={n}); ATE benar={ate:.4f}", out / "forest_rep1.png", benar=ate)
    lines = [f"BFDCN-SIM R={R} n={n} ATE benar={ate:+.4f}"]
    lines += [f"BFDCN-SIM {r.metode:<36} bias={r.bias:+.4f} RMSE={r.rmse:.4f} cakupan={r.cakupan:.0%}"
              for r in ring.itertuples()]
    return lines


if __name__ == "__main__":
    import sys
    print("\n".join(simulasi(R=int(sys.argv[1]) if len(sys.argv) > 1 else 3)))
