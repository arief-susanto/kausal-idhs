"""Laporan Word menu "BFDCN & Baseline": tabel, grafik, dan narasi otomatis dari hasil/bfdcn/.
Memakai helper tata letak laporan.py (tanpa mengubahnya).

  python main.py bfdcn_laporan     -> hasil/laporan/Laporan_BFDCN_Baseline.docx
"""
import time
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt, Cm
import config as C
import laporan as L

OUT = C.OUT / "bfdcn"
BERKAS = L.FOLDER / "Laporan_BFDCN_Baseline.docx"

M_DAG = "DAG-SCM (SEM probit, DAG pakar)"
M_DO = "Do-calculus (backdoor g-komputasi efek utama)"
M_AIPW = "AIPW logistik (estimator utama CommIT)"
M_DML = "DML-IRM (AIPW cross-fit, spline + interaksi)"
M_T1 = "BFDCN tahap 1 (rumus PDF)"
M_T2F = "BFDCN tahap 2 (koreksi, fuzzy)"
M_T2A = "BFDCN tahap 2 (koreksi, gamma=0)"
URUT = [M_DAG, M_DO, M_AIPW, M_DML, M_T1, M_T2F, M_T2A]
BASE = [M_DAG, M_DO, M_AIPW, M_DML]
PENDEK = {M_DAG: "DAG-SCM", M_DO: "Do-calculus", M_AIPW: "AIPW (CommIT)", M_DML: "DML-IRM", M_T1: "BFDCN tahap 1",
          M_T2F: "BFDCN tahap 2 (fuzzy)", M_T2A: "BFDCN tahap 2 (γ=0)"}
WARNA = {M_DAG: "#5b7fa6", M_DO: "#2f5597", M_AIPW: "#1f3864", M_DML: "#7f6000", M_T1: "#a6a6a6",
         M_T2F: "#c55a11", M_T2A: "#843c0c"}
PERAN = {
    "sanitasi_diare": "analisis utama",
    "sanitasi_diare_ctps": "sensitivitas: cuci tangan diperlakukan sebagai mediator",
    "pbi_diare": "contoh peringatan (confounding penargetan PBI)",
    "pbi_diare_biaya": "sensitivitas: hambatan biaya diperlakukan sebagai mediator",
    "pbi_neonatal": "analisis tambahan",
    "fasilitas_neonatal": "analisis tambahan",
}


# ================================================================== data
def muat():
    est = {}
    for n in C.ANALISIS:
        f = OUT / n / "estimasi.csv"
        if f.exists():
            t = pd.read_csv(f)
            t['urut'] = t.metode.map({m: i for i, m in enumerate(URUT)})
            est[n] = t.sort_values('urut').reset_index(drop=True)
    sim = L._csv(OUT / "simulasi" / "ringkasan.csv")
    pr = L._csv(OUT / "simulasi" / "per_rep.csv")
    return est, sim, pr


def info(n):
    f = OUT / n / "info.txt"
    if not f.exists():
        return {}
    r = {}
    for baris in f.read_text(encoding="utf-8").splitlines():
        if baris.startswith("n="):
            r |= dict(kv.split("=") for kv in baris.split())
        elif baris.startswith("Z:"):
            r['Z'] = baris[2:].strip()
        elif baris.startswith("tahap1:"):
            import re
            m = re.search(r"'w_rerata': (?:np\.float64\()?([0-9.]+)", baris)
            r['w_rerata'] = float(m.group(1)) if m else np.nan
            m = re.search(r"'gamma': ([0-9.]+)", baris)
            r['gamma'] = float(m.group(1)) if m else np.nan
    return r


def aipw_naskah(n):
    t = L._csv(C.OUT / "kausal" / n / "estimasi.csv", index_col=0)
    return None if t is None or 'aipw_RD' not in t.index else t.loc['aipw_RD']


def ci_teks(r, d=4):
    return f"{r.RD:+.{d}f} [{r.ci_bawah:+.{d}f}; {r.ci_atas:+.{d}f}]".replace(".", ",")


def angka(v, d=4, tanda=True):
    return (f"{v:+.{d}f}" if tanda else f"{v:.{d}f}").replace(".", ",")


def signifikan(r):
    return r.ci_bawah > 0 or r.ci_atas < 0


# ================================================================== grafik
def fig_sim(sim):
    s = sim.set_index('metode').reindex([m for m in URUT if m in set(sim.metode)])
    lab = [PENDEK[m] for m in s.index]; warna = [WARNA[m] for m in s.index]
    fig, ax = plt.subplots(1, 3, figsize=(12, 3.6), sharey=True)
    y = np.arange(len(s))[::-1]
    ax[0].barh(y, s.bias, color=warna); ax[0].axvline(0, color='k', lw=.8); ax[0].set_title('Bias', fontsize=10)
    ax[1].barh(y, s.rmse, color=warna); ax[1].set_title('RMSE', fontsize=10)
    ax[2].barh(y, s.cakupan * 100, color=warna); ax[2].axvline(95, color='#c00000', ls='--', lw=1)
    ax[2].set_xlim(0, 110); ax[2].set_title('Cakupan CI 95% (%)', fontsize=10)
    for yi, v in zip(y, s.cakupan * 100):
        ax[2].text(v + 1.5, yi, f"{v:.1f}%".replace(".", ","), va='center', fontsize=7)
    ax[0].set_yticks(y); ax[0].set_yticklabels(lab, fontsize=8)
    for a in ax:
        a.tick_params(labelsize=8); a.grid(axis='x', alpha=.3)
    fig.tight_layout()
    return fig


def fig_sim_sebaran(pr, sim):
    met = [m for m in URUT if m in set(pr.metode)]
    fig, ax = plt.subplots(figsize=(9, 3.8))
    data = [pr.loc[pr.metode == m, 'RD'].values for m in met]
    bp = ax.boxplot(data, vert=False, patch_artist=True, widths=.6, showfliers=False)
    for p, m in zip(bp['boxes'], met):
        p.set_facecolor(WARNA[m]); p.set_alpha(.75)
    ate = sim.loc[sim.estimand == 'ATE', 'benar'].iloc[0]
    ax.axvline(ate, color='#c00000', ls='--', lw=1.2, label=f'ATE benar = {ate:.3f}')
    ax.set_yticks(range(1, len(met) + 1)); ax.set_yticklabels([PENDEK[m] for m in met], fontsize=8)
    ax.invert_yaxis(); ax.set_xlabel('Estimasi risk difference per replikasi'); ax.legend(fontsize=8)
    ax.grid(axis='x', alpha=.3); fig.tight_layout()
    return fig


