"""Buat MANIFEST_TAHAP3.txt: SHA-256 protokol, skrip analisis, dan kode yang dipakai simulasi tahap 3.

Jalankan setelah semua berkas di-commit; manifest menolak dibuat bila ada berkas di daftar yang belum di-commit.
Manifest inilah yang distempel OpenTimestamps (lihat PROTOKOL_tahap3_v1.md bagian 6).
"""
import hashlib
import subprocess
import sys
import time
from pathlib import Path

AKAR = Path(__file__).resolve().parents[3]
FOLDER = Path(__file__).resolve().parents[1]
BERKAS = [
    "naskah/06_bfdcn_tahap3/PROTOKOL_tahap3_v1.md",
    "naskah/06_bfdcn_tahap3/skrip/analisis_tahap3.py",
    "naskah/06_bfdcn_tahap3/skrip/buat_manifest.py",
    "bfdcn_overlap.py",
    "bfdcn.py",
    "novelty.py",
    "config.py",
    "main.py",
    "requirements-lock.txt",
]


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def git(*a):
    return subprocess.run(["git", *a], cwd=AKAR, capture_output=True, text=True).stdout.strip()


def main():
    kotor = [f for f in BERKAS if git("status", "--porcelain", "--", f)]
    if kotor:
        sys.exit("Berkas belum di-commit: " + ", ".join(kotor))
    baris = [f"# MANIFEST BFDCN tahap 3 (protokol v1)",
             f"# dibuat {time.strftime('%Y-%m-%d %H:%M:%S %z')}",
             f"# commit {git('rev-parse', 'HEAD')}", ""]
    baris += [f"{sha(AKAR / f)}  {f}" for f in BERKAS]
    out = FOLDER / "MANIFEST_TAHAP3.txt"
    out.write_text("\n".join(baris) + "\n", encoding="utf-8")
    print(out.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
