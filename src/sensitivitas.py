# -*- coding: utf-8 -*-
"""ANALISIS SENSITIVITAS MODEL OPTIMASI MENU MBG

ALUR KERJA PROGRAM
1. Membaca data hasil preprocessing dan membangun model program linear.
2. Menjalankan Simpleks Dua Fase untuk memperoleh solusi serta basis optimal.
3. Mengambil informasi reduced cost dan kolom-kolom tabel akhir untuk menghitung rentang perubahan harga bahan.
4. Menggunakan tabel akhir dan basis optimal untuk menghitung rentang perubahan RHS setiap kendala.
5. Memeriksa hasil analisis dengan menyelesaikan ulang model pada beberapa titik uji menggunakan HiGHS.
6. Menyimpan hasil sensitivitas harga dan RHS ke dalam dua file CSV.

CATATAN
- Solusi optimal dan basis tidak dihitung ulang secara manual; keduanya diambil dari keluaran Simpleks Dua Fase.
- Perhitungan tambahan hanya dilakukan untuk memperoleh rentang sensitivitas.
- Analisis harga dilakukan untuk semua bahan pangan.
- Analisis RHS dilakukan untuk seluruh kendala menggunakan HiGHS.
"""
import argparse
import csv
import os

import numpy as np
from scipy.optimize import linprog

from data_model import baca_data_processed, bangun_model
from solver import simpleks_dua_fase

# Bahan yang dipilih untuk dianalisis perubahan koefisien harganya
BAHAN_DIPILIH = None

# Toleransi numerik untuk mengabaikan nilai yang sangat dekat dengan nol
TOL = 1e-8