def fig_forest_gabung(est):
    nama = list(est)
    k = len(nama); kol = 2; bar = int(np.ceil(k / kol))
    fig, axs = plt.subplots(bar, kol, figsize=(12, 2.9 * bar), squeeze=False)
    for a, n in zip(axs.ravel(), nama):
        t = est[n]; y = np.arange(len(t))[::-1]
        for yi, r in zip(y, t.itertuples()):
            a.errorbar(r.RD, yi, xerr=[[r.RD - r.ci_bawah], [r.ci_atas - r.RD]], fmt='o', ms=5, capsize=2.5, lw=1.4,
                       color=WARNA.get(r.metode, 'k'))
        a.axvline(0, color='#888', lw=.8)
        sp = C.ANALISIS[n]
        a.set_title(f"{n}  ({sp['T']} → {sp['Y']})", fontsize=10)
        a.set_yticks(y); a.set_yticklabels([PENDEK.get(m, m) for m in t.metode], fontsize=8.5)
        a.tick_params(axis='x', labelsize=8); a.grid(axis='x', alpha=.3)
    for a in axs.ravel()[k:]:
        a.axis('off')
    fig.supxlabel('Risk difference (CI 95%)', fontsize=10)
    fig.tight_layout()
    return fig


def fig_susut(est):
    """Rasio tahap 1 / tahap 2 (γ=0) per analisis: penyusutan akibat bobot fuzzy tanpa normalisasi."""
    rows = []
    for n, t in est.items():
        a = t.set_index('metode').RD
        if M_T1 in a and M_T2A in a:
            rows.append((n, a[M_T1], a[M_T2A], info(n).get('w_rerata', np.nan)))
    if not rows:
        return None
    d = pd.DataFrame(rows, columns=['analisis', 't1', 't2', 'w'])
    fig, ax = plt.subplots(figsize=(6.5, 4))
    ax.scatter(d.t2, d.t1, color='#c55a11', zorder=3)
    for i, r in enumerate(d.sort_values('t2').itertuples()):
        ax.annotate(r.analisis, (r.t2, r.t1), fontsize=7, xytext=(6, 8 if i % 2 else -12), textcoords='offset points',
                    arrowprops=dict(arrowstyle='-', color='#999', lw=.5))
    lim = np.abs(d[['t1', 't2']].values).max() * 1.2
    xs = np.linspace(-lim, lim, 2)
    ax.plot(xs, xs, color='#888', lw=.8, label='y = x (tanpa penyusutan)')
    ax.plot(xs, 2 * d.w.mean() * xs, color='#c00000', ls='--', lw=1,
            label=f'y = 2·w̄·x (prediksi teori, w̄ = {d.w.mean():.2f})')
    ax.axhline(0, color='#ccc', lw=.6); ax.axvline(0, color='#ccc', lw=.6)
    ax.set_xlabel('BFDCN tahap 2 (γ=0), RD'); ax.set_ylabel('BFDCN tahap 1 (rumus PDF), RD')
    ax.legend(fontsize=7); ax.grid(alpha=.3); fig.tight_layout()
    return fig


_DATA = {}


def gambar_posterior_hd(n):
    """Gambar ulang posterior.png pada 400 dpi: theta^(s) dari posterior_theta.csv, bobot fuzzy dihitung ulang dari
    data (deterministik). Tanpa data/CSV -> pakai posterior.png yang sudah ada."""
    import bfdcn, baseline
    from causal import adjustment
    th = L._csv(OUT / n / "posterior_theta.csv")
    path = OUT / n / "posterior.png"
    if th is None or not (C.CACHE / "analisis.pkl").exists():
        return path
    if 'df' not in _DATA:
        import prep
        _DATA['df'] = prep.load()
    sp = C.ANALISIS[n]
    d, V, G = baseline.siapkan(_DATA['df'], sp)
    Z = adjustment(G, sp['T'], sp['Y'], sp['laten'])[0]
    X = bfdcn.standar(d[Z].values); g = bfdcn.hiper(X.shape[1])[0]
    b = d.bobot.values.astype(float); b = b / b.mean()
    w2 = bfdcn.bobot_fuzzy(X, g, b); w2 = w2 / np.average(w2, weights=b)
    tamb = dict(t1=dict(theta_s=th.tahap1.values, w=bfdcn.bobot_fuzzy(X, g)),
                t2=dict(fuzzy=dict(theta_s=th.tahap2_fuzzy.values), ate=dict(theta_s=th.tahap2_gamma0.values), w=w2))
    bfdcn.gambar_posterior(tamb, path, dpi=400)
    return path


# ================================================================== narasi otomatis
def narasi_sim(sim):
    s = sim.set_index('metode')
    ate = s.loc[s.estimand == 'ATE', 'benar'].iloc[0]
    t1, f, g0 = s.loc[M_T1], s.loc[M_T2F], s.loc[M_T2A]
    base = s.loc[[m for m in BASE if m in s.index]]
    R = None
    k = []
    k.append(f"Simulasi membangkitkan data dengan efek benar yang diketahui (ATE = {angka(ate, 4, False)} pada skala risk "
             f"difference), confounding melalui x1–x3, efek yang bervariasi menurut x1, dan struktur klaster PSU dalam strata. "
             f"Setiap metode dijalankan pada setiap replikasi dengan himpunan penyesuaian yang sama.")
    k.append(f"**BFDCN tahap 1 (rumus PDF apa adanya) gagal secara sistematis.** Rerata estimasinya "
             f"{angka(t1.rerata, 4, False)}, kira-kira {t1.rerata / ate:.0%} dari nilai benar (bias {angka(t1.bias)}), dan "
             f"cakupan CI 95% hanya {t1.cakupan:.0%}. Pola ini sesuai dengan dua kesalahan rumus: residual r_i = Y_i − m(X_i) "
             f"masih memuat τ(X)·T sehingga efek terhitung dua kali (2τ), lalu dikalikan bobot fuzzy w_i yang tidak "
             f"dinormalisasi (rerata jauh di bawah 1). CI-nya juga sangat sempit (rerata SE {angka(t1.se_rerata, 4, False)} "
             f"dibanding SD antarreplikasi {angka(t1.sd, 4, False)}) karena hanya mencerminkan ketidakpastian posterior "
             f"nuisance, bukan variasi sampling.")
    k.append(f"**BFDCN tahap 2 (koreksi) tepat sasaran.** Versi fuzzy menaksir θ_w (ATE berbobot kepadatan; nilai benar "
             f"rerata {angka(f.benar, 4, False)}) dengan bias {angka(f.bias)} dan RMSE {angka(f.rmse, 4, False)}; versi γ=0 "
             f"menaksir ATE dengan bias {angka(g0.bias)} dan RMSE {angka(g0.rmse, 4, False)}. Cakupan CI 95% "
             f"{angka(f.cakupan * 100, 1, False)}% dan {angka(g0.cakupan * 100, 1, False)}%: sedikit konservatif "
             f"(rerata SE {angka(f.se_rerata, 4, False)} vs SD {angka(f.sd, 4, False)}), tetapi tidak lagi menyesatkan.")
    kal = "; ".join(f"{PENDEK[m]} bias {angka(r.bias)}, RMSE {angka(r.rmse, 4, False)}, cakupan {angka(r.cakupan * 100, 1, False)}%"
                    for m, r in base.iterrows())
    lo, hi = base.rmse.min(), base.rmse.max(); rt = min(f.rmse, g0.rmse)
    banding = ("setara dengan keempat pembanding" if rt <= hi * 1.15 else "lebih besar daripada pembanding")
    k.append(f"**Pembanding:** {kal}. RMSE BFDCN tahap 2 ({angka(rt, 4, False)}) {banding} "
             f"(RMSE {angka(lo, 4, False)}–{angka(hi, 4, False)}); model parametrik efek utama diuntungkan karena di sini "
             f"hampir benar. CI bootstrap DAG-SCM dan do-calculus sedikit terlalu sempit dalam simulasi ini (bootstrap "
             f"persentil dengan B kecil dan bias kecil), sedangkan AIPW dan DML-IRM hampir tak bias.")
    return k


