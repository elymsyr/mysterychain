"""Review sheets for the v8 concepts: front + exploded back views, two sections, and a plan overlay vs v7.6.
Usage: python render_v8.py   -> out/v8_sheet_A.png, out/v8_sheet_B.png, out/v8_plan.png"""
import runpy
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from build123d import Plane, section
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
from matplotlib.collections import PolyCollection

HERE = Path(__file__).parent
OUT = HERE / "out"
V7 = dict(R=21.1, lug_hw=13.48, top=44.7, H=13.74)
SEC_COL = {"front_housing": (0.55, 0.70, 0.86), "back_cover": (0.33, 0.40, 0.47)}
NAMES = {"A": "A · kablo cebi (duvar 1.2)", "B": "B · kartlar duvarda (duvar 0.8)"}


def load(v):
    sys.argv = ["x", v]
    g = runpy.run_path(str(HERE / "case_v8.py"), run_name="lib")
    parts = {"front_housing": g["make_front_housing"](), "back_cover": g["make_back_cover"](),
             "spacer_arc": g["make_spacer"](), **g["electronics"]()}
    return g, parts


def tris(shape, tol=0.08):
    v, t = shape.tessellate(tol, 0.3)
    v = np.array([(p.X, p.Y, p.Z) for p in v])
    return v[np.array(t)] if len(t) else np.zeros((0, 3, 3))


def shade(tri, rgb, light=(0.4, -0.5, 0.9)):
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    k = 0.35 + 0.65 * np.clip(np.abs(n @ (np.array(light) / np.linalg.norm(light))), 0, 1)
    return np.clip(np.array(rgb[:3])[None] * k[:, None], 0, 1)


def view3d(ax, items, elev, azim, title, px=900):
    """Orthographic z-buffer render (matplotlib's 3D painter sort shows inner pockets through skins)."""
    e, a = np.radians(elev), np.radians(azim)
    d = np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)])     # toward the viewer
    right = np.array([-np.sin(a), np.cos(a), 0.0])
    up = np.cross(d, right)
    tri = np.vstack([t for t, _, _ in items if len(t)])
    col = np.vstack([shade(t, rgb) for t, rgb, _ in items if len(t)])
    sx, sy, dep = tri @ right, tri @ up, tri @ d
    lo, hi = np.array([sx.min(), sy.min()]), np.array([sx.max(), sy.max()])
    k = (px - 20) / (hi - lo).max()
    X, Y = (sx - lo[0]) * k + 10, (sy - lo[1]) * k + 10
    w, h = int(X.max()) + 11, int(Y.max()) + 11
    img, zb = np.ones((h, w, 3)), np.full((h, w), -np.inf)
    for i in range(len(tri)):
        x, y, zz = X[i], Y[i], dep[i]
        x0, x1, y0, y1 = int(x.min()), int(np.ceil(x.max())), int(y.min()), int(np.ceil(y.max()))
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        den = (y[1] - y[2]) * (x[0] - x[2]) + (x[2] - x[1]) * (y[0] - y[2])
        if abs(den) < 1e-9:
            continue
        l0 = ((y[1] - y[2]) * (gx - x[2]) + (x[2] - x[1]) * (gy - y[2])) / den
        l1 = ((y[2] - y[0]) * (gx - x[2]) + (x[0] - x[2]) * (gy - y[2])) / den
        l2 = 1 - l0 - l1
        m = (l0 >= -1e-6) & (l1 >= -1e-6) & (l2 >= -1e-6)
        zv = l0 * zz[0] + l1 * zz[1] + l2 * zz[2]
        sub = zb[y0:y1 + 1, x0:x1 + 1]
        m &= zv[:sub.shape[0], :sub.shape[1]] > sub
        sub[m] = zv[m]
        img[y0:y1 + 1, x0:x1 + 1][m] = col[i]
    ax.imshow(img[::-1]); ax.set_axis_off(); ax.set_title(title, fontsize=10)


def sec2d(ax, parts, colors, plane, axes, title, xlim, guide):
    for name, shp in parts.items():
        try:
            s = section(shp, plane)
        except Exception:
            continue
        polys = []
        for f in s.faces():
            v, t = f.tessellate(0.03)
            if not t:
                continue
            p = np.array([(q.X, q.Y, q.Z) for q in v])[:, axes]
            polys += [p[list(tt)] for tt in t]
        if polys:
            c = SEC_COL.get(name, colors[name][:3])
            ax.add_collection(PolyCollection(polys, facecolors=c, edgecolors=c, linewidths=0.2))
    guide(ax)
    ax.set_aspect("equal"); ax.set_xlim(*xlim); ax.set_ylim(-1.5, 15.5); ax.grid(alpha=0.25)
    ax.set_title(title, fontsize=10)


