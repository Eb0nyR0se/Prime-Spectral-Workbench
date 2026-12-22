import os, sys, re, math, json, csv, sqlite3, traceback
from datetime import datetime
from collections import defaultdict, deque, Counter
import numpy as np
import pyqtgraph as pg
from pyqtgraph.Qt import QtCore, QtGui, QtWidgets
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

import sys

import os as _portable_os

BASE_DIR = _portable_os.path.dirname(_portable_os.path.abspath(__file__))

import traceback

from datetime import datetime

import csv

import sqlite3

from collections import defaultdict, deque, Counter

import pyqtgraph as pg

import re, math, json

import sys

import math as _safe_math

def _prime_digit_count(p):
    if hasattr(p, 'exact_digits'):
        return p.exact_digits
    if isinstance(p, int):
        if p < 10:
            return 1
        bl = p.bit_length()
        if bl <= 64:
            return len(str(p))
        return int(bl * 0.3010299956639812) + 1
    return len(str(p))

def _prime_short_label(p, edge=6):
    if hasattr(p, 'exact_digits'):
        tag = f' [{p.expr_str}]' if getattr(p, 'expr_str', None) else ''
        return f'{p.head_str[:edge]}..{p.tail_str[-edge:]} ({p.exact_digits:,}d){tag}'
    if isinstance(p, int) and p.bit_length() > 128:
        bl = p.bit_length()
        digs = int(bl * 0.3010299956639812) + 1
        top_bits = p >> max(0, bl - 48)
        low_dec = p % (10 ** edge)
        return f"{str(top_bits)[:edge]}..{low_dec:0{edge}d} ({digs:,}d)"
    s = str(p)
    return s if len(s) <= 2 * edge + 2 else f"{s[:edge]}..{s[-edge:]}"

def _db_safe_row(row):
    if isinstance(row, (tuple, list)):
        out = []
        for x in row:
            if isinstance(x, int) and x.bit_length() > 62:
                if x.bit_length() > 16384:
                    # Store compact hex representation for multi-thousand / 10B-digit primes so SQLite never stalls
                    out.append("0x" + hex(x)[2:])
                else:
                    out.append(str(x))
            else:
                out.append(x)
        return tuple(out)
    if isinstance(row, int) and row.bit_length() > 62:
        return ("0x" + hex(row)[2:]) if row.bit_length() > 16384 else str(row)
    return row

def _to_int64_safe(val):
    iv = int(val)
    if -9223372036854775807 <= iv <= 9223372036854775807:
        return iv
    m30 = iv % 30
    bl = min(iv.bit_length(), 2000000000)
    return (bl * 1000000 + (iv & 0xFFFFF)) * 30 + m30

def _safe_float(val, fallback=1e300):
    if isinstance(val, int):
        if val.bit_length() > 1000:
            return -fallback if val < 0 else fallback
        return float(val)
    try:
        return float(val)
    except Exception:
        return fallback

def _safe_log(val):
    if hasattr(val, 'exact_ln'):
        return val.exact_ln
    if isinstance(val, int):
        bl = val.bit_length()
        if bl > 500:
            return bl * 0.6931471805599453
        return _safe_math.log(max(float(val), 2.0))
    fv = _safe_float(val)
    return _safe_math.log(max(fv, 2.0))

def _safe_log10(val):
    return _safe_log(val) * 0.4342944819032518

def _safe_log2(val):
    if isinstance(val, int) and val.bit_length() > 500:
        return float(val.bit_length())
    return _safe_log(val) * 1.4426950408889634

from pyqtgraph.Qt import QtCore, QtGui, QtWidgets

sys.setrecursionlimit(25000)

import numpy as np

try:
    from scipy.spatial import cKDTree as _cKDTree
except Exception:
    _cKDTree = None

ZETA_ZEROS = np.array([
    14.1347251417, 21.0220396388, 25.0108575801, 30.4248761259, 32.9350615877,
    37.5861781588, 40.9187190121, 43.3270732809, 48.0051508812, 49.7738324777,
    52.9703214777, 56.4462476971, 59.3470440026, 60.8317785246, 65.1125440481,
    67.0798105295, 69.5464017112, 72.0671576745, 75.7046906991, 77.1448400689,
    79.3373750202, 82.9103808541, 84.7354929805, 87.4252746131, 88.8091112076,
    92.4918992706, 94.6513440405, 95.8706342282, 98.8311942182, 101.3178510057,
    103.7255380405, 105.4466230523, 107.1686111843, 111.0295355432, 111.8746591770,
    114.3202209155, 116.2266803209, 118.7907828660, 121.3701250024, 122.9468292936,
    124.2568185543, 127.5166838796, 129.5787041999, 131.0876885309, 133.4977372030,
    134.7565097534, 138.1160420545, 139.7362089521, 141.1237074040, 143.1118458076,
    146.0009824868, 147.4227653426, 150.0535204208, 150.9252576122, 153.0246938112,
    156.1129092942, 157.5975918176, 158.8499881714, 161.1889641376, 163.0307096872,
    165.5370691879, 167.1844399782, 169.0945154156, 169.9119764794, 173.4115365196,
    174.7541915234, 176.4414342977, 178.3774077761, 179.9164840203, 182.2070784844,
    184.8744678484, 185.5987836777, 187.2289225835, 189.4161586560, 192.0266563607,
    193.0797266038, 195.2653966795, 196.8764818410, 198.0153096763, 201.2647519437,
    202.4935945141, 204.1896718031, 205.3946972022, 207.9062588878, 209.5765097169,
    211.6908625954, 213.3479193597, 214.5470447835, 216.1695385083, 219.0675963490,
    220.7149188393, 221.4307055547, 224.0070002546, 224.9833246700, 227.4214442797,
    229.3374133055, 231.2501887005, 231.9872352532, 233.6934041789, 236.5242296658
])