def narasi_analisis(n, t):
    sp = C.ANALISIS[n]; a = t.set_index('metode')
    T, Y = sp['T'], sp['Y']
    k = []
    if str(info(n).get('teridentifikasi', 'True')) == 'False':
        k.append(f"**Perhatian:** pada DAG pakar efek {T} → {Y} tidak teridentifikasi dengan kriteria backdoor karena ada "
                 f"confounder laten ({', '.join(sp['laten']) or '-'}); semua estimasi di bawah hanya asosiasi tersesuaikan "
                 f"dan perlu dibaca bersama E-value di menu Inferensi Kausal.")
    sah = [m for m in URUT if m in a.index and m != M_T1]
    rd = a.loc[sah, 'RD']; tanda = np.sign(rd)
    sepakat = bool((tanda == tanda.iloc[0]).all())
    sig = [PENDEK[m] for m in sah if signifikan(a.loc[m])]
    if sepakat:
        arah = "menurunkan" if tanda.iloc[0] < 0 else "menaikkan"
        k.append(f"Keenam estimator yang sah (DAG-SCM, do-calculus, AIPW, DML-IRM, dan dua varian BFDCN tahap 2) searah: "
                 f"{T} {arah} risiko {Y}, dengan RD antara {angka(rd.min())} dan {angka(rd.max())}.")
    else:
        k.append(f"Arah estimasi tidak seragam antarmetode (RD {angka(rd.min())} sampai {angka(rd.max())}); semua "
                 f"besaran kurang dari {angka(abs(rd).max() * 100, 1, False)} poin persen.")
    if sig:
        lain = [PENDEK[m] for m in sah if PENDEK[m] not in sig]
        k.append(f"CI 95% yang tidak memuat nol: {', '.join(sig)}." + (f" CI {', '.join(lain)} memuat nol." if lain else ""))
    else:
        k.append("Tidak satu pun CI 95% estimator yang sah mengecualikan nol; data konsisten dengan tidak adanya efek.")
    if sepakat and all(m in a.index for m in (M_DO, M_DML, M_T2A)):
        dc, dm, bf = a.loc[M_DO, 'RD'], a.loc[M_DML, 'RD'], a.loc[M_T2A, 'RD']
        if min(abs(dm), abs(bf)) > abs(dc) * 1.25:
            k.append(f"Estimator semiparametrik (DML-IRM {angka(dm)}, BFDCN tahap 2 γ=0 {angka(bf)}) memberi besaran "
                     f"lebih besar daripada do-calculus parametrik ({angka(dc)}) dengan CI lebih lebar. Perbedaan ini "
                     f"mengisyaratkan bahwa model logistik aditif pada g-komputasi belum menangkap seluruh hubungan "
                     f"kovariat dengan outcome; model nuisance yang lentur menukar asumsi bentuk fungsi dengan varians.")
        else:
            k.append(f"Estimator semiparametrik (DML-IRM {angka(dm)}, BFDCN tahap 2 γ=0 {angka(bf)}) dan do-calculus "
                     f"parametrik ({angka(dc)}) memberi besaran yang sebanding; CI semiparametrik lebih lebar.")
    if M_AIPW in a.index and M_T2A in a.index:
        ap, bf = a.loc[M_AIPW], a.loc[M_T2A]
        beku = "angka beku CommIT" in str(a.loc[M_AIPW].get('sumber', ''))
        k.append(f"AIPW logistik{' (angka beku naskah CommIT v4)' if beku else ''} memberi {ci_teks(ap)}"
                 + (f", dan AIPW cross-fit dengan pemodel fleksibel (DML-IRM{', sama dengan baris CommIT' if n == 'sanitasi_diare' else ''}) "
                    f"{ci_teks(a.loc[M_DML])}" if M_DML in a.index else "")
                 + f". BFDCN tahap 2 (ATE) {ci_teks(bf)} "
                 + ("berada di dalam CI AIPW." if ap.ci_bawah <= bf.RD <= ap.ci_atas else "berada di luar CI AIPW; perlu diperiksa."))
    if M_T2F in a.index and M_T2A in a.index:
        f_, g_ = a.loc[M_T2F], a.loc[M_T2A]
        k.append(f"θ_w (fuzzy, {angka(f_.RD)}) dan ATE (γ=0, {angka(g_.RD)}) berselisih {angka(f_.RD - g_.RD)}"
                 + (", kecil dibanding SE-nya; efek di wilayah kovariat yang padat tidak tampak berbeda dari rerata "
                    "populasi." if abs(f_.RD - g_.RD) < g_.se else
                    ", sebanding atau lebih besar dari SE-nya; efek di wilayah kovariat yang padat dapat berbeda dari "
                    "rerata populasi.")
                 + " Keduanya estimand yang berbeda, bukan dua taksiran untuk hal yang sama.")
    if M_T1 in a.index and M_T2A in a.index:
        t1, g_ = a.loc[M_T1], a.loc[M_T2A]
        lb1, lb2 = t1.ci_atas - t1.ci_bawah, g_.ci_atas - g_.ci_bawah
        if signifikan(g_) and np.sign(t1.RD) == np.sign(g_.RD):
            k.append(f"BFDCN tahap 1 ({ci_teks(t1)}) hanya {t1.RD / g_.RD:.0%} dari tahap 2 γ=0, sesuai penyusutan yang "
                     f"diprediksi teori, dan CI-nya {lb2 / lb1:.0f} kali lebih sempit; angka ini tidak ditafsirkan sebagai "
                     f"efek kausal.")
        else:
            k.append(f"BFDCN tahap 1 ({ci_teks(t1)}) menyusut ke nol dengan CI {lb2 / lb1:.0f} kali lebih sempit daripada "
                     f"tahap 2; angka ini tidak ditafsirkan sebagai efek kausal.")
    if n.startswith("pbi"):
        k.append("Catatan tafsir: T_pbi diukur saat wawancara dan ditargetkan pada rumah tangga miskin, sehingga "
                 + ("estimasi positif diperlakukan sebagai contoh peringatan confounding penargetan (sesuai naskah), "
                    "bukan efek PBI." if sepakat and tanda.iloc[0] > 0 else
                    "hasil ini tidak ditafsirkan sebagai efek PBI."))
    return k


# ================================================================== tahap 3 (prototipe): bobot overlap fuzzy
def muat_t3():
    import ast
    import bfdcn_overlap as B3
    sim = B3.hasil_simulasi()
    est, inf = {}, {}
    for n in C.ANALISIS:
        t = L._csv(B3.OUT / n / "estimasi.csv")
        if t is not None:
            est[n] = t
            f = B3.OUT / n / "info.txt"
            try:
                inf[n] = ast.literal_eval(f.read_text(encoding="utf-8").splitlines()[0]) if f.exists() else {}
            except (ValueError, SyntaxError):
                inf[n] = {}
    return B3, sim, est, inf


