"""Verifikasi MANIFEST_TAHAP3.txt terhadap berkas di repositori, dengan toleransi akhir baris.

Manifest dibuat pada 6 Desember 2026 di salinan kerja Windows (git core.autocrlf=true). Di disk, sebagian berkas
berakhiran CRLF (protokol, novelty.py, config.py, main.py, requirements-lock.txt) dan sebagian LF (berkas yang baru
ditulis), sedangkan git menyimpan semuanya sebagai LF. Hash di manifest adalah hash byte di disk saat itu.

Skrip ini menghitung SHA-256 tiap berkas apa adanya, setelah dinormalkan ke LF, dan setelah dinormalkan ke CRLF, lalu
melaporkan varian yang cocok. Selain akhir baris, isi harus identik byte demi byte; berkas yang tidak cocok pada
ketiga varian dilaporkan GAGAL.

Stempel OpenTimestamps berlaku untuk MANIFEST_TAHAP3.txt berakhiran CRLF (SHA-256 b4fff140...450c). Repositori
menyimpan berkas itu apa adanya (.gitattributes: -text), sehingga dapat diverifikasi langsung:
    ots verify naskah/06_bfdcn_tahap3/MANIFEST_TAHAP3.txt.ots

    python naskah/06_bfdcn_tahap3/skrip/verifikasi_manifest.py
"""
import hashlib
import sys
from pathlib import Path

AKAR = Path(__file__).resolve().parents[3]
FOLDER = Path(__file__).resolve().parents[1]
SHA_MANIFEST = "b4fff1409e2316a893baf10ecd601ff00888de32bed076849ad3af33fb2b450c"


def varian(b):
    lf = b.replace(b"\r\n", b"\n")
    return {"apa adanya": b, "LF": lf, "CRLF": lf.replace(b"\n", b"\r\n")}


def cocok(b, h):
    return [k for k, v in varian(b).items() if hashlib.sha256(v).hexdigest() == h]


def main():
    ok = True
    m = (FOLDER / "MANIFEST_TAHAP3.txt").read_bytes()
    k = cocok(m, SHA_MANIFEST)
    print(f"MANIFEST_TAHAP3.txt (hash yang distempel): {'cocok (' + ', '.join(k) + ')' if k else 'GAGAL'}")
    ok &= bool(k)
    for baris in m.decode("utf-8").splitlines():
        if not baris.strip() or baris.startswith("#"):
            continue
        h, f = baris.split(None, 1)
        p = AKAR / f
        k = cocok(p.read_bytes(), h) if p.exists() else []
        print(f"  {'OK   ' if k else 'GAGAL'} {f}" + (f"  [{', '.join(k)}]" if k else ""))
        ok &= bool(k)
    print("Semua cocok." if ok else "Ada yang tidak cocok.")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