CLASS_STYLES = {
    "2p+-1 Equation Bridge": ("#ff2a6d", 8),
    "Constellation (k>=4)":   ("#ffd60a", 7),
    "Triplet Tuple (k=3)":    ("#d946ef", 6),
    "Twin Couple (dp=2)":     ("#00f59b", 6),
    "Cousin Couple (dp=4)":   ("#00d4ff", 5),
    "Sexy Couple (dp=6)":     ("#ff7b00", 5),
    "Gap-8 Couple (dp=8)":    ("#818cf8", 5),
    "Isolated Prime (k=1)":   ("#cbd5e1", 6.2),
}

EDGE_COLORS = {
    "Affine Eq (2p+-1)":  (244, 63, 94, 175),
    "Twin Couple (dp=2)": (16, 185, 129, 135),
    "Cousin Couple (dp=4)": (6, 182, 212, 125),
    "Sexy Couple (dp=6)": (59, 130, 246, 125),
    "Gap-8 Couple (dp=8)": (99, 102, 241, 115),
}

def big_log(n):
    s = str(n)
    if len(s) <= 300:
        return _safe_log(n)
    lead = _safe_float(s[:15]) / (10.0 ** 14)
    return _safe_log(lead) + (len(s) - 1) * _safe_log(10.0)

def approx_li(x):
    if x < 2.0:
        return 0.0
    lnx = _safe_log(x)
    term = 1.0
    total = 0.0
    for k in range(1, 12):
        total += term
        term *= k / lnx
        if term < 1e-9:
            break
    return (x / lnx) * total

SPHERE_THEMES = {
    "Bioluminescent Plasma (Cyan / Magenta)": {
        "stops": [(0.0, (3, 6, 18)), (0.24, (14, 72, 165)), (0.50, (0, 215, 255)), (0.76, (195, 72, 235)), (0.92, (245, 165, 255)), (1.0, (255, 245, 255))],
        "spiral_rgba": (56, 232, 255, 145),
        "wave_amp": 0.16,
    },
    "Solar-Ember Gold (Classic)": {
        "stops": [(0.0, (4, 2, 10)), (0.28, (95, 24, 12)), (0.58, (215, 85, 18)), (0.84, (252, 185, 45)), (1.0, (255, 248, 210))],
        "spiral_rgba": (255, 200, 70, 115),
        "wave_amp": 0.06,
    },
    "Quantum Biolume (Aqua / Ultraviolet)": {
        "stops": [(0.0, (5, 4, 20)), (0.28, (68, 24, 155)), (0.56, (120, 58, 235)), (0.80, (16, 225, 210)), (1.0, (215, 255, 250))],
        "spiral_rgba": (45, 245, 220, 135),
        "wave_amp": 0.14,
    },
    "Supernova Nebula (Cobalt / Crimson-Rose)": {
        "stops": [(0.0, (4, 6, 22)), (0.28, (22, 65, 185)), (0.56, (155, 28, 125)), (0.82, (248, 72, 145)), (1.0, (255, 225, 240))],
        "spiral_rgba": (255, 105, 175, 135),
        "wave_amp": 0.13,
    },
    "Emerald Matrix (Phosphor Jade / Gold)": {
        "stops": [(0.0, (2, 12, 10)), (0.30, (8, 88, 68)), (0.60, (16, 205, 135)), (0.85, (195, 235, 75)), (1.0, (255, 252, 210))],
        "spiral_rgba": (52, 240, 165, 130),
        "wave_amp": 0.11,
    },
    "Arctic Aurora (Ice Cyan / Violet)": {
        "stops": [(0.0, (4, 10, 22)), (0.30, (28, 115, 195)), (0.60, (95, 225, 255)), (0.84, (185, 145, 255)), (1.0, (248, 248, 255))],
        "spiral_rgba": (140, 235, 255, 135),
        "wave_amp": 0.12,
    },
}

def get_sphere_theme_lut(theme_name="Bioluminescent Plasma (Cyan / Magenta)", max_alpha=235):
    spec = SPHERE_THEMES.get(theme_name, SPHERE_THEMES["Bioluminescent Plasma (Cyan / Magenta)"])
    stops = spec["stops"]
    pos = np.array([s[0] for s in stops], dtype=float)
    cols = np.array([s[1] for s in stops], dtype=float)
    t = np.linspace(0.0, 1.0, 256)
    lut = np.zeros((256, 4), dtype=np.ubyte)
    for ch in range(3):
        lut[:, ch] = np.clip(np.interp(t, pos, cols[:, ch]), 0, 255).astype(np.ubyte)
    lut[:, 3] = np.clip(np.linspace(0, max_alpha, 256), 0, 255).astype(np.ubyte)
    return lut, spec

