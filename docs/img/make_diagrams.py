"""Makes the concept diagrams in docs/img/ (SVG).

Run from the repository root, with the test extra and matplotlib installed:

    python docs/img/make_diagrams.py

The diagrams are schematic, except two: the heeled section (stability-geometry.svg) clips a
real section shape with the same polygon arithmetic that the analysis uses on the B-rep, and the
resistance chart (resistance-100ft.svg) plots docs/img/data/resistance-100ft.json, the output of
`shipshape resistance` on the 100 ft hull (the command is in that file).
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import FancyArrowPatch, Polygon  # noqa: E402

OUT = Path(__file__).resolve().parent

HULL = "#d9dde3"
EDGE = "#3a4350"
WATER = "#9cc7e8"
WATER_EDGE = "#2c6fa6"
ACCENT = "#d9822b"
ACCENT2 = "#5b8c3a"
RED = "#b8433a"
INK = "#1f2933"
GREY = "#7b8794"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "svg.hashsalt": "shipshape",
    "axes.edgecolor": INK,
    "axes.labelcolor": INK,
    "xtick.color": INK,
    "ytick.color": INK,
    "text.color": INK,
})


def save(fig, name: str) -> None:
    fig.savefig(OUT / name, format="svg", facecolor="white", bbox_inches="tight", pad_inches=0.15,
                metadata={"Date": None})
    plt.close(fig)
    print("wrote", OUT / name)


def arrow(ax, a, b, color=INK, style="-|>", lw=1.2, ms=10, **kw):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle=style, mutation_scale=ms, color=color, lw=lw,
                                 shrinkA=0, shrinkB=0, **kw))


def dim(ax, a, b, text, color=INK, offset=(0, 0), **kw):
    """A dimension line with arrows at both ends and a label at its middle."""
    arrow(ax, a, b, color=color, style="<|-|>", lw=1.0, ms=8)
    m = ((a[0] + b[0]) / 2 + offset[0], (a[1] + b[1]) / 2 + offset[1])
    ax.text(*m, text, color=color, ha="center", va="center", **kw)


def bare(ax) -> None:
    ax.set_aspect("equal")
    ax.axis("off")


# --- polygon arithmetic (the same idea as the B-rep cut: clip, then area and centroid) ---------

def section(half_b=3.0, depth=3.0, r=0.9, n=24) -> np.ndarray:
    """A round-bilge section, closed polygon, y to port is + (drawn to the left)."""
    pts = [(0.0, 0.0), (-(half_b - r), 0.0)]
    for t in np.linspace(-math.pi / 2, -math.pi, n)[1:]:
        pts.append((-(half_b - r) + r * math.cos(t), r + r * math.sin(t)))
    pts += [(-half_b, depth), (half_b, depth)]
    for t in np.linspace(0, -math.pi / 2, n)[:-1]:
        pts.append((half_b - r + r * math.cos(t), r + r * math.sin(t)))
    pts.append((half_b - r, 0.0))
    p = np.array(pts)
    p[:, 0] *= -1  # port (+y) on the left of a view that looks forward
    return p


def clip_below(poly: np.ndarray, level: float) -> np.ndarray:
    """Sutherland-Hodgman: the part of the polygon with z <= level."""
    out = []
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        ia, ib = a[1] <= level, b[1] <= level
        if ia:
            out.append(a)
        if ia != ib:
            t = (level - a[1]) / (b[1] - a[1])
            out.append(a + t * (b - a))
    return np.array(out)


def area_centroid(p: np.ndarray) -> tuple[float, np.ndarray]:
    x, y = p[:, 0], p[:, 1]
    x1, y1 = np.roll(x, -1), np.roll(y, -1)
    c = x * y1 - x1 * y
    a = c.sum() / 2
    return a, np.array([((x + x1) * c).sum() / (6 * a), ((y + y1) * c).sum() / (6 * a)])


def rotate(p: np.ndarray, deg: float, about=(0.0, 0.0)) -> np.ndarray:
    t = math.radians(deg)
    r = np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]])
    return (p - about) @ r.T + about


def level_for_area(poly: np.ndarray, target: float) -> float:
    lo, hi = poly[:, 1].min(), poly[:, 1].max()
    for _ in range(80):
        mid = (lo + hi) / 2
        if abs(area_centroid(clip_below(poly, mid))[0]) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


# --- 1. ship frame ----------------------------------------------------------------------------

def ship_frame() -> None:
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 3.9), gridspec_kw={"width_ratios": [2.1, 1]})
    L, D, T = 10.0, 2.4, 1.0
    hull = np.array([(0, 0.35), (0.6, 0), (8.8, 0), (L, 0.9), (L + 0.5, D + 0.25), (0, D), (0, 0.35)])
    a.add_patch(Polygon(hull, closed=True, fc=HULL, ec=EDGE, lw=1.3))
    # trimmed waterline (by the stern)
    ta, tf = 1.25, 0.75
    a.plot([-0.8, L + 1.2], [ta + (tf - ta) * (-0.8) / L, ta + (tf - ta) * (L + 1.2) / L], color=WATER_EDGE, lw=1.6)
    a.text(L + 1.25, tf + (tf - ta) * 1.2 / L, "waterline", color=WATER_EDGE, va="center", fontsize=9)
    a.plot([-0.8, L + 1.2], [T, T], color=GREY, lw=1, ls="--")
    a.text(-0.85, T, "DWL ", color=GREY, ha="right", va="center", fontsize=9)
    a.plot([-0.8, L + 1.2], [0, 0], color=INK, lw=1)
    a.text(-0.85, 0, "Baseline ", ha="right", va="center", fontsize=9)
    for x, name in ((0, "AP"), (L, "FP")):
        a.plot([x, x], [-0.5, D + 0.6], color=INK, lw=0.8, ls="-.")
        a.text(x, D + 0.7, name, ha="center", va="bottom", fontweight="bold")
    arrow(a, (0, 0), (2.2, 0), color=ACCENT, lw=2)
    arrow(a, (0, 0), (0, 1.9), color=ACCENT, lw=2)
    a.text(2.3, 0.08, "x forward", color=ACCENT, va="bottom", fontsize=9)
    a.text(0.12, 1.95, "z up", color=ACCENT, va="bottom", fontsize=9)
    a.plot(0, 0, "o", color=ACCENT, ms=5)
    a.text(-0.1, -0.2, "origin: AP, centreplane, baseline", fontsize=8.5, ha="right", va="top", color=ACCENT)
    dim(a, (-0.45, 0), (-0.45, ta), "", color=WATER_EDGE)
    a.text(-0.5, ta / 2, "T_AP ", color=WATER_EDGE, ha="right", va="center", fontsize=9)
    dim(a, (L + 0.95, 0), (L + 0.95, tf), "", color=WATER_EDGE)
    a.text(L + 1.05, tf / 2, "T_FP", color=WATER_EDGE, ha="left", va="center", fontsize=9)
    a.text(L / 2 + 0.6, -0.75, "Trim = T_AP − T_FP  (+ by the stern)", ha="center", fontsize=9.5)
    a.set_title("Profile (port side)", fontsize=10.5)
    a.set_xlim(-2.6, L + 2.6)
    a.set_ylim(-1.1, D + 1.2)
    bare(a)

    sec = section(1.8, 2.4, 0.6)
    b.add_patch(Polygon(sec, closed=True, fc=HULL, ec=EDGE, lw=1.3))
    phi = 15
    t = math.tan(math.radians(phi))
    xs = np.array([-2.6, 2.6])
    b.plot(xs, 1.0 + t * xs, color=WATER_EDGE, lw=1.6)  # in the ship's axes it rises to starboard
    b.plot(xs, [1.0, 1.0], color=GREY, lw=1, ls="--")
    b.plot([0, 0], [-0.3, 3.0], color=INK, lw=0.8, ls="-.")
    b.text(0, 3.05, "CL", ha="center", va="bottom", fontweight="bold")
    arrow(b, (0, 0), (-1.5, 0), color=ACCENT, lw=2)
    arrow(b, (0, 0), (0, 1.5), color=ACCENT, lw=2)
    b.text(-1.55, -0.12, "y to port", color=ACCENT, ha="right", va="top", fontsize=9)
    b.text(0.1, 1.55, "z", color=ACCENT, fontsize=9)
    b.text(-2.5, 2.7, "Port", fontsize=9)
    b.text(2.5, 2.7, "Stbd", ha="right", fontsize=9)
    from matplotlib.patches import Arc
    b.add_patch(Arc((0, 1.0), 4.0, 4.0, theta1=0, theta2=phi, color=WATER_EDGE, lw=1))
    b.text(2.12, 1.15, "φ", color=WATER_EDGE, fontsize=10)
    b.text(0, -0.75, "Heel φ is + to starboard (the starboard side goes down).\nTCG and TCB are + to port.", ha="center", va="center", fontsize=9)
    b.set_title("Section, looking forward", fontsize=10.5)
    b.set_xlim(-2.8, 2.8)
    b.set_ylim(-1.1, 3.4)
    bare(b)
    save(fig, "ship-frame.svg")


# --- 2. the cut method --------------------------------------------------------------------------

def cut_method() -> None:
    fig, axs = plt.subplots(1, 3, figsize=(11, 3.6))
    sec = section(2.0, 2.6, 0.7)
    T = 1.2
    below = clip_below(sec, T)
    _, B = area_centroid(below)
    titles = ["1. Hull body and the plane\nof the waterline",
              "2. solid.split_body: measure\nthe piece below the plane",
              "3. Extrude a thin prism\nfrom the cut face"]
    for i, ax in enumerate(axs):
        ax.set_title(titles[i], fontsize=10)
        if i == 0:
            ax.add_patch(Polygon(sec, closed=True, fc=HULL, ec=EDGE, lw=1.3))
            ax.plot([-2.7, 2.7], [T, T], color=WATER_EDGE, lw=1.6, ls="--")
            ax.text(0, -0.55, "plane at the draft T", color=WATER_EDGE, ha="center", va="top", fontsize=9)
        if i == 1:
            top = sec.copy()
            ax.add_patch(Polygon(top, closed=True, fc="white", ec=GREY, lw=0.8, ls=":"))
            ax.add_patch(Polygon(below, closed=True, fc=WATER, ec=WATER_EDGE, lw=1.3))
            ax.plot(*B, "o", color=RED, ms=6)
            ax.text(B[0] + 0.15, B[1], "B", color=RED, va="center", fontweight="bold")
            ax.text(0, -0.55, "volume ∇, centre B (LCB, TCB, VCB),\nwetted area", ha="center", va="top", fontsize=9)
        if i == 2:
            ax.add_patch(Polygon(below, closed=True, fc=WATER, ec=WATER_EDGE, lw=1, alpha=0.45))
            w = np.abs(below[:, 0]).max()
            ax.add_patch(Polygon([(-w, T), (w, T), (w, T + 0.22), (-w, T + 0.22)], closed=True, fc=ACCENT,
                                 ec=INK, lw=1.2))
            arrow(ax, (w + 0.35, T), (w + 0.35, T + 0.22), style="<|-|>", ms=6, lw=0.8)
            ax.text(w + 0.45, T + 0.11, "h", va="center", fontsize=9)
            ax.plot(0, T + 0.11, "o", color=INK, ms=5)
            ax.text(0.12, T + 0.35, "F", fontweight="bold", va="bottom")
            ax.text(0, -0.55, "prism volume / h = Awp; its centroid = F;\nits moments / h = I_T, I_L (BM, MCT)",
                    ha="center", va="top", fontsize=9)
        ax.set_xlim(-2.9, 2.9)
        ax.set_ylim(-1.3, 2.8)
        bare(ax)
    fig.text(0.5, 0.06, "A checkpoint undoes all the temporary geometry. The design does not change. "
             "The plugin cuts the hull in two at midship first.", ha="center", fontsize=9, color=GREY)
    save(fig, "cut-method.svg")


# --- 3. heeled section: K, G, B, M, Z ---------------------------------------------------------

def stability_geometry() -> None:
    fig, ax = plt.subplots(figsize=(7.2, 6.2))
    sec = section(3.0, 3.2, 0.9)
    T = 1.4
    target = abs(area_centroid(clip_below(sec, T))[0])
    _, B0 = area_centroid(clip_below(sec, T))
    phi = 22
    # Heel to starboard: in a view that looks forward, starboard is on the right; the hull turns
    # clockwise about the keel.
    hull = rotate(sec, -phi)
    lvl = level_for_area(hull, target)
    under = clip_below(hull, lvl)
    _, B = area_centroid(under)
    K = np.array([0.0, 0.0])
    KG = 2.0
    G = rotate(np.array([[0.0, KG]]), -phi)[0]
    up = rotate(np.array([[0.0, 1.0]]), -phi)[0]  # the centreline direction
    # M: the vertical through B meets the centreline.
    s = (B[0] - K[0]) / up[0]
    M = K + s * up
    Z = np.array([B[0], G[1]])
    ax.add_patch(Polygon(hull, closed=True, fc=HULL, ec=EDGE, lw=1.3))
    ax.add_patch(Polygon(under, closed=True, fc=WATER, ec=WATER_EDGE, lw=1.0, alpha=0.8))
    ax.plot([-4.6, 4.6], [lvl, lvl], color=WATER_EDGE, lw=1.6)
    ax.text(-4.6, lvl + 0.08, "waterline", color=WATER_EDGE, fontsize=9, va="bottom")
    cl = np.array([K - 0.6 * up, K + 4.6 * up])
    ax.plot(cl[:, 0], cl[:, 1], color=INK, lw=0.8, ls="-.")
    ax.text(*(K + 4.7 * up), "CL", ha="center", fontweight="bold")
    B0h = rotate(B0[None, :], -phi)[0]
    ax.plot([B[0], B[0]], [B[1] - 0.5, M[1] + 0.4], color=RED, lw=0.9, ls="--")
    ax.plot([G[0], Z[0]], [G[1], Z[1]], color=ACCENT, lw=2.4)
    pts = {"K": (K, (-0.35, -0.1)), "G": (G, (-0.38, 0.0)), "B₀": (B0h, (-0.45, 0.0)),
           "B": (B, (0.15, -0.12)), "M": (M, (0.15, 0.05)), "Z": (Z, (0.12, 0.08))}
    for name, (p, off) in pts.items():
        c = RED if name in ("B", "M") else INK
        ax.plot(*p, "o", color=c, ms=5.5)
        ax.text(p[0] + off[0], p[1] + off[1], name, color=c, fontweight="bold", va="center")
    ax.text((G[0] + Z[0]) / 2, G[1] + 0.32, "GZ", color=ACCENT, ha="center", fontweight="bold")
    arrow(ax, (G[0], G[1]), (G[0], G[1] - 1.1), color=INK, lw=1.5)
    ax.text(G[0] - 0.12, G[1] - 0.55, "weight Δ", ha="right", fontsize=9)
    arrow(ax, (B[0], B[1]), (B[0], B[1] + 1.1), color=RED, lw=1.5)
    ax.text(B[0] + 0.12, B[1] + 0.95, "buoyancy Δ", color=RED, fontsize=9)
    ax.text(-4.6, -1.0,
            f"Heel φ = {phi}° to starboard, same displacement as upright.\n"
            "GZ = the lever between B and G across the ship. KG includes FSM / Δ.\n"
            "GZ > 0 turns the ship back to upright. GMt = KM − KG at small heels.",
            fontsize=9, va="top")
    ax.set_xlim(-4.8, 4.8)
    ax.set_ylim(-2.2, 5.0)
    bare(ax)
    save(fig, "stability-geometry.svg")


# --- 4. GZ curve and the IS Code 2.2 criteria ---------------------------------------------------

def gz(phi_deg):
    p = np.radians(np.asarray(phi_deg, dtype=float))
    return 1.25 * np.sin(p) * np.cos(p) ** 2.2 * (1 + 0.6 * np.sin(p)) * 1.3


def gz_criteria() -> None:
    fig, ax = plt.subplots(figsize=(10, 4.6))
    phi = np.linspace(0, 80, 400)
    g = gz(phi)
    ax.plot(phi, g, color=INK, lw=2, label="GZ")
    m30 = phi <= 30
    m3040 = (phi >= 30) & (phi <= 40)
    ax.fill_between(phi[m30], 0, g[m30], color=WATER, alpha=0.8, lw=0)
    ax.fill_between(phi[m3040], 0, g[m3040], color=ACCENT, alpha=0.55, lw=0)
    ax.text(21, 0.13, "area 0–30°", ha="center", fontsize=9)
    ax.text(35, 0.13, "30–40°", ha="center", fontsize=9)
    gm0 = (gz(0.01) / math.radians(0.01))
    ax.plot([0, 57.3], [0, gm0], color=GREY, lw=1, ls="--")
    ax.plot([57.3, 57.3], [0, gm0], color=GREY, lw=1, ls=":")
    ax.text(57.8, gm0, "GM₀ (the slope at 0°,\nread at 1 rad = 57.3°)", color=GREY, fontsize=8.5, va="center")
    i = int(np.argmax(g))
    ax.plot(phi[i], g[i], "o", color=RED)
    ax.annotate(f"largest GZ at {phi[i]:.0f}°", (phi[i], g[i]), (phi[i] + 6, g[i] + 0.1), color=RED, fontsize=9,
                arrowprops=dict(arrowstyle="-", color=RED, lw=0.8))
    ax.plot(30, gz(30), "o", color=ACCENT2)
    ax.annotate("GZ at 30°", (30, gz(30)), (14, gz(30) + 0.12), color=ACCENT2, fontsize=9,
                arrowprops=dict(arrowstyle="-", color=ACCENT2, lw=0.8))
    ax.axvline(48, color=RED, lw=1, ls="-.")
    ax.text(48.6, 0.04, "φf: flooding angle.\nIf φf < 40°, the areas\nstop at φf.", color=RED, fontsize=8.5)
    ax.set_xlim(0, 80)
    ax.set_ylim(0, max(g.max(), gm0) * 1.2)
    ax.set_xlabel("Heel φ (°)")
    ax.set_ylabel("GZ (m)")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(color="#e4e7eb", lw=0.6)
    rows = [("2.2.1.1", "Area 0 to 30°", "≥ 0.055 m·rad"),
            ("2.2.1.2", "Area 0 to 40° or φf", "≥ 0.090 m·rad"),
            ("2.2.1.3", "Area 30 to 40° or φf", "≥ 0.030 m·rad"),
            ("2.2.2", "GZ at 30° or more", "≥ 0.20 m"),
            ("2.2.3", "Angle of the largest GZ", "≥ 25°"),
            ("2.2.4", "GM₀ (with FSM)", "≥ 0.15 m")]
    tab = ax.table(cellText=[list(r) for r in rows], colLabels=["IS Code", "Check", "Limit"],
                   bbox=[1.03, 0.1, 0.62, 0.8], cellLoc="left", colWidths=[0.22, 0.48, 0.3])
    tab.auto_set_font_size(False)
    tab.set_fontsize(8.5)
    for (r, _), cell in tab.get_celld().items():
        cell.set_edgecolor("#c3c9d0")
        if r == 0:
            cell.set_text_props(fontweight="bold")
            cell.set_facecolor("#eef1f4")
    ax.set_title("GZ curve and the IS Code 2008, Part A, 2.2 checks (schematic)", fontsize=10.5, loc="left")
    save(fig, "gz-criteria.svg")


# --- 5. weather criterion -----------------------------------------------------------------------

def weather() -> None:
    fig, ax = plt.subplots(figsize=(10, 4.6))
    phi = np.linspace(-35, 75, 800)
    g = np.sign(phi) * gz(np.abs(phi)) * 0.55
    lw1 = 0.12
    lw2 = 1.5 * lw1
    # θ0: steady wind, GZ = lw1
    pos = phi >= 0
    th0 = np.interp(lw1, g[pos][: np.argmax(g[pos])], phi[pos][: np.argmax(g[pos])])
    th1 = 22.0
    start = th0 - th1
    ip = np.argmax(g[pos])
    thr = np.interp(lw2, g[pos][:ip], phi[pos][:ip])
    thc = np.interp(-lw2, -g[pos][ip:], phi[pos][ip:])
    th2 = min(50.0, thc)  # no flooding point in this sketch
    ax.axhline(0, color=INK, lw=0.8)
    ax.axvline(0, color=INK, lw=0.8)
    ax.plot(phi, g, color=INK, lw=2)
    ax.plot([-35, 75], [lw1, lw1], color=GREY, lw=1.2, ls="--")
    ax.plot([-35, 75], [lw2, lw2], color=RED, lw=1.4)
    ax.text(-34, lw1 + 0.008, "lw1: steady wind", color=GREY, fontsize=9, va="bottom")
    ax.text(-34, lw2 + 0.008, "lw2 = 1.5 lw1: gust", color=RED, fontsize=9, va="bottom")
    ma = (phi >= start) & (phi <= thr)
    ax.fill_between(phi[ma], g[ma], lw2, color=ACCENT, alpha=0.55, lw=0)
    mb = (phi >= thr) & (phi <= th2)
    ax.fill_between(phi[mb], lw2, g[mb], color=ACCENT2, alpha=0.45, lw=0)
    ax.text((start + thr) / 2 - 3, lw2 - 0.09, "a", fontsize=13, fontweight="bold", ha="center")
    ax.text((thr + th2) / 2, (lw2 + g[mb].max()) / 2, "b", fontsize=13, fontweight="bold", ha="center")
    for x, name, c in ((th0, "θ0", INK), (start, "θ0 − θ1", INK), (th2, "θ2", ACCENT2)):
        ax.plot([x, x], [-0.40, max(lw2, float(np.interp(x, phi, g)))], color=c, lw=0.9, ls=":")
        ax.text(x, -0.41, name, ha="center", va="top", color=c, fontsize=9)
    ax.annotate("", (start, -0.36), (th0, -0.36), arrowprops=dict(arrowstyle="<|-", color=INK, lw=0.9))
    ax.text((start + th0) / 2, -0.355, "roll θ1 to windward", fontsize=8.5, ha="center", va="bottom")
    ax.set_xlim(-35, 75)
    ax.set_ylim(-0.48, g.max() * 1.25)
    ax.set_xlabel("Heel φ (°)")
    ax.set_ylabel("Lever (m)")
    ax.spines[["top", "right"]].set_visible(False)
    ax.text(76, g.max() * 1.15,
            "Checks (2.3):\n• area b ≥ area a\n• θ0 ≤ 16°, or ≤ 80 % of the\n   deck edge immersion angle,\n"
            "   the smaller\n\nθ2 = the smallest of φf, 50°\nand the second crossing θc\nof lw2 and GZ.\n\n"
            "The worse side counts.", fontsize=9, va="top")
    ax.set_title("Weather criterion, IS Code 2008, Part A, 2.3 (schematic)", fontsize=10.5, loc="left")
    save(fig, "weather-criterion.svg")


# --- 5b. windage from the assembly (AS-10) ------------------------------------------------------

def assembly_windage() -> None:
    """The A4 test barge in side view: the silhouette as pixels, split at a trimmed waterline."""
    boxes = {"Hull (envelope)": (0.0, 20.0, 0.0, 3.0), "Deckhouse (mass-item)": (8.0, 12.0, 3.0, 5.0),
             "Mast (windage)": (9.0, 9.3, 5.0, 8.0), "Rudder (appendage)": (0.3, 0.9, -0.7, 0.0)}

    def wl(x):
        return 1.4 - 0.4 * x / 20.0

    def inside(x, z):
        return np.any([(x >= a) & (x <= b) & (z >= c) & (z <= d) for a, b, c, d in boxes.values()], axis=0)

    fig, ax = plt.subplots(figsize=(10, 4.6))
    px, (x0, x1, z0, z1) = 0.5, (-1.0, 21.5, -1.0, 8.5)   # most edges on pixel edges; not the rudder
    xs = np.arange(x0 + px / 2, x1, px)
    zs = np.arange(z1 - px / 2, z0, -px)                 # row 0 = top, as inspect.silhouette
    X, Z = np.meshgrid(xs, zs)
    on = inside(X, Z)
    up = Z > wl(X)
    img = np.ones((*X.shape, 4))
    for mask, colour in ((on & up, ACCENT), (on & ~up, WATER_EDGE)):
        rgb = matplotlib.colors.to_rgb(colour)
        img[mask] = (*rgb, 0.45)
    img[~on] = (1, 1, 1, 0)
    ax.imshow(img, extent=(x0, x1, z0, z1), interpolation="nearest", zorder=1)
    # The pixel grid (white lines over the coloured pixels only show).
    ax.vlines(np.arange(x0, x1 + px / 2, px), z0, z1, color="white", lw=0.5, zorder=2)
    ax.hlines(np.arange(z0, z1 + px / 2, px), x0, x1, color="white", lw=0.5, zorder=2)
    for name, (a, b, c, d) in boxes.items():
        ax.add_patch(Polygon([(a, c), (b, c), (b, d), (a, d)], closed=True, fill=False, ec=EDGE, lw=1.1, zorder=3))
    ax.plot([x0, x1], [wl(x0), wl(x1)], color=WATER_EDGE, lw=1.6, zorder=4)
    ax.text(20.6, wl(20.6) - 0.15, "waterline at the\nequilibrium (trim)", color=WATER_EDGE, fontsize=8.5, va="top")
    # Centres of the area above and below the waterline (a fine raster of the same boxes).
    f = 0.01
    FX, FZ = np.meshgrid(np.arange(x0, x1, f) + f / 2, np.arange(z0, z1, f) + f / 2)
    fon = inside(FX, FZ)
    fup = fon & (FZ > wl(FX))
    fdn = fon & ~(FZ > wl(FX))
    zu, zd = FZ[fup].mean(), FZ[fdn].mean()
    xu, xd = FX[fup].mean(), FX[fdn].mean()
    for (x, z), c, t in (((xu, zu), ACCENT, "centre of the windage area"),
                         ((xd, zd), WATER_EDGE, "centre of the lateral resistance")):
        ax.plot(x, z, "o", ms=7, mfc="white", mec=c, mew=2, zorder=5)
        ax.text(x - 0.4, z, t, color=INK, fontsize=8.5, va="center", ha="right", zorder=5,
                bbox=dict(fc="white", ec="none", alpha=0.8, pad=1))
    dim(ax, (14.5, zd), (14.5, zu), "", color=INK)
    ax.text(14.7, (zu + zd) / 2, "Z", fontsize=11, fontweight="bold", va="center")
    labels = {"Hull (envelope)": (16.0, 2.5), "Deckhouse (mass-item)": (12.3, 4.3),
              "Mast (windage)": (9.9, 7.3), "Rudder (appendage)": (1.2, -0.95)}
    for name, (x, z) in labels.items():
        ax.text(x, z, name, fontsize=8.5, color=INK, va="center", zorder=5)
    ax.set_xlim(x0, x1 + 3.2)
    ax.set_ylim(z0 - 1.0, z1)
    bare(ax)
    ax.set_title("Windage from the assembly: the side silhouette as pixels (coarse here; 1024 rows in the run)",
                 fontsize=10.5, loc="left")
    ax.text(x0, z0 - 0.7, "Orange: area above the waterline (the windage area A). Blue: area below it. "
            "The run splits each pixel column at the waterline.", fontsize=9, color=GREY, va="center")
    save(fig, "assembly-windage.svg")


# --- 6. tank sounding and ullage ----------------------------------------------------------------

def tank_sounding() -> None:
    fig, ax = plt.subplots(figsize=(7.5, 4.4))
    tank = np.array([(0.0, 0.6), (1.2, 0.0), (4.0, 0.0), (4.0, 3.0), (0.0, 3.0)])
    lvl = 1.7
    ax.add_patch(Polygon(tank, closed=True, fc="white", ec=EDGE, lw=1.6))
    liquid = clip_below(tank, lvl)
    ax.add_patch(Polygon(liquid, closed=True, fc=WATER, ec=WATER_EDGE, lw=1.0))
    _, c = area_centroid(liquid)
    ax.plot(*c, "o", color=RED, ms=5)
    ax.text(c[0] + 0.12, c[1], "centre of the liquid\n(LCG, TCG, VCG)", color=RED, fontsize=8.5, va="center")
    dim(ax, (4.4, 0.0), (4.4, lvl), "")
    ax.text(4.5, lvl / 2, "sounding\n(fill height above\nthe lowest point)", fontsize=9, va="center")
    dim(ax, (4.4, lvl), (4.4, 3.0), "")
    ax.text(4.5, (lvl + 3) / 2, "ullage\n(free space to the top)", fontsize=9, va="center")
    ax.plot([0.0, 4.0], [lvl, lvl], color=WATER_EDGE, lw=1.6)
    dim(ax, (0.0, lvl + 0.2), (4.0, lvl + 0.2), "")
    ax.text(2.0, lvl + 0.3, "free surface: its second moment i\nabout its own centreline gives FSM = ρ · i",
            fontsize=8.5, ha="center", va="bottom")
    ax.plot([1.2, 4.0], [0, 0], color=INK, lw=0.5)
    ax.text(1.25, -0.15, "lowest point of the tank", fontsize=8.5, va="top")
    ax.text(0.0, -0.75, "The ship is upright. Each step from empty to full gives: sounding, ullage, volume,\n"
            "mass, LCG, TCG, VCG and FSM. A tank is a closed body, or a box that cuts the hull.",
            fontsize=9, va="top")
    ax.set_xlim(-0.3, 7.2)
    ax.set_ylim(-1.5, 3.3)
    bare(ax)
    save(fig, "tank-sounding.svg")


# --- 7. resistance of the 100 ft hull (real output) --------------------------------------------

def resistance() -> None:
    d = json.loads((OUT / "data" / "resistance-100ft.json").read_text())
    rows = d["rows"]
    v = np.array([r["speed"] for r in rows])
    parts = [("RF·(1+k1): friction and form", [r["rf"] * r["k1"] for r in rows], WATER),
             ("RW: wave making", [r["rw"] for r in rows], ACCENT),
             ("RTR: immersed transom", [r["rtr"] for r in rows], "#a78bc9"),
             ("RA: correlation allowance", [r["ra"] for r in rows], "#c3c9d0")]
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.2))
    a.stackplot(v, *[np.array(p[1]) for p in parts], labels=[p[0] for p in parts], colors=[p[2] for p in parts],
                edgecolor="white", lw=0.5)
    a.plot(v, [r["rt"] for r in rows], color=INK, lw=1.6, label="RT: total")
    a.set_xlabel("Speed (kn)")
    a.set_ylabel("Resistance (kN)")
    a.legend(loc="upper left", fontsize=8.5, frameon=False)
    a.set_title("Parts of the calm-water resistance", fontsize=10.5, loc="left", pad=34)
    b.plot(v, [r["pe"] for r in rows], color=INK, lw=2)
    b.set_xlabel("Speed (kn)")
    b.set_ylabel("Effective power PE (kW)")
    b.set_title("Effective power PE = RT · V", fontsize=10.5, loc="left", pad=34)
    sec = b.secondary_xaxis("top", functions=(lambda s: s * 0.5144 / math.sqrt(9.81 * 29.024),
                                              lambda f: f * math.sqrt(9.81 * 29.024) / 0.5144))
    sec.set_xlabel("Fn")
    for ax in (a, b):
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(color="#e4e7eb", lw=0.6)
        ax.set_xlim(v.min(), v.max())
    fig.text(0.5, -0.04, "The 100 ft test hull at 1.2 m draft, seawater, no appendages "
             "(output of `shipshape resistance`, Holtrop-Mennen 1982).", ha="center", fontsize=9, color=GREY)
    fig.tight_layout()
    save(fig, "resistance-100ft.svg")


if __name__ == "__main__":
    ship_frame()
    cut_method()
    stability_geometry()
    gz_criteria()
    weather()
    assembly_windage()
    tank_sounding()
    resistance()