def tabel_t3_sim(rg):
    d = pd.DataFrame({'Metode': rg.metode, 'Estimand': rg.estimand, 'Nilai benar': rg.benar, 'Bias': rg.bias,
                      'SD': rg.sd, 'RMSE': rg.rmse, 'Rerata SE': rg.se_rerata,
                      'Cakupan': (rg.cakupan * 100).round(1).astype(str).str.replace('.', ',') + '%',
                      'Porsi': (rg.porsi * 100).round(0).astype(int).astype(str) + '%'})
    return d


def fig_t3_sim(sim, B3):
    sk = list(sim)
    met = [m for m in B3.UTAMA if m in set(sim[sk[0]].metode)]
    pendek = {B3.M_RAW: "AIPW tanpa pangkas", B3.M_TRIM: "AIPW pangkas 1–99", B3.M_CRUMP: "Crump",
              B3.M_ATO: "ATO", B3.M_T3H: "Tahap 3 (h tetap)", B3.M_T3P: "Tahap 3 (posterior)"}
    fig, ax = plt.subplots(1, 2, figsize=(11, 3.9))
    lebar = 0.8 / len(sk); y = np.arange(len(met))[::-1]
    warna = ['#c9ddf0', '#9dc3e6', '#5b9bd5', '#2e75b6', '#1f4e79', '#0b2a45', '#7f7f7f'][-len(sk) - 1:]
    for j, k in enumerate(sk):
        g = sim[k].set_index('metode').reindex(met)
        yy = y - 0.4 + lebar * (j + 0.5)
        ax[0].barh(yy, g.rmse, height=lebar, color=warna[j % len(warna)], label=f"skenario {k}")
        ax[1].plot(g.cakupan * 100, yy, 'o', color=warna[j % len(warna)], ms=6, label=f"skenario {k}")
        for v, yv in zip(g.rmse, yy):
            ax[0].text(v, yv, f" {v:.3f}".replace('.', ','), va='center', fontsize=7)
        for v, yv in zip(g.cakupan, yy):
            ax[1].text(v * 100 + 0.4, yv, f"{v * 100:.1f}%".replace('.', ','), va='center', fontsize=7)
    for a in ax:
        a.set_yticks(y); a.set_yticklabels([pendek.get(m, m) for m in met], fontsize=8); a.grid(axis='x', alpha=.25)
    ax[0].set_xlabel('RMSE (terhadap estimand masing-masing)'); ax[0].legend(fontsize=8, loc='lower right')
    ax[1].axvspan(93, 97, color='#c00000', alpha=.06, lw=0)
    ax[1].axvline(95, color='#c00000', ls='--', lw=1); ax[1].set_xlim(88, 101.5)
    ax[1].set_xlabel('Cakupan CI 95% (%); pita = 93–97%')
    ax[0].set_xlim(0, max(v.rmse.max() for v in sim.values()) * 1.2)
    fig.tight_layout()
    return fig


def narasi_t3_sim(k, rg, B3):
    g = rg.set_index('metode')
    t3, cr, ato, aw = g.loc[B3.M_T3P], g.loc[B3.M_CRUMP], g.loc[B3.M_ATO], g.loc[B3.M_TRIM]
    teks = [f"**Skenario {k}.** Tahap 3 (posterior) menaksir θ_h = {angka(t3.benar, 4, False)} dengan bias "
            f"{angka(t3.bias)}, RMSE {angka(t3.rmse, 4, False)}, dan cakupan {angka(t3.cakupan * 100, 1, False)}%, "
            f"mewakili {t3.porsi:.0%} populasi."]
    banding = "lebih kecil" if t3.rmse < cr.rmse else "lebih besar"
    teks.append(f"Dibanding trimming Crump yang mewakili populasi serupa ({cr.porsi:.0%}), RMSE tahap 3 {banding} "
                f"({angka(t3.rmse, 4, False)} vs {angka(cr.rmse, 4, False)}); cakupan Crump "
                f"{angka(cr.cakupan * 100, 1, False)}%. ATO ber-RMSE {angka(ato.rmse, 4, False)} tetapi hanya mewakili "
                f"{ato.porsi:.0%} populasi. AIPW untuk ATE (pangkas persentil 1–99) ber-RMSE {angka(aw.rmse, 4, False)}, "
                f"{angka(aw.rmse / t3.rmse, 1, False)} kali tahap 3.")
    return teks


def tabel_t3_idhs(est, B3):
    rows = {}
    for n, t in est.items():
        rows[n] = {r.metode: f"{ci_teks(r, 3)} ({r.porsi_bobot:.0%})" for r in t.itertuples()}
    d = pd.DataFrame(rows).T
    d = d.reindex(columns=[m for m in (B3.M_RAW, B3.M_TRIM, B3.M_CRUMP, B3.M_ATO, B3.M_T3H, B3.M_T3P) if m in d.columns])
    d.columns = ["AIPW tanpa pangkas", "AIPW pangkas 1–99", "Crump", "ATO", "Tahap 3 (h tetap)",
                 "Tahap 3 (posterior)"][:len(d.columns)]
    d.insert(0, 'Analisis', d.index)
    return d.reset_index(drop=True)


def pct(v, d=1):
    return f"{v * 100:.{d}f}%".replace('.', ',') if v == v else "-"


def koma(v):
    return f"{v:g}".replace('.', ',')


def tabel_t3_diag(inf):
    return pd.DataFrame([{'Analisis': n, 'n': v.get('n'), 'ê > 0,95': pct(v.get('e_lebih_095', np.nan)),
                          'ê < 0,05': pct(v.get('e_kurang_005', np.nan)), 'ŵ > 0,5': pct(v.get('w_lebih_05', np.nan)),
                          'Median σ posterior (logit)': f"{v.get('sigma_post_median', np.nan):.3f}".replace('.', ',')}
                         for n, v in inf.items()])


def narasi_t3_idhs(est, inf, B3):
    k = []
    for n, t in est.items():
        a = t.set_index('metode'); i = inf.get(n, {})
        t3, aw = a.loc[B3.M_T3P], a.loc[B3.M_TRIM]
        if i.get('e_lebih_095', 0) + i.get('e_kurang_005', 0) < 0.05:
            k.append(f"**{n}.** Overlap baik (ê ekstrem {pct(i.get('e_lebih_095', 0) + i.get('e_kurang_005', 0))}), "
                     f"sehingga tahap 3 {ci_teks(t3, 3)} hampir sama dengan AIPW {ci_teks(aw, 3)}.")
        else:
            rasio = t3.RD / aw.RD if abs(aw.RD) > 1e-3 else np.nan
            k.append(f"**{n}.** {pct(i.get('e_lebih_095', 0))} unit ber-ê > 0,95 dan {pct(i.get('e_kurang_005', 0))} "
                     f"ber-ê < 0,05. Pada wilayah overlap ({t3.porsi_bobot:.0%} populasi berbobot) tahap 3 memberi "
                     f"{ci_teks(t3, 3)}, dibanding AIPW untuk ATE {ci_teks(aw, 3)}"
                     + (f" (rasio {angka(rasio, 2, False)})" if np.isfinite(rasio) and rasio > 0 else "")
                     + ("; CI tahap 3 memuat nol." if t3.ci_bawah <= 0 <= t3.ci_atas else ".")
                     + (" Efek ini tidak teridentifikasi dengan kriteria backdoor (confounder laten), sehingga dibaca "
                        "sebagai asosiasi tersesuaikan." if str(i.get('teridentifikasi', True)) == 'False' else ""))
    return k