def build_solar_ember_image(pts, bounds=(-1.15, 1.15, -1.15, 1.15), theme_name="Bioluminescent Plasma (Cyan / Magenta)"):
    import numpy as _np
    xmin, xmax, ymin, ymax = bounds
    res = 640
    rgba = _np.zeros((res, res, 4), dtype=_np.uint8)
    if pts is None or len(pts) == 0:
        item = pg.ImageItem(rgba)
        item.setRect(QtCore.QRectF(xmin, ymin, xmax - xmin, ymax - ymin))
        return item

    arr = _np.asarray(pts, dtype=float)
    valid = _np.isfinite(arr[:, 0]) & _np.isfinite(arr[:, 1])
    arr = arr[valid]
    if len(arr) == 0:
        item = pg.ImageItem(rgba)
        item.setRect(QtCore.QRectF(xmin, ymin, xmax - xmin, ymax - ymin))
        return item

    H, _, _ = _np.histogram2d(
        arr[:, 0],
        arr[:, 1],
        bins=res,
        range=[[xmin, xmax], [ymin, ymax]],
    )

    sig_px = 14.0 if len(arr) < 400 else (8.5 if len(arr) < 2500 else 4.8)
    try:
        from scipy.ndimage import gaussian_filter as _gf
        G = _gf(H.astype(float), sigma=sig_px, mode="constant")
    except Exception:
        rad = max(6, int(round(2.5 * sig_px)))
        _x = _np.arange(-rad, rad + 1, dtype=float)
        _k = _np.exp(-0.5 * (_x / sig_px) ** 2)
        _k /= _k.sum()
        G = _np.apply_along_axis(lambda m: _np.convolve(m, _k, mode="same"), 0, H.astype(float))
        G = _np.apply_along_axis(lambda m: _np.convolve(m, _k, mode="same"), 1, G)

    pos_g = G[G > 0]
    peak = float(_np.max(pos_g)) if (len(arr) <= 25 and len(pos_g) > 0) else (float(_np.percentile(pos_g, 96.0)) if len(pos_g) > 0 else 1.0)
    if peak <= 0.0:
        peak = 1.0
    norm = _np.clip(G / peak, 0.0, 1.0)

    thresh = 0.015 if len(arr) <= 25 else (0.04 if len(arr) < 400 else 0.09)
    mask = norm >= thresh
    t = _np.where(mask, (norm - thresh) / max(1.0 - thresh, 1e-6), 0.0)
    edge_feather = _np.clip((norm - thresh) / 0.12, 0.0, 1.0)

    lut, _ = get_sphere_theme_lut(theme_name, max_alpha=240)
    lut_idx = _np.clip((40 + (t ** 0.85) * 215.0).astype(int), 0, 255)
    mapped = lut[lut_idx]

    rgba[..., 0] = _np.where(mask, mapped[..., 0], 0).astype(_np.uint8)
    rgba[..., 1] = _np.where(mask, mapped[..., 1], 0).astype(_np.uint8)
    rgba[..., 2] = _np.where(mask, mapped[..., 2], 0).astype(_np.uint8)
    alpha = _np.where(mask, _np.clip(235.0 * edge_feather * (0.25 + 0.75 * (t ** 0.9)), 0, 240), 0.0)
    rgba[..., 3] = alpha.astype(_np.uint8)

    item = pg.ImageItem(rgba)
    try:
        item.setOpts(smooth=True)
    except Exception:
        pass
    item.setRect(QtCore.QRectF(xmin, ymin, xmax - xmin, ymax - ymin))
    return item

def build_curved_pairs(pairs, pts, p_to_idx, lift=0.14, steps=10):
    if not pairs:
        return np.empty((0, 2), dtype=float)
    t = np.linspace(0.0, 1.0, steps)
    arch = lift * np.sin(np.pi * t)
    segs = []
    for p, q in pairs:
        p0, p1 = pts[p_to_idx[p]], pts[p_to_idx[q]]
        vec = p1 - p0
        perp = np.array([-vec[1], vec[0]])
        norm = np.hypot(perp[0], perp[1])
        if norm > 1e-9:
            perp = perp / norm
        curve = p0[None, :] + t[:, None] * vec[None, :] + (arch * norm)[:, None] * perp[None, :]
        p_pairs = np.empty(((steps - 1) * 2, 2), dtype=float)
        p_pairs[0::2] = curve[:-1]
        p_pairs[1::2] = curve[1:]
        segs.append(p_pairs)
    return np.vstack(segs)

class MegaPrime(int):
    def __new__(cls, proxy_val, digits, ln_val, head_str, tail_str, expr_str=None):
        obj = super().__new__(cls, proxy_val)
        obj.exact_digits = int(digits)
        obj.exact_ln = float(ln_val)
        obj.head_str = str(head_str)
        obj.tail_str = str(tail_str)
        obj.expr_str = expr_str
        return obj

    def __reduce__(self):
        return (MegaPrime, (int(self), self.exact_digits, self.exact_ln, self.head_str, self.tail_str, self.expr_str))

def _make_megaprime_from_digits(d_str, expr_str=None):
    digs = len(d_str)
    head = d_str[:16]
    tail = d_str[-16:]
    lead_float = float(head) / (10.0 ** (len(head) - 1))
    ln_val = (digs - 1) * 2.302585092994046 + _safe_math.log(max(lead_float, 1.0))
    last_d = int(d_str[-1])
    mod3 = sum(int(ch) for ch in d_str) % 3
    mod30 = (10 * ((mod3 - (last_d % 3)) % 3) + last_d) % 30
    proxy = (min(digs, 2_000_000_000) * 1_000_000 + int(d_str[:6])) * 30 + mod30
    return MegaPrime(proxy, digs, ln_val, head, tail, expr_str=expr_str)

def _make_megaprime_from_expr(k, b, exp, sign_c, expr_str):
    ln_val = _safe_math.log(max(float(k), 1.0)) + float(exp) * _safe_math.log(max(float(b), 2.0))
    digs = int(ln_val / 2.302585092994046) + 1
    mod30 = (k * pow(b, exp, 30) + sign_c) % 30
    log10_val = ln_val / 2.302585092994046
    frac = log10_val - int(log10_val)
    head = str(int((10.0 ** frac) * (10 ** 14)))[:15]
    tail_mod = (k * pow(b, exp, 10**12) + sign_c) % (10**12)
    tail = f"{tail_mod:012d}"
    proxy = (min(digs, 2_000_000_000) * 1_000_000 + int(head[:6])) * 30 + mod30
    return MegaPrime(proxy, digs, ln_val, head, tail, expr_str=expr_str)

