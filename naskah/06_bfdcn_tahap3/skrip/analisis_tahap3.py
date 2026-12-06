"""Analisis konfirmatori BFDCN tahap 3: putusan H1-H5 dari per_rep.csv skenario S1-S5.

Dijalankan SESUDAH `python main.py bfdcn3_sim` selesai. Aturan keputusan identik dengan PROTOKOL_tahap3_v1.md;
skrip ini termasuk dalam manifest dan tidak boleh diubah setelah penguncian.

    python naskah/06_bfdcn_tahap3/skrip/analisis_tahap3.py [folder_hasil]
    -> <folder protokol>/HASIL_tahap3.md dan putusan_tahap3.csv
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

AKAR = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(AKAR))
FOLDER = Path(__file__).resolve().parents[1]

T3P = "BFDCN tahap 3 (overlap fuzzy, posterior)"
T3H = "BFDCN tahap 3 (overlap fuzzy, h tetap)"
CRUMP = "Trimming Crump [alpha, 1-alpha]"
TRIM = "AIPW pangkas persentil 1-99 (CommIT)"
SKENARIO = ("S1", "S2", "S3", "S4", "S5")
B_BOOT, BENIH = 2000, 20261206
CAKUP_BAWAH, CAKUP_ATAS = 0.93, 0.97


def galat(pr, metode):
    g = pr[pr.metode == metode].sort_values('rep')
    return g.set_index('rep').galat


def rasio_rmse(pr, a, b, rng):
    """RMSE(a)/RMSE(b) dan CI 95% bootstrap persentil berpasangan (resampel replikasi)."""
    ea, eb = galat(pr, a), galat(pr, b)
    rep = ea.index.intersection(eb.index)
    ea, eb = ea.loc[rep].values, eb.loc[rep].values
    est = np.sqrt(np.mean(ea ** 2) / np.mean(eb ** 2))
    ix = rng.integers(0, len(rep), (B_BOOT, len(rep)))
    bs = np.sqrt(np.mean(ea[ix] ** 2, 1) / np.mean(eb[ix] ** 2, 1))
    lo, hi = np.quantile(bs, [.025, .975])
    return est, lo, hi


def ringkas(pr, metode):
    g = pr[pr.metode == metode]
    return dict(R=g.rep.nunique(), bias=g.galat.mean(), sd=g.RD.std(), rmse=np.sqrt(np.mean(g.galat ** 2)),
                cakupan=g.cakup.mean())


def main(folder_hasil=None):
    import bfdcn_overlap as B3
    sumber = Path(folder_hasil) if folder_hasil else B3.OUT
    rng = np.random.default_rng(BENIH)
    pr = {}
    for s in SKENARIO:
        f = sumber / f"simulasi_{s}" / "per_rep.csv"
        if not f.exists():
            raise FileNotFoundError(f"{f} belum ada: jalankan python main.py bfdcn3_sim")
        pr[s] = pd.read_csv(f)
    rows = []
    # H1: cakupan tahap 3 posterior di [93%; 97%] pada kelima skenario
    for s in SKENARIO:
        r = ringkas(pr[s], T3P)
        rows.append(dict(hipotesis="H1", skenario=s, ukuran="cakupan T3P", nilai=r['cakupan'],
                         ci_bawah=np.nan, ci_atas=np.nan, lolos=CAKUP_BAWAH <= r['cakupan'] <= CAKUP_ATAS))
    # H2: RMSE T3P / RMSE Crump < 1 dengan batas atas CI bootstrap < 1 pada S2, S3, S4
    for s in ("S2", "S3", "S4"):
        est, lo, hi = rasio_rmse(pr[s], T3P, CRUMP, rng)
        rows.append(dict(hipotesis="H2", skenario=s, ukuran="RMSE T3P / RMSE Crump", nilai=est, ci_bawah=lo,
                         ci_atas=hi, lolos=bool(hi < 1)))
    # H3: RMSE T3P <= 0,5 x RMSE AIPW pangkas 1-99 pada S2-S5
    for s in ("S2", "S3", "S4", "S5"):
        a, b = ringkas(pr[s], T3P), ringkas(pr[s], TRIM)
        rows.append(dict(hipotesis="H3", skenario=s, ukuran="RMSE T3P / RMSE AIPW pangkas", nilai=a['rmse'] / b['rmse'],
                         ci_bawah=np.nan, ci_atas=np.nan, lolos=a['rmse'] <= 0.5 * b['rmse']))
    # H4: |bias| T3P < 0,25 x SD pada kelima skenario
    for s in SKENARIO:
        r = ringkas(pr[s], T3P)
        rows.append(dict(hipotesis="H4", skenario=s, ukuran="|bias| / SD T3P", nilai=abs(r['bias']) / r['sd'],
                         ci_bawah=np.nan, ci_atas=np.nan, lolos=abs(r['bias']) < 0.25 * r['sd']))
    # H5 (eksploratif): RMSE T3P / RMSE T3H
    for s in SKENARIO:
        est, lo, hi = rasio_rmse(pr[s], T3P, T3H, rng)
        rows.append(dict(hipotesis="H5 (eksploratif)", skenario=s, ukuran="RMSE T3P / RMSE T3H", nilai=est,
                         ci_bawah=lo, ci_atas=hi, lolos=np.nan))
    put = pd.DataFrame(rows)
    put.to_csv(FOLDER / "putusan_tahap3.csv", index=False)

    ringkasan = {}
    for h in ("H1", "H2", "H3", "H4"):
        g = put[put.hipotesis == h]
        ringkasan[h] = "DIDUKUNG" if g.lolos.all() else f"TIDAK DIDUKUNG ({(~g.lolos.astype(bool)).sum()} dari {len(g)} gagal)"
    klaim = ringkasan["H1"] == "DIDUKUNG" and ringkasan["H2"] == "DIDUKUNG"
    md = ["# Hasil konfirmatori BFDCN tahap 3", "",
          f"Sumber: {sumber}; R per skenario: " + ", ".join(f"{s}={pr[s].rep.nunique()}" for s in SKENARIO), "",
          "| Hipotesis | Putusan |", "|---|---|"]
    md += [f"| {h} | {v} |" for h, v in ringkasan.items()]
    md += ["", f"Klaim keunggulan atas trimming (H1 dan H2): **{'boleh dibuat' if klaim else 'tidak boleh dibuat'}**.",
           "", "## Rincian", "", "| Hipotesis | Skenario | Ukuran | Nilai | CI 95% | Lolos |", "|---|---|---|---|---|---|"]
    for r in put.itertuples():
        ci = f"[{r.ci_bawah:.3f}; {r.ci_atas:.3f}]" if r.ci_bawah == r.ci_bawah else "-"
        ls = "-" if r.lolos != r.lolos else ("ya" if r.lolos else "tidak")
        md.append(f"| {r.hipotesis} | {r.skenario} | {r.ukuran} | {r.nilai:.4f} | {ci} | {ls} |")
    (FOLDER / "HASIL_tahap3.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md[:12]))
    return put


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