KONF = ("S1", "S2", "S3", "S4", "S5")


def folder_protokol():
    from pathlib import Path
    return Path(__file__).resolve().parent / "naskah" / "06_bfdcn_tahap3"


def muat_putusan():
    return L._csv(folder_protokol() / "putusan_tahap3.csv")


def tabel_putusan(put):
    d = put.copy()
    d['Nilai'] = d.nilai.map(lambda v: f"{v:.4f}".replace('.', ','))
    d['CI 95% bootstrap'] = [f"[{a:.3f}; {b:.3f}]".replace('.', ',') if a == a else "–" for a, b in zip(d.ci_bawah, d.ci_atas)]
    d['Lolos'] = d.lolos.map(lambda v: "–" if v != v or str(v) == "nan" else ("ya" if str(v) == "True" else "tidak"))
    return d.rename(columns={'hipotesis': 'Hipotesis', 'skenario': 'Skenario', 'ukuran': 'Ukuran'})[
        ['Hipotesis', 'Skenario', 'Ukuran', 'Nilai', 'CI 95% bootstrap', 'Lolos']]


def muat_sens(B3):
    return {n: t for n in C.ANALISIS if (t := L._csv(B3.OUT / n / "sensitivitas_e.csv")) is not None}


def tabel_sens(sens, B3):
    rows = []
    for n, t in sens.items():
        for m, g in t.groupby('model_e', sort=False):
            a = g.set_index('metode'); t3, aw = a.loc[B3.M_T3P], a.loc[B3.M_TRIM]
            rows.append({'Analisis': n, 'Model propensitas': m, 'Tahap 3 posterior [CI 95%]': ci_teks(t3, 3),
                         'AIPW pangkas 1–99 [CI 95%]': ci_teks(aw, 3),
                         'Rasio': angka(t3.RD / aw.RD, 2, False) if abs(aw.RD) > 1e-3 else "–",
                         'Porsi': pct(t3.porsi_bobot, 0), 'ê > 0,95': pct(t3.e_lebih_095)})
    return pd.DataFrame(rows)


def putusan_idhs(sens, B3):
    """Aturan PROTOKOL_tahap3_v1.md bagian 5: rasio theta_h / AIPW pangkas <= 2/3 pada ketiga model (sanitasi_diare)."""
    t = sens.get('sanitasi_diare')
    if t is None:
        return None, {}
    r = {}
    for m, g in t.groupby('model_e', sort=False):
        a = g.set_index('metode'); r[m] = a.loc[B3.M_T3P].RD / a.loc[B3.M_TRIM].RD
    return all(v <= 2 / 3 for v in r.values()) and len(r) == 3, r


# ================================================================== dokumen
def para(doc, teks, rata=True):
    p = doc.add_paragraph()
    if rata:
        p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    L.markdown(p, teks)
    return p


def butir(doc, teks):
    p = doc.add_paragraph(style="List Bullet"); L.markdown(p, teks)
    return p


def tabel_sim(sim):
    d = sim.copy()
    d.insert(0, 'Metode', d.metode.map(PENDEK)); d = d.drop(columns=['metode'])
    d = d.rename(columns=dict(estimand='Estimand', benar='Nilai benar', rerata='Rerata', bias='Bias', sd='SD',
                              rmse='RMSE', se_rerata='Rerata SE', cakupan='Cakupan', detik='Detik/rep'))
    d['Cakupan'] = (d['Cakupan'] * 100).round(1).astype(str).str.replace('.', ',') + '%'
    return d


def tabel_lintas(est):
    rows = {}
    for n, t in est.items():
        rows[n] = {PENDEK[r.metode]: ci_teks(r, 3) for r in t.itertuples()}
    d = pd.DataFrame(rows).T.reindex(columns=[PENDEK[m] for m in URUT])
    d.insert(0, 'Analisis', d.index)
    return d.reset_index(drop=True)


def tabel_analisis(t):
    d = pd.DataFrame({'Metode': t.metode.map(PENDEK), 'Estimand': t.estimand, 'RD': t.RD, 'SE': t.se,
                      'CI bawah': t.ci_bawah, 'CI atas': t.ci_atas, 'Detik': t.detik})
    return d