def sheet(v):
    g, parts = load(v)
    col = g["COLORS"]
    fig = plt.figure(figsize=(18, 11.5), dpi=110)
    gs = fig.add_gridspec(2, 6, height_ratios=[1.15, 1])
    H, R, cy = g["H"], g["R_OUT"], g["CY"]
    L, lug = g["LUG_TOP"] - g["Y_BOTTOM"], 2 * g["LUG_HW"]
    fig.suptitle(f"{NAMES[v]}  —  Ø{2 * R:.2f} × {H:.2f} kalınlık × {L:.2f} boy, kulp {lug:.2f}   "
                 f"(v7.6: Ø42.20 × 13.74 × 65.80, kulp 26.96)", fontsize=13)
    hous = (0.62, 0.75, 0.88)
    ax = fig.add_subplot(gs[0, 0:2])
    view3d(ax, [(tris(parts["front_housing"]), hous, 1), (tris(parts["lcd_glass"]), (0.05, 0.05, 0.08), 1)],
           30, -60, "Ön (ekran tarafı)")
    ax = fig.add_subplot(gs[0, 2:4])
    view3d(ax, [(tris(shp), hous if n == "front_housing" else col[n], 1) for n, shp in parts.items()
                if n not in ("back_cover", "lcd_glass")], -38, -60, "Arkadan, kapak yok: XIAO, USB-C, pil, motor")
    ax = fig.add_subplot(gs[0, 4:6])
    view3d(ax, [(tris(parts["back_cover"]), (0.45, 0.52, 0.58), 1), (tris(parts["battery_402030"]), col["battery_402030"], 1)],
           42, -60, "Arka kapak iç yüzü: pil cebi, sıkıştırma çemberi, kancalar")
    # 3 section x = 0 (Y-Z): stack, battery, motor, keyring, USB
    ax = fig.add_subplot(gs[1, 0:3])
    yb = g["Y_BOTTOM"]

    def g_yz(ax):
        ax.plot([-V7["R"], V7["top"], V7["top"], -V7["R"], -V7["R"]], [0, 0, V7["H"], V7["H"], 0], "--", c="gray",
                lw=1, label="v7.6 dış sınır")
        if v == "A":
            ax.annotate("kablo cebi: 12.35×6.5 başlık\nUSB yüzüne kadar girer", xy=(yb + 0.5, g["Z_USB"]),
                        xytext=(yb - 0.5, -1.2), fontsize=8, arrowprops=dict(arrowstyle="->"))
        ax.legend(loc="upper right", fontsize=8)
    sec2d(ax, parts, col, Plane.YZ, [1, 2], "Kesit x = 0 (yan): USB-C ← → kulp", (-23, 46), g_yz)
    ax.set_xlabel("y (mm)"); ax.set_ylabel("z (mm)")
    # 4 section y = 0.44 (X-Z): walls, channel, button / switch
    ax = fig.add_subplot(gs[1, 3:6])

    def g_xz(ax):
        ax.plot([-V7["R"], V7["R"], V7["R"], -V7["R"], -V7["R"]], [0, 0, V7["H"], V7["H"], 0], "--", c="gray", lw=1)
        ax.annotate(f"duvar {g['WALL']} (kart kenarı dışında)", xy=(R - g["WALL"] / 2, g["Z_CB"] + 0.8),
                    xytext=(9, 15.0), fontsize=8, arrowprops=dict(arrowstyle="->"))
    sec2d(ax, parts, col, Plane.XZ.offset(-cy), [0, 2], "Kesit y = 0.44 (önden): duvarlar, buton (−X), switch (+X)",
          (-23, 23), g_xz)
    ax.set_xlabel("x (mm)")
    fig.tight_layout()
    fig.savefig(OUT / f"v8_sheet_{v}.png")
    plt.close(fig)
    return g


def plan(gs):
    fig, ax = plt.subplots(figsize=(8, 10), dpi=110)
    t = np.linspace(0, 2 * np.pi, 400)

    def outline(R, cy, hw, top, **kw):
        a = np.arcsin(np.clip(hw / R, -1, 1))
        th = np.linspace(np.pi / 2 + a, 2.5 * np.pi - a, 300)
        x = np.r_[R * np.cos(th), hw, -hw, R * np.cos(th[0])]
        y = np.r_[cy + R * np.sin(th), top, top, cy + R * np.sin(th[0])]
        ax.plot(x, y, **kw)
    outline(V7["R"], 0, V7["lug_hw"], V7["top"], c="gray", ls="--", lw=1.5, label="v7.6 (42.2 × 65.8)")
    for v, g, c in (("A", gs["A"], "tab:blue"), ("B", gs["B"], "tab:red")):
        outline(g["R_OUT"], 0, g["LUG_HW"], g["LUG_TOP"] - g["CY"], c=c, lw=1.5,
                label=f"{v}: Ø{2 * g['R_OUT']:.2f} × {g['LUG_TOP'] - g['Y_BOTTOM']:.2f}, kulp {2 * g['LUG_HW']:.2f}")
    g = gs["A"]
    dy = -g["CY"]      # boards drawn about the body centre too

    def board(r, c0, hx, top, **kw):
        a0 = np.arcsin(hx / r)
        th = np.linspace(np.pi / 2 + a0, 2.5 * np.pi - a0, 300)
        ax.plot(np.r_[r * np.cos(th), hx, -hx, r * np.cos(th[0])],
                np.r_[c0 + r * np.sin(th), top, top, c0 + r * np.sin(th[0])] + dy, **kw)
    board(19.05, 0, 11.43, 26.45, c="tab:green", lw=0.8, label="ekran kartı")
    board(19.43, 0.5, 11.555, 26.54, c="k", lw=0.8, label="senin PCB (1.6)")
    ax.add_patch(plt.Rectangle((-10, g["BAT_Y0"] + dy), 20, 30, fc="gold", alpha=0.3, label="pil 402030"))
    ax.set_title("Üstten dış hatlar (gövde merkezleri hizalı): A ve B her yerde v7.6'nın içinde", fontsize=10)
    ax.set_aspect("equal"); ax.grid(alpha=0.3); ax.legend(loc="upper right", fontsize=8)
    fig.tight_layout(); fig.savefig(OUT / "v8_plan.png"); plt.close(fig)


if __name__ == "__main__":
    gs = {v: sheet(v) for v in sys.argv[1:] or ["A", "B"]}
    if len(gs) == 2:
        plan(gs)
    print("written:", sorted(p.name for p in OUT.glob("v8_*.png")))