def tulis_csv(path, header, rows):
    """Menyimpan header dan baris hasil analisis ke file CSV."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)

def format_batas(nilai):
    """Mengubah batas numerik menjadi format yang mudah dibaca di CSV."""
    return "-inf" if np.isneginf(nilai) else "inf" if np.isposinf(nilai) else round(float(nilai), 8)

def susun_kendala(model):
    """Menyusun kendala <= lalu >= sesuai urutan baris pada model dan tabel."""
    # Kendala <= memakai variabel slack dengan koefisien +1.
    daftar = []
    for i, (A, b, label) in enumerate(zip(model["le_A"], model["le_b"], model["le_lab"])):
        daftar.append({"label": label, "jenis": "<=", "A": A, "b": float(b),
                       "kolom": model["n"] + i, "tanda": 1.0})
    # Kendala >= memakai variabel surplus dengan koefisien -1.
    # Indeks kolomnya ditempatkan setelah seluruh kolom slack.
    n_le = len(model["le_b"])
    for k, (A, b, label) in enumerate(zip(model["ge_A"], model["ge_b"], model["ge_lab"])):
        daftar.append({"label": label, "jenis": ">=", "A": A, "b": float(b),
                       "kolom": model["n"] + n_le + k, "tanda": -1.0})
    return daftar

def rentang_dari_koefisien(rc, arah):
    """Menghitung rentang perubahan koefisien agar reduced cost nonbasis >= 0."""
    # Syarat optimalitas minimisasi: reduced cost setiap variabel nonbasis
    # harus tetap tidak negatif setelah koefisien basis berubah.
    bawah, atas = -np.inf, np.inf
    for r, q in zip(rc, arah):
        if abs(q) <= TOL:
            continue
        batas = r / q
        if q > 0:
            atas = min(atas, batas)
        else:
            bawah = max(bawah, batas)
    return bawah, atas

def rentang_harga(j, data, hasil):
    """Menghitung batas harga bahan j dengan memakai tabel akhir solver."""
    n = data["n"]
    tabel = hasil["tabel"]
    basis = list(hasil["basis"])
    # Baris terakhir tabel memuat reduced cost seluruh variabel bentuk standar
    # (variabel keputusan, slack, dan surplus), bukan hanya variabel keputusan.
    rc = tabel[-1, :-1].copy()
    nonbasis = [k for k in range(tabel.shape[1] - 1) if k not in basis]
    harga_awal = float(data["c"][j])

    # Jika bahan termasuk variabel basis, perubahan harganya memengaruhi
    # reduced cost semua variabel nonbasis melalui baris tabel basis terkait.
    if j in basis:
        baris_basis = basis.index(j)
        arah = tabel[baris_basis, nonbasis]
        delta_min, delta_max = rentang_dari_koefisien(rc[nonbasis], arah)
    else: # perubahan koefisien bahan nonbasis hanya mengubah reduced cost bahan tersebut secara langsung.
        delta_min, delta_max = -float(rc[j]), np.inf  

    # Batasi harga minimum pada nol karena harga bahan tidak mungkin negatif.
    delta_min = max(delta_min, -harga_awal)
    return harga_awal, harga_awal + delta_min, (harga_awal + delta_max if np.isfinite(delta_max) else np.inf)

def rentang_rhs(indice, kendala, hasil):
    """Menghitung rentang RHS saat seluruh variabel basis tetap layak."""
    tabel = hasil["tabel"]
    basis = list(hasil["basis"])
    m = len(basis)
    x_basis = tabel[:m, -1]
    item = kendala[indice]

    # Kolom slack pada tabel merepresentasikan +e_i, sedangkan kolom surplu merepresentasikan -e_i. 
    # Digunakan untuk melihat perubahan nilai variabel basis ketika RHS kendala terkait diubah.
    arah = item["tanda"] * tabel[:m, item["kolom"]]

    # Rentang dicari dengan menjaga setiap nilai variabel basis tetap >= 0.
    bawah, atas = -np.inf, np.inf
    for xb, q in zip(x_basis, arah):
        if q > TOL:
            bawah = max(bawah, -xb / q)
        elif q < -TOL:
            atas = min(atas, -xb / q)
    return float(item["b"]), bawah, atas, arah

def highs(model, c=None, le_b=None, ge_b=None):
    """Menyelesaikan model dengan HiGHS sebagai pembanding independen."""
    c = model["c"] if c is None else c
    le_b = model["le_b"] if le_b is None else le_b
    ge_b = model["ge_b"] if ge_b is None else ge_b
    # scipy.linprog menerima kendala berbentuk A_ub x <= b_ub.
    # Karena itu kendala >= dikalikan -1 agar berubah menjadi <=.
    A = np.vstack([model["le_A"], -model["ge_A"]])
    b = np.concatenate([le_b, -ge_b])
    return linprog(c, A_ub=A, b_ub=b, bounds=[(0, None)] * model["n"], method="highs")

def titik_uji(bawah, atas, nilai_awal):
    """Menentukan titik uji di dalam rentang dan di luar batas berhingga."""
    # Skala digunakan agar jarak titik uji tetap proporsional terhadap nilai awal.
    skala = max(abs(nilai_awal), 1.0)
    dalam = []
    luar = []
    if np.isfinite(bawah) and np.isfinite(atas):
        dalam.append((bawah + atas) / 2)
    elif np.isfinite(bawah):
        dalam.append(bawah + skala)
    elif np.isfinite(atas):
        dalam.append(atas - skala)
    else:
        dalam.append(nilai_awal)
    if np.isfinite(bawah):
        nilai_bawah = bawah - max(1e-4, 0.1 * max(abs(bawah), skala))
        luar.append(("Di bawah batas", nilai_bawah))
    if np.isfinite(atas):
        nilai_atas = atas + max(1e-4, 0.1 * max(abs(atas), skala))
        luar.append(("Di atas batas", nilai_atas))
    return dalam[0], luar


def verifikasi_harga(model, data, hasil, j, harga_awal, batas_bawah, batas_atas):
    """Memeriksa rentang harga dengan membandingkan prediksi basis dan HiGHS."""
    x0 = hasil["x"]
    z0 = float(data["c"] @ x0)
    dalam, luar = titik_uji(batas_bawah, batas_atas, harga_awal)
    hasil_cek = []

    # Di dalam rentang: basis lama seharusnya masih optimal, sehingga nilai
    # objektif dan solusi HiGHS diharapkan sama dengan prediksi basis awal.
    c_baru = data["c"].copy()
    c_baru[j] = dalam
    h = highs(model, c=c_baru)
    z_pred = z0 + (dalam - harga_awal) * x0[j]
    cocok = h.success and np.isclose(h.fun, z_pred, rtol=1e-6, atol=1e-5) and np.allclose(h.x, x0, rtol=1e-6, atol=1e-5)
    hasil_cek.append(("Dalam rentang", dalam, "LULUS" if cocok else "PERLU DICEK"))

    # Di luar rentang: periksa apakah HiGHS menemukan nilai objektif yang lebih
    # baik daripada prediksi jika basis lama dipertahankan.
    for posisi, nilai in luar:
        # Harga tidak boleh negatif.
        # Jika titik uji di bawah batas menghasilkan harga negatif, gunakan setengah dari batas bawah sebagai titik pengujian.
        if nilai < 0:
            if posisi == "Di bawah batas" and batas_bawah > 0:
                nilai = batas_bawah / 2
            else:
                continue
        c_baru = data["c"].copy()
        c_baru[j] = nilai
        h = highs(model, c=c_baru)
        z_pred = z0 + (nilai - harga_awal) * x0[j]
        berubah = h.success and h.fun < z_pred - 1e-5
        hasil_cek.append((posisi, nilai, "LULUS" if berubah else "PERLU DICEK"))
    return hasil_cek

def verifikasi_rhs(model, data, hasil, kendala, idx, rhs_awal, bawah, atas, arah):
    """Memeriksa rentang RHS dengan membandingkan prediksi basis dan HiGHS."""
    x0 = hasil["x"]
    z0 = float(data["c"] @ x0)
    dalam, luar = titik_uji(rhs_awal + bawah, rhs_awal + atas, rhs_awal)
    item = kendala[idx]
    m = len(hasil["basis"])
    xb0 = hasil["tabel"][:m, -1]

    # Prediksi nilai variabel basis setelah RHS digeser ke titik di dalam rentang.
    xb_dalam = xb0 + arah * (dalam - rhs_awal)
    x_pred = np.zeros(model["n"])
    for r, j in enumerate(hasil["basis"]):
        if j < model["n"]:
            x_pred[j] = xb_dalam[r]

    # Harga bayangan menunjukkan perubahan nilai objektif per satu unit 
    # perubahan RHS, dengan mengambil komponen sesuai jenis kendalanya.
    y = hasil["y_le"][idx] if item["jenis"] == "<=" else hasil["y_ge"][idx - len(model["le_b"])]
    z_pred = z0 + y * (dalam - rhs_awal)
    rhs_le = model["le_b"].copy()
    rhs_ge = model["ge_b"].copy()
    if item["jenis"] == "<=":
        rhs_le[idx] = dalam
    else:
        rhs_ge[idx - len(model["le_b"])] = dalam
    h = highs(model, le_b=rhs_le, ge_b=rhs_ge)
    cocok = h.success and np.isclose(h.fun, z_pred, rtol=1e-6, atol=1e-5) and np.allclose(h.x, x_pred, rtol=1e-6, atol=1e-5)
    hasil_cek = [("Dalam rentang", dalam, "LULUS" if cocok else "PERLU DICEK")]

    for posisi, nilai in luar:
        rhs_le = model["le_b"].copy()
        rhs_ge = model["ge_b"].copy()
        if item["jenis"] == "<=":
            rhs_le[idx] = nilai
        else:
            rhs_ge[idx - len(model["le_b"])] = nilai
        h = highs(model, le_b=rhs_le, ge_b=rhs_ge)

        # Di luar rentang, basis lama kehilangan kelayakan primal. Karena itu
        # solusi HiGHS diharapkan tidak lagi sama dengan solusi awal.
        berubah = (not h.success) or (h.success and not np.allclose(h.x, x0, rtol=1e-6, atol=1e-5))
        hasil_cek.append((posisi, nilai, "LULUS" if berubah else "PERLU DICEK"))
    return hasil_cek


def main():
    """Mengatur seluruh proses analisis dan menyimpan hasil akhirnya."""
    parser = argparse.ArgumentParser(description="Analisis sensitivitas harga bahan dan RHS kendala MBG.")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    parser.add_argument("--processed", default=os.path.join(root, "data", "processed"))
    parser.add_argument("--out", default=os.path.join(root, "results"))
    args = parser.parse_args()

    # LANGKAH 1 — Baca data preprocessing dan bentuk model program linear.
    data = baca_data_processed(args.processed)
    model = bangun_model(data)

    # LANGKAH 2 — Ambil solusi optimal, basis, dan tabel akhir dari solver.
    hasil = simpleks_dua_fase(model, data["nama"])
    if hasil["status"] != "optimal":
        raise RuntimeError(f"Simpleks Dua Fase tidak optimal: {hasil['status']}")

    nama = data["nama"]
    # Siapkan daftar kendala agar urutannya konsisten dengan tabel simpleks.
    kendala = susun_kendala(model)
    print(f"Solusi optimal diambil dari Simpleks Dua Fase: Z = Rp{model['c'] @ hasil['x']:,.2f}")
    print(f"Basis: {len(hasil['basis'])} variabel; tabel akhir: {hasil['tabel'].shape}")

    # LANGKAH 3 — Analisis sensitivitas harga bahan.
    # Hitung batas harga yang menjaga reduced cost variabel nonbasis tetap
    # memenuhi syarat optimalitas, lalu verifikasi dengan HiGHS.
    rows_harga = []
    bahan_dianalisis = nama if BAHAN_DIPILIH is None else BAHAN_DIPILIH
    for bahan in bahan_dianalisis:
        if bahan not in nama:
            raise ValueError(f"Bahan '{bahan}' tidak ditemukan dalam data.")
        j = nama.index(bahan)
        awal, minimum, maksimum = rentang_harga(j, model, hasil)
        cek = verifikasi_harga(model, data, hasil, j, awal, minimum, maksimum)
        status = "; ".join(f"{jenis}={hasil_cek}" for jenis, _, hasil_cek in cek)
        rows_harga.append([bahan, awal, format_batas(minimum), format_batas(maksimum),
                           hasil["x"][j], status])
        print(f"Harga {bahan}: Rp{minimum:,.4f} s.d. "
              f"{'tak terbatas' if np.isinf(maksimum) else f'Rp{maksimum:,.4f}'} | {status}")
    tulis_csv(os.path.join(args.out, "sensitivitas_harga.csv"),
              ["Bahan", "Harga awal (Rp/g)", "Batas bawah (Rp/g)", "Batas atas (Rp/g)",
               "Jumlah optimal (g)", "Verifikasi HiGHS"], rows_harga)

    # LANGKAH 4 — Analisis sensitivitas RHS seluruh kendala.
    # Hitung rentang RHS yang menjaga variabel basis tetap nonnegatif.
    # Verifikasi dilakukan pada kendala aktif karena perubahan RHS kendala
    # tidak aktif belum tentu mengubah solusi basis pada titik awal.
    rows_rhs = []
    for i, item in enumerate(kendala):
        awal, bawah, atas, arah = rentang_rhs(i, kendala, hasil)
        # Slack/surplus nol berarti kendala tepat pada batasnya (aktif).
        # Jika nilainya positif, kendala masih memiliki kelonggaran (tidak aktif).
        if item["jenis"] == "<=":
            slack = awal - float(item["A"] @ hasil["x"])
        else:
            slack = float(item["A"] @ hasil["x"]) - awal
        aktif = abs(slack) <= 1e-6
        # Verifikasi dilakukan pada seluruh kendala, baik kendala aktif maupun tidak aktif.
        cek = verifikasi_rhs(model, data, hasil, kendala, i, awal, bawah, atas, arah)
        status = "; ".join(f"{jenis}={hasil_cek}" for jenis, _, hasil_cek in cek) if cek else "Tidak diuji (kendala tidak aktif)"
        rows_rhs.append([item["label"], item["jenis"], awal, format_batas(awal + bawah),
                         format_batas(awal + atas), round(slack, 8), "Ya" if aktif else "Tidak", status])
        print(f"RHS {item['label']}: [{format_batas(awal + bawah)}, {format_batas(awal + atas)}] "
              f"| {'aktif' if aktif else 'tidak aktif'} | {status}")
    tulis_csv(os.path.join(args.out, "sensitivitas_rhs.csv"),
              ["Kendala", "Jenis", "RHS awal", "Batas bawah RHS", "Batas atas RHS",
               "Slack/surplus", "Aktif", "Verifikasi HiGHS"], rows_rhs)

    # LANGKAH 5 — Kedua tabel hasil disimpan dalam folder keluaran.
    print(f"\nFile tersimpan di: {args.out}")

if __name__ == "__main__":
    main()