def _make_megaprime_from_concat(prefix_a, d_shift, mersenne_q, expr_str):
    a_int = int(prefix_a)
    d_int = int(d_shift)
    q_int = int(mersenne_q)
    a_str = str(a_int)
    digs = len(a_str) + d_int
    log10_2 = 0.3010299956639812
    frac_term = 10.0 ** (q_int * log10_2 - float(d_int))
    log10_n = float(d_int) + _safe_math.log10(max(float(a_int) + frac_term, 1.0))
    ln_val = log10_n * 2.302585092994046
    mod30 = (a_int * pow(10, d_int, 30) + pow(2, q_int, 30) - 1) % 30
    head = (a_str + "0000000000000000")[:16]
    tail_mod = (pow(2, q_int, 10**12) - 1) % (10**12)
    tail = f"{tail_mod:012d}"
    proxy = (min(digs, 2_000_000_000) * 1_000_000 + int(head[:6])) * 30 + mod30
    return MegaPrime(proxy, digs, ln_val, head, tail, expr_str=expr_str)

def compute_zeta_circle_coords(ln_p, n_zeros=25):
    k = max(1, min(int(n_zeros), len(ZETA_ZEROS)))
    zeros = ZETA_ZEROS[:k]
    zeta_osc = -np.sum(np.cos(np.outer(ln_p, zeros)) / np.sqrt(0.25 + zeros**2), axis=1)
    R = 0.55 + zeta_osc * 0.40
    phi = (zeros[0] * ln_p) % (2.0 * np.pi)
    return R, phi, np.column_stack([R * np.cos(phi), R * np.sin(phi)])

