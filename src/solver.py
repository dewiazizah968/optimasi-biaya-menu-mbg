# -*- coding: utf-8 -*-
"""Inti algoritma: Simpleks Big-M dan Simpleks Dua Fase.

Bentuk standar: 29 variabel keputusan + 11 slack + 11 surplus + 11 artifisial = 62 variabel, 22 persamaan.
Kolom tabel: x (29) | slack (11) | surplus (11) | artifisial (11).
Harga bayangan (dual) dibaca dari reduced cost kolom slack/surplus pada tabel akhir.
"""
import numpy as np

def bangun_tabel(model, nama_bahan):
    """Tabel awal bentuk standar. Kolom: x (n) | slack | surplus | artifisial."""
    n, n_le, n_ge = model["n"], len(model["le_b"]), len(model["ge_b"])
    m = n_le + n_ge
    N = n + n_le + n_ge + n_ge
    T = np.zeros((m + 1, N + 1))
    info = [("x", j, nama_bahan[j]) for j in range(n)]
    info += [("s", i, f"s{i+1}") for i in range(n_le)]
    info += [("e", k, f"e{k+1}") for k in range(n_ge)]
    info += [("A", k, f"A{k+1}") for k in range(n_ge)]
    for i in range(n_le):
        T[i, :n] = model["le_A"][i]
        T[i, n + i] = 1.0
        T[i, -1] = model["le_b"][i]
    for k in range(n_ge):
        i = n_le + k
        T[i, :n] = model["ge_A"][k]
        T[i, n + n_le + k] = -1.0
        T[i, n + n_le + n_ge + k] = 1.0
        T[i, -1] = model["ge_b"][k]
    assert (T[:m, -1] > 0).all(), "Semua ruas kanan harus positif"
    basis = [n + i for i in range(n_le)] + [n + n_le + n_ge + k for k in range(n_ge)]
    return T, basis, info

def harga_baris_z(T, basis, cost):
    """Isi baris Z (c_j - z_j) dan koreksi agar variabel basis bernilai 0 pada baris Z."""
    T[-1, :-1] = cost
    T[-1, -1] = 0.0
    for i, b in enumerate(basis):
        if cost[b] != 0.0:
            T[-1] -= cost[b] * T[i]

def pivot(T, basis, r, j):
    T[r] /= T[r, j]
    for i in range(T.shape[0]):
        if i != r and T[i, j] != 0.0:
            T[i] -= T[i, j] * T[r]
    basis[r] = j

def jalankan_simpleks(T, basis, info, cost_riil, tol_opt, fase, tol_piv=1e-9, maks_iter=5000):
    """Iterasi simpleks (minimisasi). Aturan Dantzig, beralih ke aturan Bland saat stagnan."""
    m = T.shape[0] - 1
    log = []

    def catat(it, masuk, keluar):
        xb = T[:m, -1]
        riil = sum(cost_riil[basis[i]] * xb[i] for i in range(m))
        art = sum(xb[i] for i in range(m) if info[basis[i]][0] == "A")
        log.append(dict(fase=fase, iterasi=it, masuk=masuk, keluar=keluar,
                        Z=-T[-1, -1], biaya_riil=riil, jumlah_artifisial=art))

    catat(0, "-", "-")
    stagnan, bland = 0, False
    for it in range(1, maks_iter + 1):
        rc = T[-1, :-1]
        if bland:
            idx = np.where(rc < -tol_opt)[0]
            if idx.size == 0:
                return "optimal", log
            j = int(idx[0])
        else:
            j = int(np.argmin(rc))
            if rc[j] >= -tol_opt:
                return "optimal", log
        kol = T[:m, j]
        pos = np.where(kol > tol_piv)[0]
        if pos.size == 0:
            return "tak_terbatas", log
        rasio = T[pos, -1] / kol[pos]
        rmin = rasio.min()
        seri = pos[rasio <= rmin + 1e-12 * max(1.0, abs(rmin))]
        r = int(seri[np.argmin([basis[t] for t in seri])])      # tie-break: indeks basis terkecil
        langkah = T[r, -1] / T[r, j]
        keluar = info[basis[r]][2]
        pivot(T, basis, r, j)
        T[:m, -1][(T[:m, -1] < 0) & (T[:m, -1] > -1e-10)] = 0.0   # buang galat pembulatan
        stagnan = stagnan + 1 if langkah <= 1e-12 else 0
        bland = stagnan > 30
        catat(it, info[j][2], keluar)
    return "maks_iter", log

