# -*- coding: utf-8 -*-
"""Validasi: solusi acuan HiGHS (scipy.optimize.linprog) dan pemeriksaan kelayakan serta kondisi optimalitas (KKT).
"""
import numpy as np
from scipy.optimize import linprog

def solusi_highs(model):
    A = np.vstack([model["le_A"], -model["ge_A"]])
    b = np.concatenate([model["le_b"], -model["ge_b"]])
    r = linprog(model["c"], A_ub=A, b_ub=b, bounds=[(0, None)] * model["n"], method="highs")
    n_le = len(model["le_b"])
    marg = r.ineqlin.marginals
    return dict(metode="HiGHS (linprog)", status="optimal" if r.status == 0 else r.message,
                x=r.x, y_le=marg[:n_le], y_ge=-marg[n_le:], fun=r.fun, iterasi=r.nit)

def verifikasi(model, x, y_le, y_ge, tol=1e-6):
    c = model["c"]
    s_le = model["le_b"] - model["le_A"] @ x          # slack (>= 0)
    s_ge = model["ge_A"] @ x - model["ge_b"]          # surplus (>= 0)
    rc = c - model["le_A"].T @ y_le - model["ge_A"].T @ y_ge     # reduced cost (>= 0)
    z_primal = float(c @ x)
    z_dual = float(model["le_b"] @ y_le + model["ge_b"] @ y_ge)
    cek = [
        ("Kelayakan primal: x >= 0", x.min(), x.min() >= -tol),
        ("Kelayakan primal: kendala <= (slack minimum)", s_le.min(), s_le.min() >= -tol),
        ("Kelayakan primal: kendala >= (surplus minimum)", s_ge.min(), s_ge.min() >= -tol),
        ("Kelayakan dual: y(<=) <= 0 (nilai y maksimum)", y_le.max(), y_le.max() <= tol),
        ("Kelayakan dual: y(>=) >= 0 (nilai y minimum)", y_ge.min(), y_ge.min() >= -tol),
        ("Kelayakan dual: reduced cost c - A'y >= 0 (minimum)", rc.min(), rc.min() >= -tol),
        ("Complementary slackness: maks |y_i x slack_i|",
         max(np.abs(y_le * s_le).max(), np.abs(y_ge * s_ge).max()),
         max(np.abs(y_le * s_le).max(), np.abs(y_ge * s_ge).max()) <= 1e-5),
        ("Complementary slackness: maks |rc_j x x_j|", np.abs(rc * x).max(), np.abs(rc * x).max() <= 1e-5),
        ("Dualitas kuat: |Z primal - Z dual|", abs(z_primal - z_dual), abs(z_primal - z_dual) <= 1e-5),
    ]
    return cek, z_primal, z_dual