def analyze_primes(primes, source_map=None, n_zeros=25):
    pset = set(primes)
    source_map = source_map or {}
    adj, edges_by_type, seen = defaultdict(list), defaultdict(list), set()

    for x in primes:
        checks = [
            ("Twin Couple (dp=2)", x + 2, "q=p+2"), ("Twin Couple (dp=2)", x - 2, "q=p-2"),
            ("Cousin Couple (dp=4)", x + 4, "q=p+4"), ("Cousin Couple (dp=4)", x - 4, "q=p-4"),
            ("Sexy Couple (dp=6)", x + 6, "q=p+6"), ("Sexy Couple (dp=6)", x - 6, "q=p-6"),
            ("Gap-8 Couple (dp=8)", x + 8, "q=p+8"), ("Gap-8 Couple (dp=8)", x - 8, "q=p-8"),
            ("Affine Eq (2p+-1)", 2 * x + 1, "q=2p+1"), ("Affine Eq (2p+-1)", 2 * x - 1, "q=2p-1"),
        ]
        if (x - 1) % 2 == 0:
            checks.append(("Affine Eq (2p+-1)", (x - 1) // 2, "q=(p-1)/2"))
        if (x + 1) % 2 == 0:
            checks.append(("Affine Eq (2p+-1)", (x + 1) // 2, "q=(p+1)/2"))
        for lbl, y, eq in checks:
            if y in pset:
                adj[x].append((lbl, y, eq))
                key = (min(x, y), max(x, y), lbl)
                if key not in seen:
                    seen.add(key)
                    edges_by_type[lbl].append((min(x, y), max(x, y)))

    visited, comp_map = set(), {}
    for p in primes:
        if p not in visited:
            comp, q = [], deque([p])
            visited.add(p)
            while q:
                u = q.popleft()
                comp.append(u)
                for _, w, _ in adj[u]:
                    if w not in visited:
                        visited.add(w)
                        q.append(w)
            comp = sorted(comp)
            for m in comp:
                comp_map[m] = comp

    labels = []
    for p in primes:
        c = comp_map[p]
        elbls = {l for l, _, _ in adj[p]}
        if "Affine Eq (2p+-1)" in elbls:
            labels.append("2p+-1 Equation Bridge")
        elif len(c) >= 4:
            labels.append("Constellation (k>=4)")
        elif len(c) == 3:
            labels.append("Triplet Tuple (k=3)")
        elif len(c) == 2:
            labels.append(next(iter(elbls)))
        else:
            labels.append("Isolated Prime (k=1)")

    n = len(primes)
    ln_p = np.array([big_log(p) for p in primes])
    R, phi, pts_circle = compute_zeta_circle_coords(ln_p, n_zeros=n_zeros)
    lat = np.arcsin(np.clip(((ZETA_ZEROS[1] * ln_p) % (2.0 * np.pi)) / np.pi - 1.0, -0.995, 0.995))

    ranks = np.linspace(0.08, 1.0, n)
    mod30_ang = np.array([(2.0 * np.pi * (p % 30)) / 30.0 for p in primes])
    pts_mod30 = np.column_stack([ranks * np.cos(mod30_ang), ranks * np.sin(mod30_ang)])

    idx_seq = np.arange(1, n + 1, dtype=float)
    r_sacks = np.sqrt(idx_seq / max(n, 1))
    th_sacks = 2.0 * np.pi * np.sqrt(idx_seq)
    pts_sacks = np.column_stack([r_sacks * np.cos(th_sacks), r_sacks * np.sin(th_sacks)])
    pts_inner_spiral = pts_sacks * 0.50

    golden_angle = 2.0 * np.pi * (2.0 - ((1.0 + math.sqrt(5.0)) / 2.0))
    th_vogel = idx_seq * golden_angle
    pts_vogel = np.column_stack([r_sacks * np.cos(th_vogel), r_sacks * np.sin(th_vogel)])

    lon_deg = ((np.degrees(phi) + 180.0) % 360.0) - 180.0
    lat_deg = np.degrees(lat)
    pts_map = np.column_stack([lon_deg, lat_deg])

    k_modes = max(2, min(int(n_zeros), len(ZETA_ZEROS)))
    z_m = ZETA_ZEROS[:k_modes]
    w_m = 1.0 / np.sqrt(0.25 + z_m**2)
    ws_x = np.sum(np.cos(np.outer(ln_p, z_m)) * w_m, axis=1)
    ws_y = np.sum(np.sin(np.outer(ln_p, z_m)) * w_m, axis=1)
    ws_scale = max(_safe_float(np.max(np.hypot(ws_x, ws_y))), 1e-6)
    pts_worldsheet = np.column_stack([ws_x / ws_scale, ws_y / ws_scale])

    coulomb_tension = np.zeros(n, dtype=float)
    norm_spacings = []
    for i in range(n):
        v = 0.0
        for j in range(max(0, i - 6), min(n, i + 7)):
            if i != j:
                d_ln = abs(ln_p[i] - ln_p[j])
                if d_ln > 1e-12:
                    v += -_safe_log(min(d_ln, 1.0))
        coulomb_tension[i] = v
        if i + 1 < n and ln_p[i] > 0:
            dp = primes[i + 1] - primes[i]
            if dp <= 200:
                norm_spacings.append(dp / ln_p[i])

    gue_mean_s = _safe_float(np.mean(norm_spacings)) if norm_spacings else 0.0
    gue_var_s = _safe_float(np.var(norm_spacings)) if norm_spacings else 0.0
    repulsion_ratio = _safe_float(np.mean(np.array(norm_spacings) < 0.25)) if norm_spacings else 0.0

    mod30_counts = Counter(p % 30 for p in primes)
    gap_counts = Counter(primes[i + 1] - primes[i] for i in range(n - 1) if (primes[i + 1] - primes[i]) <= 30)

    coprime30 = [r for r in (1, 7, 11, 13, 17, 19, 23, 29) if mod30_counts[r] > 0]
    tot30 = sum(mod30_counts[r] for r in coprime30)
    mod30_entropy = -sum((mod30_counts[r]/tot30) * _safe_log2(mod30_counts[r]/tot30) for r in coprime30) if tot30 > 0 else 0.0
    cheb_3 = sum(1 for p in primes if p > 2 and p % 4 == 3)
    cheb_1 = sum(1 for p in primes if p > 2 and p % 4 == 1)

    return {
        "primes": primes,
        "p_to_idx": {p: i for i, p in enumerate(primes)},
        "source_map": source_map,
        "ln_p": ln_p,
        "views": {
            "Riemann-Zeta Prime Circle": pts_circle,
            "String Worldsheet (X, tau)": pts_worldsheet,
            "Mod-30 Wheel Circle": pts_mod30,
            "Sacks Quadratic Spiral": pts_sacks,
            "Golden-Angle Phyllotaxis (Vogel Spiral)": pts_vogel,
                    "Discrete Spectral Lines": np.column_stack([
            2.0 * ((ln_p - _safe_float(np.min(ln_p))) / max(_safe_float(np.max(ln_p) - np.min(ln_p)), 1e-6)) - 1.0,
            np.clip((R - 0.35) * 1.45, -0.95, 0.95)
        ]),
        "Inner Core Spiral": pts_inner_spiral,
            "Zeta Longitude / Latitude Map": pts_map,
        },
        "mod30_entropy": mod30_entropy,
        "chebyshev_bias": cheb_3 - cheb_1,
        "R": R,
        "phi": phi,
        "lat_deg": lat_deg,
        "lon_deg": lon_deg,
        "coulomb_tension": coulomb_tension,
        "gue_stats": (gue_mean_s, gue_var_s, repulsion_ratio),
        "adj": adj,
        "edges_by_type": edges_by_type,
        "comp_map": comp_map,
        "labels": labels,
        "mod30_counts": mod30_counts,
        "gap_counts": gap_counts,
    }

def _classify_algebraic_form(p):
    if p <= 5 or p.bit_length() > 4096:
        return None
    for sign_lbl, val in (("+", p - 1), ("-", p + 1)):
        if val > 0 and (val & (val - 1)) == 0:
            n = val.bit_length() - 1
            return f"Mersenne/Fermat Form: 2^{n} {sign_lbl} 1"
        tz = (val & -val).bit_length() - 1
        if tz >= 3:
            k = val >> tz
            if k < (1 << tz):
                return f"Proth Form: {k} * 2^{tz} {sign_lbl} 1"
            if k == tz:
                return f"Cullen/Woodall Form: {tz} * 2^{tz} {sign_lbl} 1"
    disc = 4 * p - 163
    if disc >= 0:
        r = math.isqrt(disc)
        if r * r == disc and (r - 1) % 2 == 0:
            n = (r - 1) // 2
            return f"Euler Quadratic Form: {n}^2 + {n} + 41"
    return None

_az_combo_hook = True

_orig_combo_init = QtWidgets.QComboBox.__init__

_orig_combo_addItem = QtWidgets.QComboBox.addItem

_orig_combo_addItems = QtWidgets.QComboBox.addItems

_orig_combo_insertItem = QtWidgets.QComboBox.insertItem

_orig_combo_insertItems = QtWidgets.QComboBox.insertItems

_orig_combo_showPopup = QtWidgets.QComboBox.showPopup

def _az_sort_key(text):
    s = str(text or "").strip()
    if s.lower().startswith("all"):
        return (0, "")
    cleaned = re.sub(r"^[^A-Za-z]+", "", s).lower()
    return (1, cleaned if cleaned else s.lower())

def _az_rebuild_combo(cb):
    if cb.count() <= 1:
        return
    cur = cb.currentText()
    entries = [(cb.itemText(i), cb.itemData(i)) for i in range(cb.count())]
    sorted_entries = sorted(entries, key=lambda pair: _az_sort_key(pair[0]))
    if [e[0] for e in entries] != [e[0] for e in sorted_entries]:
        cb.blockSignals(True)
        cb.clear()
        for txt, udata in sorted_entries:
            _orig_combo_addItem(cb, txt, udata)
        idx = cb.findText(cur)
        if idx >= 0:
            cb.setCurrentIndex(idx)
        cb.blockSignals(False)

def _az_init(cb, *args, **kwargs):
    _orig_combo_init(cb, *args, **kwargs)
    _az_rebuild_combo(cb)

def _az_addItem(cb, *args, **kwargs):
    _orig_combo_addItem(cb, *args, **kwargs)
    _az_rebuild_combo(cb)

def _az_addItems(cb, items):
    _orig_combo_addItems(cb, items)
    _az_rebuild_combo(cb)

def _az_insertItem(cb, *args, **kwargs):
    _orig_combo_insertItem(cb, *args, **kwargs)
    _az_rebuild_combo(cb)

def _az_insertItems(cb, index, items):
    _orig_combo_insertItems(cb, index, items)
    _az_rebuild_combo(cb)

def _az_showPopup(cb):
    _az_rebuild_combo(cb)
    _orig_combo_showPopup(cb)

QtWidgets.QComboBox.__init__ = _az_init

QtWidgets.QComboBox.addItem = _az_addItem

QtWidgets.QComboBox.addItems = _az_addItems

QtWidgets.QComboBox.insertItem = _az_insertItem

QtWidgets.QComboBox.insertItems = _az_insertItems

QtWidgets.QComboBox.showPopup = _az_showPopup

def get_first_1000_primes():
    limit = 8000
    sieve = bytearray(b"\x01") * (limit + 1)
    sieve[0:2] = b"\x00\x00"
    for i in range(2, int(limit ** 0.5) + 1):
        if sieve[i]:
            sieve[i * i : limit + 1 : i] = b"\x00" * (((limit - i * i) // i) + 1)
    return [i for i, v in enumerate(sieve) if v][:1000]

import os

DB_PATH = os.path.join(BASE_DIR, "prime_vault.db")

def init_prime_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("CREATE TABLE IF NOT EXISTS saved_primes (p_str TEXT PRIMARY KEY, source TEXT)")
    conn.commit()
    conn.close()

def _collect_primehunt_data_files(root_dir=BASE_DIR):
    import os
    paths = []
    if not os.path.isdir(root_dir):
        return paths
    skip_dirs = {"__pycache__", ".git", ".venv", "venv", "env", "node_modules", ".idea", ".vscode"}
    skip_names = {"prime_workbench.py", "discovered_patterns.csv"}
    data_exts = {".txt", ".csv", ".tsv", ".dat", ".lst", ".primes", ".out", ".json", ".db", ".sqlite", ".sqlite3"}
    main_db = os.path.abspath(DB_PATH) if "DB_PATH" in globals() else ""

    for dirpath, dirnames, filenames in os.walk(root_dir):
        dirnames[:] = [d for d in dirnames if d not in skip_dirs and not d.startswith(".")]
        for fn in filenames:
            low = fn.lower()
            if low in skip_names or low.endswith((".py", ".pyc", ".bak", ".tmp", ".exe", ".dll", ".png", ".jpg", ".pdf", ".log")):
                continue
            ext = os.path.splitext(low)[1]
            if ext not in data_exts:
                continue
            full_p = os.path.join(dirpath, fn)
            if main_db and os.path.abspath(full_p) == main_db:
                continue
            try:
                if os.path.getsize(full_p) > 0:
                    paths.append(full_p)
            except Exception:
                pass
    paths.sort()
    return paths

def load_primes_from_db():
    init_prime_db()
    conn = sqlite3.connect(DB_PATH)
    cur = conn.execute("SELECT p_str, source FROM saved_primes")
    out_p, out_s = [], {}
    for p_str, src in cur.fetchall():
        try:
            s_clean = str(p_str).strip()
            if len(s_clean) > 3000 and s_clean.isdigit():
                val = _make_megaprime_from_digits(s_clean)
            else:
                val = int(s_clean)
            out_p.append(val)
            out_s[val] = [s.strip() for s in src.split(",") if s.strip()] or ["Saved DB"]
        except Exception:
            pass
    conn.close()
    return sorted(set(out_p)), out_s

def save_primes_to_db(primes_list, source_map):
    if not primes_list:
        return
    init_prime_db()
    conn = sqlite3.connect(DB_PATH)
    rows = [(str(p), ", ".join(source_map.get(p, ["Saved DB"]))) for p in primes_list]
    conn.executemany("INSERT OR REPLACE INTO saved_primes (p_str, source) VALUES (?, ?)", [_db_safe_row(_r) for _r in [(str(_r[0]) if isinstance(_r[0], int) and _r[0].bit_length() > 62 else _r[0],) + tuple(_r[1:]) for _r in rows]])
    conn.commit()
    conn.close()

def clear_prime_db():
    init_prime_db()
    conn = sqlite3.connect(DB_PATH)
    conn.execute("DELETE FROM saved_primes")
    conn.commit()
    conn.close()

def get_first_10000_primes():
    limit = 105000
    sieve = bytearray(b"\x01") * (limit + 1)
    sieve[0:2] = b"\x00\x00"
    for p in range(2, int(limit ** 0.5) + 1):
        if sieve[p]:
            sieve[p * p : limit + 1 : p] = b"\x00" * (((limit - p * p) // p) + 1)
    primes = [i for i in range(2, limit + 1) if sieve[i]]
    return primes

_HL_SMALL_PRIMES = [
    q for q in range(2, 2000)
    if all(q % d != 0 for d in range(2, int(q ** 0.5) + 1))
]

def compute_hardy_littlewood_singular_series(comp):
    if not comp:
        return 0.0, 0.0, [], None
    raw_pts = sorted(set(int(x) for x in comp))
    if len(raw_pts) == 1:
        ln_single = max(_safe_log(max(_safe_float(raw_pts[0]), 3.0)), 1.0)
        dens_single = 1.0 / ln_single
        meta_single = {
            "s_str": "1.000000",
            "d_str": f"{dens_single:.4e}",
            "d_pct_str": f"{dens_single * 100.0:.4f}%",
            "k_eff": 1,
            "note": None,
        }
        return 1.0, dens_single, [0], meta_single

    trimmed_notes = []
    pts = list(raw_pts)
    if 2 in pts and len(pts) > 1:
        pts = [x for x in pts if x > 2]
        trimmed_notes.append("excluded even prime p=2")

    # Iteratively prune the smallest prime member causing any modular obstruction nu_q(H) >= q
    for _ in range(32):
        if len(pts) <= 1:
            break
        base = pts[0]
        offsets = [x - base for x in pts]
        bad_q = None
        for q in _HL_SMALL_PRIMES:
            if q > len(pts):
                break
            if len({h % q for h in offsets}) >= q:
                bad_q = q
                break
        if bad_q is None:
            break
        if bad_q in pts:
            pts.remove(bad_q)
            trimmed_notes.append(f"excluded small prime p={bad_q}")
        else:
            pts.pop(0)
            trimmed_notes.append(f"pruned mod-{bad_q} obstruction")

    k = len(pts)
    if k <= 1:
        mean_p = _safe_float(pts[0]) if pts else _safe_float(raw_pts[0])
        ln_p = max(_safe_log(max(mean_p, 3.0)), 1.0)
        note = "; ".join(trimmed_notes) if trimmed_notes else None
        return 1.0, 1.0 / ln_p, [0], note

    base = pts[0]
    offsets = [x - base for x in pts]
    log_singular = 0.0
    for q in _HL_SMALL_PRIMES:
        nu_q = len({h % q for h in offsets})
        if nu_q >= q:
            return 0.0, 0.0, offsets, f"mod-{q} obstruction"
        num = 1.0 - (_safe_float(nu_q) / _safe_float(q))
        den = 1.0 - (1.0 / _safe_float(q))
        if num > 0.0 and den > 0.0:
            log_singular += _safe_log(num) - k * _safe_log(den)

    def _fmt_log_sci(ln_val):
        log10_v = ln_val / _safe_log(10.0)
        if -300.0 <= log10_v <= 300.0:
            return f"{math.exp(ln_val):.4e}"
        exp_i = int(math.floor(log10_v))
        mant = 10.0 ** (log10_v - exp_i)
        return f"{mant:.3f}e{exp_i:+d}"

    singular_val = math.exp(max(-700.0, min(700.0, log_singular)))
    mean_p = sum(pts) / _safe_float(k)
    ln_p = max(_safe_log(max(_safe_float(mean_p), 3.0)), 1.0)
    log_density = log_singular - k * _safe_log(ln_p)
    expected_density = math.exp(max(-700.0, min(700.0, log_density)))
    s_str = _fmt_log_sci(log_singular) if abs(log_singular) > 12.0 else f"{singular_val:.6f}"
    d_str = _fmt_log_sci(log_density)
    pct_log10 = (log_density + _safe_log(100.0)) / _safe_log(10.0)
    if pct_log10 >= -4.0:
        d_pct_str = f"{math.exp(log_density) * 100.0:.6f}%"
    else:
        pe = int(math.floor(pct_log10))
        pm = 10.0 ** (pct_log10 - pe)
        d_pct_str = f"{pm:.3f}e{pe:+d}%"
    meta_dict = {
        "s_str": s_str,
        "d_str": d_str,
        "d_pct_str": d_pct_str,
        "k_eff": k,
        "note": f"pure odd sub-constellation k_odd={k} ({', '.join(trimmed_notes)})" if trimmed_notes else None,
    }
    return _safe_float(singular_val), _safe_float(expected_density), offsets, meta_dict

CLASS_FILTER_DESCRIPTIONS = {
    "Titanic Prime (>=1000d)": (
        "TITANIC PRIMES (>= 1,000 DECIMAL DIGITS)",
        "A prime number with at least 1,000 decimal digits (coined by Samuel Yates, 1983). "
        "At this magnitude, logarithmic density 1/ln(p) drops below 4.34e-4, requiring FFT-accelerated modular arithmetic and ECPP certification."
    ),
    "Mersenne Prime (2^p-1)": (
        "MERSENNE PRIMES (M_p = 2^p - 1)",
        "A prime of the form M_p = 2^p - 1 where the exponent p is itself prime. "
        "Mersenne primes correspond to even perfect numbers via Euclid-Euler's theorem and serve as extremal anchors for critical-boundary resonance."
    ),
    "Proth / Fermat / Cullen": (
        "PROTH, FERMAT & CULLEN PRIMES",
        "  * Proth Prime: p = k * 2^n + 1 with odd k < 2^n (certifiable via Proth's theorem).\n"
        "  * Fermat Prime: F_n = 2^(2^n) + 1 (known primes: 3, 5, 17, 257, 65537).\n"
        "  * Cullen Prime: C_n = n * 2^n + 1."
    ),
    "Woodall / Pierpont Prime": (
        "WOODALL & PIERPONT PRIMES",
        "  * Woodall Prime: W_n = n * 2^n - 1 (Riesel-type counterpart to Cullen primes).\n"
        "  * Pierpont Prime: p = 2^u * 3^v + 1 (3-smooth p - 1 structure enabling regular polygon constructions)."
    ),
    "Wagstaff / Carol / Kynea Prime": (
        "WAGSTAFF, CAROL & KYNEA PRIMES",
        "  * Wagstaff Prime: p = (2^q + 1) / 3 for odd prime q.\n"
        "  * Carol Prime: (2^n - 1)^2 - 2 = 4^n - 2^(n+1) - 1.\n"
        "  * Kynea Prime: (2^n + 1)^2 - 2 = 4^n + 2^(n+1) - 1."
    ),
    "Sophie Germain / Safe": (
        "SOPHIE GERMAIN & SAFE PRIMES",
        "  * Sophie Germain Prime: A prime p such that 2p + 1 is also prime.\n"
        "  * Safe Prime: A prime q = 2p + 1 where p is a Sophie Germain prime, giving (Z/qZ)* a maximal cyclic subgroup of prime order p."
    ),
    "Fibonacci / Lucas / Pell Prime": (
        "FIBONACCI, LUCAS & PELL PRIMES",
        "Primes occurring within fundamental second-order linear recurrence sequences: "
        "Fibonacci (F_n = F_{n-1} + F_{n-2}), Lucas (L_n = L_{n-1} + L_{n-2}), and Pell (P_n = 2*P_{n-1} + P_{n-2})."
    ),
    "Palindromic/Emirp Prime": (
        "PALINDROMIC & EMIRP PRIMES",
        "  * Palindromic Prime: A prime whose base-10 digits read identically forward and backward (e.g., 2, 3, 5, 7, 11, 101, 131, 151).\n"
        "  * Emirp ('prime' spelled backward): A non-palindromic prime whose decimal reversal is also a distinct prime (e.g., 13 <-> 31, 17 <-> 71)."
    ),
    "Balanced / Interprime (GUE Midpoint)": (
        "BALANCED / INTERPRIME (GUE MIDPOINT) PRIMES",
        "A balanced prime p_n sits at the exact arithmetic midpoint of its immediate predecessor and successor primes: "
        "p_n = (p_{n-1} + p_{n+1}) / 2 (discrete Laplacian = 0). In GUE spectral statistics, opposing level-repulsion forces from below and above cancel identically."
    ),
    "Chen / Ramanujan Prime": (
        "CHEN & RAMANUJAN PRIMES",
        "  * Chen Prime: A prime p where p + 2 is either prime (twin prime) or a semiprime p_1 * p_2 (Chen's Theorem, 1966).\n"
        "  * Ramanujan Prime (R_n): The smallest integer such that pi(x) - pi(x/2) >= n for all x >= R_n (2, 11, 17, 29, 41, ...)."
    ),
}

CLASS_FILTER_DESCRIPTIONS.update({
    "Wieferich / Wilson / Wolstenholme": (
        "WIEFERICH, WILSON & WOLSTENHOLME PRIMES",
        "  * Wieferich Prime: 2^(p-1) = 1 (mod p^2) (only 1093 and 3511 known).\n"
        "  * Wilson Prime: (p-1)! = -1 (mod p^2) (only 5, 13, and 563 known).\n"
        "  * Wolstenholme Prime: Binomial coefficient C(2p-1, p-1) = 1 (mod p^4) (16843 and 2124679)."
    ),
    "Quadruplet / Quintuplet+": (
        "PRIME QUADRUPLETS & QUINTUPLETS+ (k >= 4 DENSE CONSTELLATIONS)",
        "Maximally dense admissible prime constellations such as Prime Quadruplets (p, p+2, p+6, p+8) and Quintuplets (p, p+2, p+6, p+8, p+12), "
        "governed by high Hardy-Littlewood singular series constants S(H) > 4."
    ),
    "Triplet / Twin Cluster": (
        "TWIN PRIMES (dp = 2) & PRIME TRIPLETS (k = 3)",
        "  * Twin Primes: Pairs (p, p+2) separated by the minimal odd prime gap dp = 2.\n"
        "  * Prime Triplets: Admissible 3-prime constellations (p, p+2, p+6) or (p, p+4, p+6) avoiding mod-3 divisibility."
    ),
    "Cousin / Sexy Cluster": (
        "COUSIN PRIMES (dp = 4) & SEXY PRIMES (dp = 6)",
        "  * Cousin Primes: Pairs (p, p+4) separated by gap 4.\n"
        "  * Sexy Primes: Pairs (p, p+6) separated by gap 6, locking modular residues mod 6."
    ),
    "Cunningham 2p+-1 Bridge": (
        "CUNNINGHAM CHAINS & AFFINE 2p +- 1 BRIDGES",
        "Multiplicative prime chains linked via q = 2p + 1 (first kind, iterated Sophie Germain steps) or q = 2p - 1 (second kind), "
        "forming exponential-scale algebraic bridges across the sphere."
    ),
    "D-Brane / GUE Shell Bridge": (
        "D-BRANE / GUE COHERENCE SHELL BRIDGES (R >= 0.72)",
        "Primes pinned onto high-amplitude Riemann-zero coherence shells (R(p) >= 0.72), where non-trivial zeta zeros interfere constructively."
    ),
    "137-Anchored Frontier": (
        "137-ANCHORED FINE-STRUCTURE FRONTIER",
        "Primes and candidates anchored to p_33 = 137 = floor(alpha^-1) (CODATA inverse fine-structure constant alpha^-1 ~ 137.035999177), "
        "including 137 || s || M_q concatenations, Dirac discriminants P(Z) = 137^2 - Z^2, and critical-boundary resonances."
    ),
    "Entangled / Connected Cluster (k>=4)": (
        "ENTANGLED / CONNECTED PRIME CLUSTERS (k >= 4)",
        "Multi-hop connected webs of k >= 4 primes linked simultaneously by admissible Hardy-Littlewood tuple gaps (dp = 2, 4, 6) "
        "and algebraic Cunningham bridges (2p +- 1), forming standing-wave resonance nodes on the sphere."
    ),
    "Percolation Web (k>=10)": (
        "GLOBAL PERCOLATION WEB (k >= 10)",
        "Giant connected prime components of order k >= 10 spanning wide logarithmic scales via chained gap and 2p +- 1 bridges."
    ),
    "Isolated Prime": (
        "ISOLATED PRIMES (k = 1 UNBRIDGED NODES)",
        "Primes with zero active gap-couple (dp = 2, 4, 6, 8) or affine (2p +- 1) bridge neighbors in the currently loaded dataset, "
        "behaving as uncoupled single-node states under GUE level repulsion."
    ),
})


from .prp_scanner import is_probable_prime, _ultra_fast_isprime
