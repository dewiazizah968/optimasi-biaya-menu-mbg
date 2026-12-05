# -*- coding: utf-8 -*-
"""Data dan model: membaca data dari data/processed/ (keluaran preprocessing) atau langsung dari Excel dan membentuk kendala (<=, >=) model LP diet MBG.

Model:
    min  Z = sum_j c_j x_j
    s.t. L_i <= sum_j a_ij x_j <= U_i                 (4 zat gizi)
         Smin_k <= sum_{j in J_k} x_j / g_j <= Smax_k (7 kelompok pangan)
         x_j >= 0                                      (29 bahan, gram berat bersih)
"""
import os

import numpy as np
import openpyxl

NUTRISI = ["Energi", "Protein", "Lemak", "Karbohidrat"]
SATUAN_NUTRISI = ["kkal", "g", "g", "g"]

def _baris_bahan(ws):
    """Baris tabel yang kolom A-nya nomor 1..29 dan kolom B terisi."""
    return [r for r in ws.iter_rows(values_only=True)
            if isinstance(r[0], (int, float)) and r[0] <= 29 and r[1] is not None]

def baca_data(path_excel):
    wb = openpyxl.load_workbook(path_excel, data_only=True)

    bahan = _baris_bahan(wb["Bahan_Pangan"])      # kolom: No, Kelompok, Bahan, Var, ..., Berat 1 SP (I)
    gizi = _baris_bahan(wb["Gizi_TKPI"])          # kolom K-N = energi, protein, lemak, karbo per gram
    harga = _baris_bahan(wb["Harga_Pangan"])      # kolom L = Rp per gram berat bersih
    assert len(bahan) == len(gizi) == len(harga) == 29, "Harus 29 bahan"

    nama = [r[2] for r in bahan]
    kelompok = [r[1] for r in bahan]
    g = np.array([r[8] for r in bahan], float)                       # berat 1 SP (g)
    a = np.array([[r[10], r[11], r[12], r[13]] for r in gizi], float).T   # (4 x 29)
    c = np.array([r[11] for r in harga], float)                      # Rp/g

    # Standar gizi (Standar_Gizi: kolom B = batas bawah, C = batas atas)
    batas_gizi = {}
    for r in wb["Standar_Gizi"].iter_rows(values_only=True):
        if r[0] in NUTRISI and isinstance(r[1], (int, float)) and r[0] not in batas_gizi:
            batas_gizi[r[0]] = (float(r[1]), float(r[2]))
    L = np.array([batas_gizi[n][0] for n in NUTRISI])
    U = np.array([batas_gizi[n][1] for n in NUTRISI])

    # Batas SP kelompok (Batas_Porsi Tabel 1: kolom H = bawah, I = atas)
    daftar_kel = list(dict.fromkeys(kelompok))
    batas_sp = {}
    for r in wb["Batas_Porsi"].iter_rows(values_only=True):
        if r[0] in daftar_kel and isinstance(r[7], (int, float)) and r[0] not in batas_sp:
            batas_sp[r[0]] = (float(r[7]), float(r[8]))
    assert set(batas_sp) == set(daftar_kel), "Batas SP kelompok tidak lengkap"
    return dict(nama=nama, kelompok=kelompok, g=g, a=a, c=c, L=L, U=U,
                daftar_kel=daftar_kel, batas_sp=batas_sp)

def baca_data_processed(folder):
    """Membaca parameter model dari folder data/processed/ (keluaran 02_preprocessing.ipynb).

    Mengembalikan dict dengan kunci yang sama seperti baca_data(), sehingga bangun_model()
    dapat dipakai tanpa perubahan. Berat 1 SP (g) dipulihkan dari matriks kelompok G
    (elemen tak nol = 1/g), nama bahan dari vektor_biaya.csv, urutan kelompok dari batas_sp.csv.
    """
    import csv
    p = np.load(os.path.join(folder, "parameter_model_mbg.npz"))
    c, a, G = p["c"], p["A"], p["G"]
    n = len(c)
    assert a.shape == (4, n) and G.shape[1] == n, "Dimensi parameter tidak sesuai"

    with open(os.path.join(folder, "vektor_biaya.csv"), encoding="utf-8-sig") as f:
        nama = [r["Bahan pangan"] for r in csv.DictReader(f)]
    with open(os.path.join(folder, "batas_sp.csv"), encoding="utf-8-sig") as f:
        baris_sp = list(csv.DictReader(f))
    daftar_kel = [r["Kelompok pangan"] for r in baris_sp]
    batas_sp = {r["Kelompok pangan"]: (float(r["Batas bawah SP"]), float(r["Batas atas SP"]))
                for r in baris_sp}
    assert len(nama) == n and len(daftar_kel) == G.shape[0], "Ukuran file tidak konsisten"

    # Setiap bahan tepat satu kelompok: kolom G punya satu elemen tak nol = 1/g
    assert np.all((G != 0).sum(axis=0) == 1), "Tiap bahan harus berada di tepat satu kelompok"
    idx_kel = np.argmax(G != 0, axis=0)
    kelompok = [daftar_kel[k] for k in idx_kel]
    g = 1.0 / G[idx_kel, np.arange(n)]
    return dict(nama=nama, kelompok=kelompok, g=g, a=a, c=c,
                L=p["L_gizi"].astype(float), U=p["U_gizi"].astype(float),
                daftar_kel=daftar_kel, batas_sp=batas_sp)

def bangun_model(d, batas_sp=None):
    """Menghasilkan baris kendala <= dan >= beserta label dan ruas kanan."""
    batas_sp = batas_sp or d["batas_sp"]
    n = len(d["nama"])
    le_A, le_b, le_lab = [], [], []
    ge_A, ge_b, ge_lab = [], [], []
    for i, nm in enumerate(NUTRISI):
        le_A.append(d["a"][i]); le_b.append(d["U"][i]); le_lab.append(f"{nm} <= {d['U'][i]:g}")
    for k in d["daftar_kel"]:
        row = np.array([1.0 / d["g"][j] if d["kelompok"][j] == k else 0.0 for j in range(n)])
        le_A.append(row); le_b.append(batas_sp[k][1]); le_lab.append(f"SP {k} <= {batas_sp[k][1]:g}")
    for i, nm in enumerate(NUTRISI):
        ge_A.append(d["a"][i]); ge_b.append(d["L"][i]); ge_lab.append(f"{nm} >= {d['L'][i]:g}")
    for k in d["daftar_kel"]:
        row = np.array([1.0 / d["g"][j] if d["kelompok"][j] == k else 0.0 for j in range(n)])
        ge_A.append(row); ge_b.append(batas_sp[k][0]); ge_lab.append(f"SP {k} >= {batas_sp[k][0]:g}")
    return dict(c=d["c"], n=n, le_A=np.array(le_A), le_b=np.array(le_b), le_lab=le_lab,
                ge_A=np.array(ge_A), ge_b=np.array(ge_b), ge_lab=ge_lab)