def ekstrak(T, basis, info, model):
    """Ambil x, variabel dual, dan reduced cost dari tabel akhir."""
    n, n_le, n_ge = model["n"], len(model["le_b"]), len(model["ge_b"])
    m = T.shape[0] - 1
    nilai = np.zeros(T.shape[1] - 1)
    for i, b in enumerate(basis):
        nilai[b] = T[i, -1]
    x = nilai[:n].copy()
    rc = T[-1, :-1]
    # Baris <=  : y = -(reduced cost kolom slack)   (dZ/db <= 0)
    # Baris >=  : y = +(reduced cost kolom surplus) (dZ/db >= 0)
    y_le = np.array([-rc[n + i] for i in range(n_le)])
    y_ge = np.array([rc[n + n_le + k] for k in range(n_ge)])
    art = sum(nilai[j] for j in range(len(info)) if info[j][0] == "A")
    return x, y_le, y_ge, rc[:n].copy(), art

def simpleks_bigM(model, nama_bahan, M=1e6):
    T, basis, info = bangun_tabel(model, nama_bahan)
    n, N = model["n"], len(info)
    cost = np.zeros(N); cost[:n] = model["c"]
    cost_riil = cost.copy()
    for j, (jenis, _, _) in enumerate(info):
        if jenis == "A":
            cost[j] = M
    harga_baris_z(T, basis, cost)
    tol_opt = 1e-9 + 1e-14 * M          # toleransi optimalitas mengikuti skala M
    status, log = jalankan_simpleks(T, basis, info, cost_riil, tol_opt, "BigM")
    x, y_le, y_ge, rc_x, art = ekstrak(T, basis, info, model)
    if status == "optimal" and art > 1e-6:
        status = "tak_layak (artifisial > 0, M terlalu kecil)"
    return dict(metode=f"Big-M (M={M:g})", status=status, x=x, y_le=y_le, y_ge=y_ge,
                rc_x=rc_x, art=art, log=log, iterasi=len(log) - 1, tabel=T, basis=basis, info=info)

def simpleks_dua_fase(model, nama_bahan):
    T, basis, info = bangun_tabel(model, nama_bahan)
    n, N = model["n"], len(info)
    cost1 = np.array([1.0 if jn == "A" else 0.0 for jn, _, _ in info])
    harga_baris_z(T, basis, cost1)
    status, log1 = jalankan_simpleks(T, basis, info, np.zeros(N), 1e-9, "Fase1")
    if -T[-1, -1] > 1e-7:
        return dict(metode="Dua Fase", status="tak_layak", log=log1, iterasi=len(log1) - 1)

    # Keluarkan variabel artifisial yang masih tersisa di basis (bernilai 0)
    hapus_baris = []
    for i in range(len(basis)):
        if info[basis[i]][0] == "A":
            kand = [j for j in range(N) if info[j][0] != "A" and abs(T[i, j]) > 1e-9]
            if kand:
                pivot(T, basis, i, max(kand, key=lambda j: abs(T[i, j])))
            else:
                hapus_baris.append(i)            # baris redundan

    # Fase 2: buang kolom artifisial dan baris redundan, pasang biaya asli
    kolom = [j for j in range(N) if info[j][0] != "A"]
    baris = [i for i in range(len(basis)) if i not in hapus_baris]
    peta = {lama: baru for baru, lama in enumerate(kolom)}
    T2 = np.vstack([T[np.ix_(baris, kolom + [N])], np.zeros((1, len(kolom) + 1))])
    basis2 = [peta[basis[i]] for i in baris]
    info2 = [info[j] for j in kolom]
    cost2 = np.zeros(len(kolom)); cost2[:n] = model["c"]
    harga_baris_z(T2, basis2, cost2)
    status2, log2 = jalankan_simpleks(T2, basis2, info2, cost2, 1e-9, "Fase2")
    x, y_le, y_ge, rc_x, art = ekstrak(T2, basis2, info2, model)
    iter_fase2 = len(log2) - 1
    for e in log2:                                   # lanjutkan penomoran iterasi
        e["iterasi"] += len(log1) - 1
    return dict(metode="Dua Fase", status=status2, x=x, y_le=y_le, y_ge=y_ge, rc_x=rc_x, art=art,
                log=log1 + log2[1:], iterasi=(len(log1) - 1) + iter_fase2,
                iter_fase1=len(log1) - 1, iter_fase2=iter_fase2, tabel=T2, basis=basis2, info=info2)