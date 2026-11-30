"""Review Studi 1 (29-11-2026) butir 3 - Gambar 1 baru: arsitektur pipeline berbasis konfigurasi.
Nilai pada potongan konfigurasi dibaca dari config.py (bukan diketik), tanpa nama penulis atau tautan repositori.
Keluaran: naskah/01 Resti/revisi_v4/gambar/G1_arsitektur.png (lebar satu kolom, 2,9 in)."""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

AKAR = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(AKAR))
import config as C  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "gambar"; OUT.mkdir(exist_ok=True)
P = C.BENCH_V4
W, H = 2.9, 5.78
fig = plt.figure(figsize=(W, H), dpi=300)
ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis("off")
BIRU, ABU, GARIS = "#E8F0FB", "#F4F4F4", "#333333"


def kotak(x, y, w, h, judul, isi, kunci=None, warna="white"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.012,rounding_size=0.05", fc=warna, ec=GARIS, lw=0.7))
    ty = y + h - 0.1
    ax.text(x + w / 2, ty, judul, ha="center", va="top", fontsize=6.3, fontweight="bold")
    ax.text(x + w / 2, ty - 0.13, isi, ha="center", va="top", fontsize=5.6, linespacing=1.25)
    if kunci:
        ax.text(x + w / 2, y + 0.06, kunci, ha="center", va="bottom", fontsize=5.0, family="monospace", color="#1F4E8C")


def panah(x, y0, y1):
    ax.annotate("", xy=(x, y1), xytext=(x, y0), arrowprops=dict(arrowstyle="-|>", lw=0.7, color=GARIS, mutation_scale=6))


m, lw = 0.08, W - 0.16
y = H - 0.08
h0 = 0.50
kotak(m, y - h0, lw / 2 - 0.04, h0, "Simulated surveys", "tiered random graphs,\nknown effect")
kotak(m + lw / 2 + 0.04, y - h0, lw / 2 - 0.04, h0, "IDHS 2017 births", "weights, PSUs, strata")
y -= h0
tahap = [
    ("1  Conditional independence test", "naive (G², Fisher z) | design-corrected\n(2nd-order Rao–Scott, design t test)",
     "uji · sd_rs_orde · alpha"),
    ("2  Graph discovery", "PC-stable + temporal tiers + Meek rules", "maks_kondisi · TIER"),
    ("3  Adjustment-set rules", "M0–M6, all produced in one pass", "alpha_T · ANALISIS[..].edges"),
    ("4  Shared estimator", "AIPW, cross-fitting by PSU,\ndesign-linearized standard errors", "K · TRIM"),
]
hs = 0.60
for judul, isi, kunci in tahap:
    panah(W / 2, y - 0.02, y - 0.13); y -= 0.15
    kotak(m, y - hs, lw, hs, judul, isi, kunci, BIRU); y -= hs
panah(W / 2, y - 0.02, y - 0.13); y -= 0.15
h1 = 0.50
kotak(m, y - h1, lw / 2 - 0.04, h1, "Simulation output", "validity, FDR,\nRMSE, coverage")
kotak(m + lw / 2 + 0.04, y - h1, lw / 2 - 0.04, h1, "IDHS output", "risk differences\nacross sets")
y -= h1 + 0.1

alpha_T = ", ".join(f"{a:.2f}" for a in P['alpha_T'])
kode = (f"# config.py (excerpt)\n"
        f"BENCH_V4 = dict(..., alpha={P['alpha']},\n"
        f"    alpha_T=[{alpha_T}],\n"
        f"    maks_kondisi={P['maks_kondisi']}, K={P['K']}, ...)\n"
        f"BASELINE = dict(..., uji=\"{C.BASELINE['uji']}\", ...)\n"
        f"NOVELTY = dict(..., sd_rs_orde={C.NOVELTY['sd_rs_orde']}, ...)\n"
        f"TRIM = {tuple(C.TRIM)}\n"
        f"TIER = {{\"perdesaan\": {C.TIER['perdesaan']}, ...,\n"
        f"    \"T_sanitasi\": {C.TIER['T_sanitasi']}, \"Y_diare\": {C.TIER['Y_diare']}}}\n"
        f"ANALISIS[\"sanitasi_diare\"] = dict(\n"
        f"    T=\"T_sanitasi\", Y=\"Y_diare\",\n"
        f"    edges=[\"pend_ibu_thn -> {{T}}\", ...])")
hk = y - 0.08
ax.add_patch(FancyBboxPatch((m, 0.08), lw, hk - 0.08, boxstyle="round,pad=0.012,rounding_size=0.04", fc=ABU,
                            ec="#999999", lw=0.6))
ax.text(m + 0.08, hk - 0.06, kode, ha="left", va="top", fontsize=5.0, family="monospace", linespacing=1.3)
fig.savefig(OUT / "G1_arsitektur.png", dpi=300)
print("tersimpan:", OUT / "G1_arsitektur.png")