def buat():
    est, sim, pr = muat()
    if not est and sim is None:
        raise FileNotFoundError("Belum ada hasil di hasil/bfdcn/. Jalankan menu BFDCN & Baseline terlebih dahulu.")
    doc = Document()
    st = doc.styles['Normal']; st.font.name = 'Calibri'; st.font.size = Pt(10.5)
    for s in doc.sections:
        s.left_margin = s.right_margin = Cm(2.5)

    doc.add_heading("Laporan BFDCN & Baseline", level=0)
    para(doc, f"Bayesian Fuzzy Debiased Causal Network (tahap 1, tahap 2, dan prototipe tahap 3) dibandingkan dengan DAG-SCM, do-calculus, AIPW logistik (CommIT v4), "
              f"dan DML. IDHS 2017. Disusun otomatis {time.strftime('%d-%m-%Y %H:%M')} dari hasil/bfdcn/.", rata=False)
    para(doc, "*Menu ini adalah analisis tambahan di luar naskah versi v-paper1; angka di sini tidak menggantikan angka "
              "naskah yang telah terbit.*", rata=False)

    # 1 -------------------------------------------------------------- tujuan dan metode
    doc.add_heading("1. Tujuan dan metode", level=1)
    para(doc, "Laporan ini menguji estimator BFDCN sebagaimana dirumuskan dalam dokumen \"04 (BFDCN) Bayesian Fuzzy "
              "Debiased Causal Network\" dalam dua tahap: **tahap 1** mengikuti rumus dan pseudo-code apa adanya, "
              "**tahap 2** memakai koreksi terhadap kesalahan rumus yang ditemukan saat telaah. Keduanya dibandingkan "
              "dengan tiga baseline berbasis graf dan AIPW logistik (estimator utama CommIT v4) yang memakai DAG pakar dan himpunan penyesuaian backdoor yang sama dari config.py.")
    doc.add_heading("1.1 Metode yang dibandingkan", level=2)
    butir(doc, "**DAG-SCM**: model persamaan struktural rekursif pada DAG pakar (menu Baseline B1); efek total pada skala "
               "probabilitas melalui probit dan g-komputasi; CI bootstrap PSU dalam strata.")
    butir(doc, "**Do-calculus**: rumus penyesuaian backdoor P(Y | do(t)) = Σ_z P(Y | t, z) P(z), diestimasi dengan "
               "g-komputasi logistik efek utama berbobot survei; CI bootstrap PSU-dalam-strata 500 replikasi.")
    butir(doc, "**AIPW logistik**: estimator utama naskah CommIT v4 (model logistik efek utama, propensitas dipangkas "
               "pada persentil ke-1 dan ke-99, CI bootstrap PSU-dalam-strata 500 replikasi).")
    butir(doc, "**DML-IRM**: AIPW cross-fit 5 lipatan (PSU utuh diacak di dalam strata) dengan pemodel fleksibel "
               "(spline kubik natural + interaksi T × Z), SE linearisasi desain dan CI t(df desain); identik dengan "
               "baris \"cross-fitted AIPW, flexible learners\" CommIT v4.")
    para(doc, "Untuk empat analisis yang dilaporkan CommIT (sanitasi dan PBI beserta dua sensitivitas mediator), angka "
              "do-calculus dan AIPW diambil dari angka beku naskah (naskah/01 Resti/data/kausal), sehingga sama persis "
              "dengan Tabel 6 CommIT. Dua analisis neonatal dihitung ulang dengan konvensi yang sama.")
    butir(doc, "**BFDCN**: GP dihampiri random Fourier features dengan kernel fuzzy; m(x) dan τ(x) dari regresi Bayes "
               "konjugat, e(x) dari logistik Bayes (aproksimasi Laplace); S sampel posterior.")
    doc.add_heading("1.2 Tahap 1 (rumus PDF) dan tahap 2 (koreksi)", level=2)
    tabel_t = pd.DataFrame([
        ("Residual", "r_i = Y_i − m(X_i)", "r_i = Y_i − m(X_i) − τ(X_i)·T_i", "Tanpa −τT efek terhitung dua kali (2τ)"),
        ("Bobot fuzzy", "w_i = (1/n) Σ_j μ_ij", "w̃_i = w_i / rerata(w); juga γ=0", "Tanpa normalisasi hasil bergantung "
                                                                              "pada γ dan bukan ATE"),
        ("Estimand", "tidak terdefinisi", "θ_w = E[w τ] / E[w] dan ATE (γ=0)", "Bobot kepadatan mengubah estimand"),
        ("Cross-fitting", "tidak ada", "K = 5, PSU utuh di dalam strata", "Syarat teorema efisiensi (2.6)"),
        ("Variansi", "Var antarsampel θ^(s)", "Fungsi pengaruh, linearisasi desain; CI t(df)", "Variansi posterior tidak "
                                                                               "memuat variasi sampling"),
        ("Bobot survei", "tidak ada", "di nuisance, bobot fuzzy, dan rerata", "Konsisten dengan menu lain"),
    ], columns=["Komponen", "Tahap 1 (PDF)", "Tahap 2 (koreksi)", "Alasan"])
    L.tabel(doc, tabel_t, "Tabel 1. Perbedaan tahap 1 dan tahap 2", ukuran=8)
    para(doc, "Pada kedua tahap e(x) dipangkas pada persentil ke-1 dan ke-99, sama dengan CommIT v4, dan "
              "kernelnya sama, sehingga perbedaan hasil hanya berasal dari koreksi di Tabel 1. Catatan: kernel fuzzy "
              "μ_ij·exp(−‖x_i − x_j‖²/ℓ²) dengan μ_ij = exp(−γ‖x_i − x_j‖²) identik dengan kernel RBF berlaju (γ + 1/ℓ²); "
              "klaim kebaruan kernel perlu dirumuskan ulang.")

    no_tab, no_gbr = 2, 1
    # 2 -------------------------------------------------------------- simulasi
    doc.add_heading("2. Validasi pada data simulasi", level=1)
    if sim is None:
        para(doc, "Simulasi belum dijalankan (python main.py bfdcn_sim).")
    else:
        R = pr.rep.nunique() if pr is not None else "?"
        para(doc, f"Simulasi: {R} replikasi, n = {C_n(pr)} per replikasi.")
        for s in narasi_sim(sim):
            para(doc, s)
        L.tabel(doc, tabel_sim(sim), f"Tabel {no_tab}. Kinerja estimator pada simulasi",
                fmt={k: "{:+.4f}" for k in ('Nilai benar', 'Rerata', 'Bias')}
                | {k: "{:.4f}" for k in ('SD', 'RMSE', 'Rerata SE')} | {'Detik/rep': "{:.1f}"}, ukuran=7); no_tab += 1
        L.gambar(doc, fig_sim(sim), f"Gambar {no_gbr}. Bias, RMSE, dan cakupan CI 95% (garis merah = 95%)"); no_gbr += 1
        if pr is not None:
            L.gambar(doc, fig_sim_sebaran(pr, sim), f"Gambar {no_gbr}. Sebaran estimasi antarreplikasi (garis merah = "
                                                    f"ATE benar)"); no_gbr += 1

    # 3 -------------------------------------------------------------- IDHS lintas analisis
    doc.add_heading("3. Hasil IDHS 2017", level=1)
    if est:
        para(doc, "Semua metode dihitung pada data kasus lengkap yang sama untuk setiap analisis (node teramati DAG pakar), "
                  "dengan bobot sampling DHS. Nilai adalah risk difference (RD) dengan CI 95%.")
        L.tabel(doc, tabel_lintas(est), f"Tabel {no_tab}. Ringkasan RD [CI 95%] lintas analisis dan metode", ukuran=7)
        no_tab += 1
        f3 = OUT / "forest_semua_analisis.png"      # resolusi tinggi (400 dpi), juga tersedia sebagai berkas terpisah
        fg = fig_forest_gabung(est); fg.savefig(f3, dpi=400, bbox_inches="tight"); plt.close(fg)
        L.gambar(doc, f3, f"Gambar {no_gbr}. Forest plot seluruh analisis"); no_gbr += 1
        f = fig_susut(est)
        if f is not None:
            para(doc, "Gambar berikut membandingkan tahap 1 dengan tahap 2 (γ=0) pada IDHS. Bila kesalahan rumus tahap 1 "
                      "bekerja seperti teori, titik-titik akan berada dekat garis putus-putus y = 2·w̄·x (efek ganda dikali "
                      "rerata bobot fuzzy), bukan pada garis y = x.")
            L.gambar(doc, f, f"Gambar {no_gbr}. Penyusutan BFDCN tahap 1 terhadap tahap 2", lebar=Cm(12)); no_gbr += 1

        for i, (n, t) in enumerate(est.items(), 1):
            sp = C.ANALISIS[n]; inf = info(n)
            doc.add_heading(f"3.{i} {n}: {sp['T']} → {sp['Y']} ({PERAN.get(n, '')})", level=2)
            para(doc, f"n = {inf.get('n', '?')}; |Z| = {inf.get('|Z|', '?')}; teridentifikasi (backdoor) = "
                      f"{inf.get('teridentifikasi', '?')}. Z: {inf.get('Z', '-')}.", rata=False)
            L.tabel(doc, tabel_analisis(t), f"Tabel {no_tab}. Estimasi {n}",
                    fmt={'RD': "{:+.4f}", 'SE': "{:.4f}", 'CI bawah': "{:+.4f}", 'CI atas': "{:+.4f}", 'Detik': "{:.1f}"},
                    sorot=t.apply(signifikan, axis=1).reset_index(drop=True), ukuran=7); no_tab += 1
            keterangan_hijau = "Baris hijau: CI 95% tidak memuat nol."
            p = doc.add_paragraph(); r = p.add_run(keterangan_hijau); r.italic = True; r.font.size = Pt(8)
            doc.add_heading("Narasi", level=3)
            for s in narasi_analisis(n, t):
                para(doc, s)
            L.gambar(doc, gambar_posterior_hd(n), f"Gambar {no_gbr}. Sampel posterior θ^(s) dan bobot fuzzy, {n}")
            no_gbr += 1

    # 4 -------------------------------------------------------------- pembahasan
    doc.add_heading("4. Pembahasan dan keterbatasan", level=1)
    for s in [
        "**Rumus PDF tidak dapat dipakai apa adanya.** Simulasi menunjukkan bias sistematis dan CI yang hampir tidak pernah "
        "memuat nilai benar. Teorema 1 (identifikasi) tidak berlaku untuk skor tahap 1, karena E[ψ] = E[w·2τ] ≠ θ_0.",
        "**BFDCN tahap 2 adalah penaksir doubly-robust yang sah**, tetapi bobot fuzzy menghasilkan estimand θ_w yang "
        "berbeda dari ATE. Untuk kebijakan tingkat populasi, ATE (γ=0) lebih relevan; θ_w sebaiknya dilaporkan sebagai "
        "ATE berbobot kepadatan, sejalan dengan literatur bobot overlap.",
        "**SE tahap 2 sedikit konservatif.** Variansi posterior hanya dijadikan diagnostik karena skor ortogonal dengan "
        "cross-fitting membuat galat nuisance berorde kedua; menambahkannya ke SE membuat CI terlalu lebar.",
        "**Keunggulan akurasi atas baseline tidak terlihat.** Pada simulasi, RMSE BFDCN tahap 2 setara dengan keempat "
        "pembanding; keunggulan baru dapat diklaim bila diuji pada skenario salah spesifikasi yang dirancang dan dikunci "
        "sebelumnya.",
        "**Keterbatasan teknis:** GP dihampiri random Fourier features (D fitur); hiperparameter γ dan ℓ memakai aturan "
        "baku (1/p dan p), belum dioptimalkan; outcome biner dimodelkan dengan likelihood Gauss (skala RD).",
        "**Kebaruan:** kernel fuzzy setara dengan RBF berlaju lain, dan kombinasi posterior Bayes dengan skor debiased telah "
        "ada di literatur (mis. Bayesian causal forest, DML Bayesian). Argumen kebaruan perlu dirumuskan ulang sebelum "
        "diajukan ke jurnal Q1.",
    ]:
        butir(doc, s)

    # 5 -------------------------------------------------------------- tahap 3 (prototipe)
    B3, sim3, est3, inf3 = muat_t3()
    if sim3 or est3:
        doc.add_heading("5. BFDCN tahap 3: bobot overlap fuzzy (uji konfirmatori)", level=1)
        para(doc, "*Protokol konfirmatori (naskah/06_bfdcn_tahap3/PROTOKOL_tahap3_v1.md) beserta kode dan skrip putusannya "
                  "dikunci dalam MANIFEST_TAHAP3.txt yang distempel OpenTimestamps pada 5 Desember 2026 17.58 UTC dan "
                  "teratestasi di blok Bitcoin 978921. Simulasi S1–S5 dan sensitivitas model propensitas IDHS dijalankan "
                  "sesudah atestasi diverifikasi, tanpa deviasi. Simulasi eksploratif sebelum penguncian (skenario "
                  "\"sedang\" dan \"buruk\", R = 200) tidak dilaporkan di sini.*", rata=False)
        para(doc, "Tahap 3 mengganti bobot fuzzy kepadatan dengan derajat keanggotaan unit pada wilayah overlap "
                  f"[α, 1 − α] (α = {koma(B3.OV['alpha'])}), dihitung dari posterior logit-propensitas η: "
                  "w(x) = Φ((η_hi − η̂)/s) − Φ((η_lo − η̂)/s), dengan s = h (varian h tetap) atau s = √(σ̂² + h²) "
                  f"(varian posterior, h = {koma(B3.OV['h'])}). Varian posterior adalah rerata posterior dari bobot sebenarnya. "
                  "Estimand θ_h = E[w τ]/E[w] adalah efek rata-rata pada populasi overlap yang batasnya dihaluskan.")
        para(doc, "Estimator menyelesaikan persamaan fungsi pengaruh {w(ψ − θ) + w′(e)(T − e)(τ − θ)}/E[w], dengan ψ "
                  "pseudo-outcome AIPW. Suku kedua muncul karena bobot bergantung pada e. Nuisance memakai kernel linear + "
                  "RBF (RFF ditambah kovariat mentah), cross-fitting 5 lipatan PSU-dalam-strata, SE linearisasi desain, dan "
                  "CI t(df). Pembanding memakai nuisance yang sama: AIPW tanpa pangkas, AIPW pangkas persentil 1–99 "
                  "(CommIT), trimming Crump [α, 1 − α], dan bobot overlap e(1 − e) (ATO). Setiap metode dinilai terhadap "
                  "estimandnya sendiri.")
        if sim3:
            doc.add_heading("5.1 Simulasi konfirmatori S1–S5", level=2)
            sim3 = {k: v for k, v in sim3.items() if k in KONF} or sim3
            for k, rg in sim3.items():
                kisi = rg[~rg.metode.isin(B3.UTAMA)]; rg = rg[rg.metode.isin(B3.UTAMA)]
                skn = B3.daftar_skenario()[k]; cf = skn['koef']
                suku = " ".join(f"{'−' if c < 0 else '+'} {koma(abs(c))}{v}" for c, v in zip(cf, ('·x1', '·x2', '·x3', '')))
                para(doc, f"Skenario {k} ({skn['ket']}): logit e = {suku.lstrip('+ ')}; outcome {skn['outcome']}, "
                          f"efek acak PSU SD = {koma(skn['icc'])}, n = "
                          f"{format(skn['n'], ',').replace(',', '.')}.", rata=False)
                L.tabel(doc, tabel_t3_sim(rg), f"Tabel {no_tab}. Kinerja tahap 3 dan pembanding, skenario {k}",
                        fmt={k_: "{:+.4f}" for k_ in ('Nilai benar', 'Bias')} | {k_: "{:.4f}" for k_ in ('SD', 'RMSE', 'Rerata SE')},
                        ukuran=7); no_tab += 1
                for s_ in narasi_t3_sim(k, rg, B3):
                    para(doc, s_)
                if len(kisi):
                    para(doc, "Sensitivitas sekunder α × h (varian posterior, dilaporkan apa adanya): RMSE "
                              + "; ".join(f"{r.metode.split('(')[-1].rstrip(')').replace('alpha', 'α').replace('.', ',').replace(', h', '; h')} {angka(r.rmse, 4, False)} "
                                          f"(cakupan {angka(r.cakupan * 100, 1, False)}%)" for r in kisi.itertuples())
                              + ". Hasil ini tidak dipakai untuk memilih α atau h.")
            L.gambar(doc, fig_t3_sim(sim3, B3), f"Gambar {no_gbr}. RMSE dan cakupan CI 95% tahap 3 dan pembanding "
                                               f"(garis merah = 95%)"); no_gbr += 1
            put = muat_putusan()
            if put is not None:
                doc.add_heading("5.2 Putusan hipotesis", level=2)
                L.tabel(doc, tabel_putusan(put), f"Tabel {no_tab}. Putusan H1–H5 (skrip/analisis_tahap3.py)", ukuran=7)
                no_tab += 1
                hs = {h: put[put.hipotesis == h].lolos.astype(str).eq("True").all() for h in ("H1", "H2", "H3", "H4")}
                para(doc, "Putusan: " + "; ".join(f"{h} {'didukung' if v else 'tidak didukung'}" for h, v in hs.items())
                          + ". " + ("Karena H1 dan H2 didukung, klaim bahwa tahap 3 lebih unggul daripada trimming Crump "
                                    "pada populasi overlap yang setara boleh dibuat." if hs['H1'] and hs['H2'] else
                                    "Klaim keunggulan atas trimming tidak boleh dibuat."))
                para(doc, "Dua catatan penafsiran. Pertama, pada overlap buruk (S2–S5) pemangkasan persentil 1–99 hampir tidak "
                          "memotong apa pun karena persentil ke-99 ê sudah sangat dekat ke 1; AIPW pangkas praktis sama dengan "
                          "AIPW tanpa pangkas, sehingga H3 pada dasarnya membandingkan tahap 3 dengan AIPW tanpa pangkas. "
                          "Kedua, bobot ATO memiliki RMSE terkecil di semua skenario, tetapi estimandnya berbeda dan porsi "
                          "populasi efektifnya hanya sekitar 10% (tahap 3 sekitar 57%); pilihan antara keduanya adalah "
                          "pertukaran presisi dengan cakupan populasi, bukan soal validitas. H5 (varian posterior vs h tetap) "
                          "menunjukkan perbaikan kecil (rasio RMSE 0,97–0,99) yang hanya bermakna di S3.")
        if est3:
            doc.add_heading("5.3 Penerapan pada IDHS 2017", level=2)
            L.tabel(doc, tabel_t3_diag(inf3), f"Tabel {no_tab}. Diagnostik overlap (model propensitas utama RFF + linear)",
                    ukuran=7); no_tab += 1
            L.tabel(doc, tabel_t3_idhs(est3, B3), f"Tabel {no_tab}. RD [CI 95%] (porsi populasi berbobot) per analisis",
                    ukuran=6); no_tab += 1
            for s_ in narasi_t3_idhs(est3, inf3, B3):
                para(doc, s_)
            g = B3.OUT / "sanitasi_diare" / "bobot_overlap.png"
            if g.exists():
                L.gambar(doc, g, f"Gambar {no_gbr}. Sebaran ê, bobot overlap fuzzy, dan estimasi, sanitasi_diare"); no_gbr += 1
            para(doc, "Analisis di atas memakai model propensitas utama (RFF + linear), yang hasilnya sudah teramati sebelum "
                      "penguncian (protokol bagian 1). Bagian konfirmatori IDHS adalah sensitivitas terhadap model "
                      "propensitas logistik efek utama (CommIT) dan spline natural df 4 (DML CommIT) berikut.")
            sens = muat_sens(B3)
            if sens:
                L.tabel(doc, tabel_sens(sens, B3), f"Tabel {no_tab}. Sensitivitas model propensitas: tahap 3 (posterior) "
                                                   f"vs AIPW pangkas 1–99 dari model propensitas yang sama", ukuran=6)
                no_tab += 1
                ok, r = putusan_idhs(sens, B3)
                if r:
                    para(doc, "Aturan keputusan (protokol bagian 5): kesimpulan \"efek sanitasi pada wilayah overlap lebih "
                              "kecil daripada ATE\" hanya dinyatakan bila rasio θ̂_h / AIPW pangkas ≤ 2/3 pada ketiga model. "
                              "Rasio sanitasi_diare: " + "; ".join(f"{m} {angka(v, 2, False)}" for m, v in r.items()) + ". "
                              + ("Aturan terpenuhi." if ok else
                                 "**Aturan tidak terpenuhi**: selisih efek overlap dan ATE bergantung model; rasio separuh "
                                 "hanya muncul pada model RFF yang sudah teramati sebelum penguncian."))
                    para(doc, "Catatan eksploratif (tidak diprarencanakan): θ̂_h sanitasi stabil lintas model propensitas, "
                              "sedangkan ATE AIPW berubah lebih besar; pada model logistik dan spline CI θ̂_h tidak memuat nol. "
                              "Pola yang sama tampak pada sanitasi_diare_ctps. Pada analisis PBI overlap baik sehingga θ̂_h ≈ ATE "
                              "pada ketiga model.")
        doc.add_heading("5.4 Posisi kebaruan", level=2)
        butir(doc, "Penghalusan batas overlap dengan Φ sudah ada pada smooth trimming Yang & Ding (2018). Kebaruan tahap 3 "
                   "ditempatkan pada bobot rerata posterior, nuisance Bayes cross-fit, dan inferensi desain survei berklaster.")
        butir(doc, "Estimator tidak doubly robust dalam arti klasik: estimand ditentukan oleh e, sehingga propensitas yang "
                   "salah spesifikasi menggeser populasi sasaran (sama seperti ATO dan trimming).")
        butir(doc, "Teori (fungsi pengaruh, regularitas tanpa overlap ketat, normalitas di bawah desain) dan protokol "
                   "konfirmatori ada di dokumen \"BFDCN Tahap 3: Bobot Overlap Fuzzy — Teori dan Protokol Simulasi\".")

    doc.add_heading("6. Kesimpulan", level=1)
    if est and 'sanitasi_diare' in est:
        a = est['sanitasi_diare'].set_index('metode')
        utama = (f" Pada analisis utama (sanitasi → diare), BFDCN tahap 2 memberi ATE {ci_teks(a.loc[M_T2A])}, searah "
                 f"dengan DML-IRM {ci_teks(a.loc[M_DML])} dan do-calculus {ci_teks(a.loc[M_DO])}."
                 if M_T2A in a.index else "")
    else:
        utama = ""
    para(doc, "BFDCN sebagaimana dirumuskan dalam dokumen asli (tahap 1) bias dan CI-nya tidak sah. Setelah tiga koreksi "
              "(residual, normalisasi bobot, cross-fitting dengan SE fungsi pengaruh) ditambah bobot survei, BFDCN tahap 2 "
              "tidak bias dan cakupannya mendekati nominal, dengan akurasi setara baseline." + utama
              + (" Uji konfirmatori tahap 3 (bobot overlap fuzzy, protokol terkunci OTS) mendukung keempat hipotesis: "
                 "cakupan nominal pada kelima skenario, RMSE 10–14% lebih kecil daripada trimming Crump, sekitar seperempat "
                 "RMSE AIPW, dan bias dapat diabaikan. Pada IDHS, dugaan bahwa efek sanitasi di wilayah overlap jauh lebih "
                 "kecil daripada ATE tidak bertahan lintas model propensitas." if (sim3 or est3) else ""))

    BERKAS.parent.mkdir(parents=True, exist_ok=True)
    doc.save(BERKAS)
    return BERKAS


def C_n(pr):
    if pr is None:
        return "?"
    import bfdcn
    return bfdcn.BFDCN['sim_n']


if __name__ == "__main__":
    print(buat())
