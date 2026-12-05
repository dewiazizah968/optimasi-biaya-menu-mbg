#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Titik masuk: menjalankan seluruh tahap 2 (Simpleks Big-M, Dua Fase, validasi HiGHS,
pemeriksaan optimalitas, variasi M, grafik konvergensi).

Pemakaian (dari root repo):
    python src/main.py
    python src/main.py --M 1e6
    python src/main.py --sumber excel --excel "data/raw/Data MBG_SD 4-6_FINAL.xlsx"

Sumber data (--sumber): "processed" (default bila data/processed/ ada) membaca keluaran
preprocessing; "excel" membaca langsung dari file Excel. Bila keduanya ada, parameter
processed dibandingkan dengan Excel sebagai pemeriksaan konsistensi.

Keluaran: results/*.csv dan figures/grafik_konvergensi.png
"""
import argparse
import csv
import os
import time

import numpy as np

from data_model import NUTRISI, SATUAN_NUTRISI, baca_data, baca_data_processed, bangun_model
from solver import simpleks_bigM, simpleks_dua_fase
from validasi import solusi_highs, verifikasi

def waktu_rata2(fungsi, ulang=20):
    t0 = time.perf_counter()
    for _ in range(ulang):
        fungsi()
    return (time.perf_counter() - t0) / ulang

def tulis_csv(path, header, baris):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(baris)

def rp(v):
    return f"Rp{v:,.0f}".replace(",", ".")

def cari_excel(folder):
    import glob
    for sub in (os.path.join("data", "raw"), ""):
        hasil = sorted(glob.glob(os.path.join(folder, sub, "*MBG*FINAL*.xlsx")))
        if hasil:
            return hasil[0]
    return os.path.join(folder, "data", "raw", "Data MBG_SD 4-6_FINAL.xlsx")

def main():
    ap = argparse.ArgumentParser()
    folder = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # root repo (src/ satu tingkat di bawahnya)
    ap.add_argument("--excel", default=cari_excel(folder))
    ap.add_argument("--processed", default=os.path.join(folder, "data", "processed"),
                    help="folder keluaran preprocessing")
    ada_proc = os.path.exists(os.path.join(folder, "data", "processed", "parameter_model_mbg.npz"))
    ap.add_argument("--sumber", choices=["processed", "excel"],
                    default="processed" if ada_proc else "excel")
    ap.add_argument("--M", type=float, default=1e6)
    ap.add_argument("--out", default=os.path.join(folder, "results"), help="folder keluaran CSV")
    ap.add_argument("--fig", default=os.path.join(folder, "figures"), help="folder keluaran gambar")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    os.makedirs(args.fig, exist_ok=True)

    if args.sumber == "processed":
        d = baca_data_processed(args.processed)
        print(f"Sumber data: {args.processed}")
        if os.path.exists(args.excel):          # pemeriksaan konsistensi processed vs Excel
            e = baca_data(args.excel)
            cocok = (np.allclose(d["c"], e["c"]) and np.allclose(d["a"], e["a"])
                     and np.allclose(d["g"], e["g"]) and d["nama"] == e["nama"]
                     and np.allclose(d["L"], e["L"]) and np.allclose(d["U"], e["U"])
                     and all(np.allclose(d["batas_sp"][k], e["batas_sp"][k]) for k in e["daftar_kel"]))
            print("Konsistensi processed vs Excel:", "SESUAI" if cocok else "TIDAK SESUAI - jalankan ulang preprocessing")
    else:
        d = baca_data(args.excel)
        print(f"Sumber data: {args.excel}")
    model = bangun_model(d)
    nama = d["nama"]
    print("=" * 78)
    print("MODEL: %d variabel keputusan, %d kendala (<=: %d, >=: %d), %d variabel bentuk standar"
          % (model["n"], len(model["le_b"]) + len(model["ge_b"]), len(model["le_b"]),
             len(model["ge_b"]), model["n"] + len(model["le_b"]) + 2 * len(model["ge_b"])))

    # ---- Tiga penyelesaian -------------------------------------------------
    hasil_bm = simpleks_bigM(model, nama, args.M)
    hasil_2f = simpleks_dua_fase(model, nama)
    hasil_hs = solusi_highs(model)
    t_bm = waktu_rata2(lambda: simpleks_bigM(model, nama, args.M))
    t_2f = waktu_rata2(lambda: simpleks_dua_fase(model, nama))
    t_hs = waktu_rata2(lambda: solusi_highs(model))

    z_hs = hasil_hs["fun"]
    print("\n--- Perbandingan metode ---")
    print(f"{'Metode':<22}{'Status':<10}{'Z (Rp)':>12}{'|dZ| vs HiGHS':>16}{'maks|dx| (g)':>14}{'Iterasi':>14}{'Waktu (ms)':>12}")
    baris_cmp = []
    for h, t in ((hasil_bm, t_bm), (hasil_2f, t_2f), (hasil_hs, t_hs)):
        z = float(model["c"] @ h["x"])
        dz = abs(z - z_hs)
        dx = float(np.abs(h["x"] - hasil_hs["x"]).max())
        it = h["iterasi"]
        if h is hasil_2f:
            it_txt = f"{it} ({h['iter_fase1']}+{h['iter_fase2']})"
        else:
            it_txt = str(it)
        print(f"{h['metode']:<22}{str(h['status'])[:9]:<10}{z:>12.4f}{dz:>16.2e}{dx:>14.2e}{it_txt:>14}{t*1000:>12.2f}")
        baris_cmp.append([h["metode"], h["status"], round(z, 6), f"{dz:.3e}", f"{dx:.3e}", it_txt, round(t * 1000, 3)])
    tulis_csv(os.path.join(args.out, "perbandingan_metode.csv"),
              ["Metode", "Status", "Z (Rp/porsi)", "|dZ| vs HiGHS", "maks |dx| (g)", "Iterasi", "Waktu rata-rata (ms)"], baris_cmp)

    # ---- Menu optimal ------------------------------------------------------
    x = hasil_bm["x"]
    print("\n--- Menu optimal (Big-M buatan sendiri) ---")
    print(f"{'Bahan':<14}{'Gram bersih':>12}{'Biaya (Rp)':>12}{'% biaya':>9}")
    baris_menu = []
    z = float(model["c"] @ x)
    for j in np.argsort(-x):
        if x[j] > 1e-9:
            print(f"{nama[j]:<14}{x[j]:>12.2f}{x[j]*d['c'][j]:>12.0f}{100*x[j]*d['c'][j]/z:>8.1f}%")
            baris_menu.append([nama[j], d["kelompok"][j], round(x[j], 4), round(x[j] * d["c"][j], 2), round(100 * x[j] * d["c"][j] / z, 2)])
    print(f"{'TOTAL':<14}{x.sum():>12.2f}{z:>12.0f}")
    tulis_csv(os.path.join(args.out, "menu_optimal.csv"),
              ["Bahan", "Kelompok", "Gram berat bersih", "Biaya (Rp)", "% biaya"], baris_menu)
    print("\nGizi tercapai vs standar:")
    for i, nm in enumerate(NUTRISI):
        v = float(d["a"][i] @ x)
        print(f"  {nm:<12}{v:>8.2f} {SATUAN_NUTRISI[i]:<5} (batas {d['L'][i]:g} - {d['U'][i]:g})")

    # ---- Harga bayangan ----------------------------------------------------
    print("\n--- Harga bayangan (dual) kendala aktif ---")
    print(f"{'Kendala':<36}{'Big-M':>12}{'Dua Fase':>12}{'HiGHS':>12}")
    baris_dual = []
    etiket = model["le_lab"] + model["ge_lab"]
    y_bm = np.concatenate([hasil_bm["y_le"], hasil_bm["y_ge"]])
    y_2f = np.concatenate([hasil_2f["y_le"], hasil_2f["y_ge"]])
    y_hs = np.concatenate([hasil_hs["y_le"], hasil_hs["y_ge"]])
    for i, lab in enumerate(etiket):
        baris_dual.append([lab, round(y_bm[i], 6), round(y_2f[i], 6), round(y_hs[i], 6)])
        if abs(y_bm[i]) > 1e-9 or abs(y_hs[i]) > 1e-9:
            print(f"{lab:<36}{y_bm[i]:>12.3f}{y_2f[i]:>12.3f}{y_hs[i]:>12.3f}")
    print("(y = perubahan Z per kenaikan 1 satuan ruas kanan: Rp per kkal/g gizi atau Rp per SP)")
    print(f"maks |y Big-M - y HiGHS| = {np.abs(y_bm - y_hs).max():.2e}")
    tulis_csv(os.path.join(args.out, "harga_bayangan.csv"), ["Kendala", "y Big-M", "y Dua Fase", "y HiGHS"], baris_dual)

    # ---- Verifikasi kelayakan dan optimalitas ------------------------------
    print("\n--- Verifikasi kelayakan dan kondisi optimalitas (solusi Big-M) ---")
    cek, zp, zd = verifikasi(model, hasil_bm["x"], hasil_bm["y_le"], hasil_bm["y_ge"])
    baris_ver = []
    for nama_cek, nilai, lulus in cek:
        print(f"  [{'LULUS' if lulus else 'GAGAL'}] {nama_cek:<58}{nilai:>12.3e}")
        baris_ver.append([nama_cek, f"{nilai:.3e}", "LULUS" if lulus else "GAGAL"])
    print(f"  Z primal = {zp:.6f}   Z dual = {zd:.6f}")
    tulis_csv(os.path.join(args.out, "verifikasi_optimalitas.csv"), ["Pemeriksaan", "Nilai", "Hasil"], baris_ver)
    n_aktif = int(sum(abs(v) > 1e-9 for v in y_bm))
    n_pos = int((x > 1e-9).sum())
    print(f"  Variabel positif = {n_pos}, kendala aktif = {n_aktif} "
          f"-> {'nondegenerate' if n_pos == n_aktif else 'degenerate/cek lagi'}")
    print(f"  Reduced cost minimum bahan non-basis = {hasil_bm['rc_x'][x < 1e-9].min():.4f} "
          f"({'>0: solusi tunggal' if hasil_bm['rc_x'][x < 1e-9].min() > 1e-9 else 'ada 0: kemungkinan solusi optimal ganda'})")

    # ---- Variasi nilai M ---------------------------------------------------
    print("\n--- Kestabilan numerik: variasi nilai M ---")
    print(f"{'M':>8}{'Status':>12}{'Iterasi':>9}{'Z (Rp)':>14}{'|dZ|':>11}{'maks|dx|':>11}{'maks|dy|':>11}")
    baris_m = []
    for Mv in (1e1, 1e2, 1e3, 1e6, 1e9, 1e12):
        h = simpleks_bigM(model, nama, Mv)
        zv = float(model["c"] @ h["x"])
        yv = np.concatenate([h["y_le"], h["y_ge"]])
        dz, dx, dy = abs(zv - z_hs), float(np.abs(h["x"] - hasil_hs["x"]).max()), float(np.abs(yv - y_hs).max())
        st = "optimal" if h["status"] == "optimal" else "tak layak"
        print(f"{Mv:>8.0e}{st:>12}{h['iterasi']:>9}{zv:>14.4f}{dz:>11.1e}{dx:>11.1e}{dy:>11.1e}")
        baris_m.append([f"{Mv:g}", h["status"], h["iterasi"], round(zv, 6), f"{dz:.3e}", f"{dx:.3e}", f"{dy:.3e}"])
    tulis_csv(os.path.join(args.out, "variasi_M.csv"),
              ["M", "Status", "Iterasi", "Z (Rp/porsi)", "|dZ| vs HiGHS", "maks |dx|", "maks |dy|"], baris_m)

    # ---- Log iterasi dan grafik konvergensi --------------------------------
    kolom_log = ["fase", "iterasi", "masuk", "keluar", "Z", "biaya_riil", "jumlah_artifisial"]
    tulis_csv(os.path.join(args.out, "log_iterasi_bigM.csv"), kolom_log,
              [[e[k] for k in kolom_log] for e in hasil_bm["log"]])
    tulis_csv(os.path.join(args.out, "log_iterasi_duafase.csv"), kolom_log,
              [[e[k] for k in kolom_log] for e in hasil_2f["log"]])

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(1, 3, figsize=(15, 4.2))
        lb, l2 = hasil_bm["log"], hasil_2f["log"]
        ax[0].semilogy([e["iterasi"] for e in lb], [max(e["Z"], 1e-9) for e in lb], "o-", color="#1f5f99")
        ax[0].set_title(f"Big-M: nilai Z (termasuk penalti), M={args.M:g}")
        ax[0].set_xlabel("Iterasi"); ax[0].set_ylabel("Z (skala log)")
        ax[1].plot([e["iterasi"] for e in lb], [e["biaya_riil"] for e in lb], "o-", color="#d9650f", label="Big-M")
        ax[1].plot([e["iterasi"] for e in l2], [e["biaya_riil"] for e in l2], "s--", color="#2a8f5c", label="Dua Fase")
        ax[1].axhline(z_hs, color="gray", ls=":", label=f"HiGHS: {rp(z_hs)}")
        ax[1].set_title("Biaya bahan riil c·x per iterasi")
        ax[1].set_xlabel("Iterasi"); ax[1].set_ylabel("Rp per porsi"); ax[1].legend()
        ax[2].plot([e["iterasi"] for e in lb], [e["jumlah_artifisial"] for e in lb], "o-", color="#a1306b", label="Big-M")
        f1 = [e for e in l2 if e["fase"] == "Fase1"]
        ax[2].plot([e["iterasi"] for e in f1], [e["Z"] for e in f1], "s--", color="#2a8f5c", label="Dua Fase (Z fase 1)")
        ax[2].set_title("Jumlah variabel artifisial (ketidaklayakan)")
        ax[2].set_xlabel("Iterasi"); ax[2].legend()
        for a_ in ax:
            a_.grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(os.path.join(args.fig, "grafik_konvergensi.png"), dpi=160)
        print(f"\nGrafik tersimpan: {os.path.join(args.fig, 'grafik_konvergensi.png')}")
    except ImportError:
        print("matplotlib tidak ditemukan: grafik dilewati.")
    print(f"Semua keluaran ada di folder: {args.out}")

if __name__ == "__main__":
    main()