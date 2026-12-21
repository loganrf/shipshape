"""Planing hull resistance by Savitsky (1964), in calm water (spec v0.5.0, planing hulls).

Savitsky, D. (1964), "Hydrodynamic design of planing hulls", Marine Technology 1(1), 71-95.

The method finds the running trim τ at each speed from the balance of the moments about the
centre of gravity G, with empirical equations for the lift of a prismatic planing surface:

- CV = V / √(g b), CLβ = Δ / (½ ρ V² b²) (Δ the weight, b the chine beam).
- CLβ = CL0 − 0.0065 β CL0^0.6 (β the deadrise, degrees).
- CL0 = τ^1.1 (0.012 λ^0.5 + 0.0055 λ^2.5 / CV²) (τ degrees, λ the mean wetted length / b).
- The centre of pressure, aft of the transom: lp = λ b (0.75 − 1 / (5.21 CV² / λ² + 2.39)).
- The mean bottom speed Vm = V √(1 − (0.012 τ^1.1 λ^-0.5 − 0.0065 β (0.012 λ^0.5 τ^1.1)^0.6) / (λ cos τ)).
- The friction Df = ½ ρ Vm² λ b² (CF + ΔCF) / cos β, CF from ITTC-1957 on Re = Vm λ b / ν.

The forces are the bottom pressure N (normal to the keel), the friction Df (along the keel),
the thrust T and the weight. Two cases, as in the paper:

- The simple case (no VCG given): all forces go through G and the thrust is horizontal. The
  trim is the one with lp at the LCG, and RT = Δ tan τ + Df / cos τ.
- The general case (VCG given): the thrust is at ε to the keel, f below G (normal to the thrust
  line); Df acts a = VCG − b tan β / 4 below G. The trim is where
  Δ [c (1 − sin τ sin(τ+ε)) / cos τ − f sin τ] + Df (a − f) = 0, c = LCG − lp.
  RT is the horizontal part of the thrust.

Range of the data (the method gives a note outside it): 0.60 ≤ CV ≤ 13, 2° ≤ τ ≤ 15°,
λ ≤ 4, 10° ≤ β ≤ 30°. Below CV ≈ 1.5 (the hump and lower) the hull does not plane yet.

Results are not from approved software. Check them before design use.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

KNOT = 1852 / 3600
G = 9.81
#: The ranges of the method: CV, τ (degrees), λ, β (degrees).
RANGE = {"CV": (0.60, 13.0), "tau": (2.0, 15.0), "lambda": (0.0, 4.0), "beta": (10.0, 30.0)}
#: Below this CV the hull is at the hump or slower: the method is not for these speeds.
CV_PLANING = 1.5
#: The search range of the trim (degrees).
TAU_MIN, TAU_MAX = 0.2, 25.0


@dataclass
class Planing:
    """The inputs, in t, m, degrees, kg/m³, m²/s. LCG is forward of the transom (the aft end of
    the wetted keel at rest); VCG above the keel. None for VCG: the simple case."""

    displacement: float        # t
    beam: float                # m, chine beam
    deadrise: float            # degrees, at the planing area
    lcg: float                 # m, forward of the transom
    vcg: float | None = None   # m, above the keel; None: all forces through G
    f: float = 0.0             # m, thrust line below G, normal to it (general case)
    epsilon: float = 0.0       # degrees, thrust line to the keel (general case)
    rho: float = 1025.0
    nu: float = 1.1883e-6
    dcf: float = 0.0004        # roughness allowance ΔCF (Savitsky: 0.0004)
    r_g: float | None = None   # m, radius of gyration in pitch; None: no dynamic porpoising check

    def __post_init__(self) -> None:
        if self.displacement <= 0 or self.beam <= 0 or self.lcg <= 0:
            raise ValueError("give the displacement, the chine beam and the LCG (more than 0)")
        if not 0 <= self.deadrise < 60:
            raise ValueError("give a deadrise from 0 to 60 degrees")

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class Row:
    speed: float               # kn
    cv: float
    clb: float
    cl0: float
    tau: float | None          # degrees; None: no trim balances the moments
    lam: float | None
    lp: float | None           # m, centre of pressure forward of the transom
    lk: float | None           # m, wetted keel length
    lc: float | None           # m, wetted chine length
    draft: float | None        # m, keel draft at the transom
    vm: float | None           # m/s
    re: float | None
    cf: float | None
    s: float | None            # m², wetted bottom area (λ b² / cos β)
    df: float | None           # kN
    rt: float | None           # kN
    pe: float | None           # kW
    rt_w: float | None         # RT / Δ (weight)
    fnv: float | None = None   # volume Froude number V / √(g ∇^(1/3))
    m_bf: float | None = None  # Blount-Fox factor M (Fn∇ ≥ 1); None: not used
    rt_bf: float | None = None  # kN, M × RT
    pe_bf: float | None = None  # kW, M × PE
    tau_crit: float | None = None  # degrees, the porpoising limit (Day and Haag, Savitsky 1964)
    porpoising: bool | None = None  # trim above the limit
    dyn_stable: bool | None = None  # the dynamic check (Faltinsen 2005): all modes decay
    settling: float | None = None   # s, the settling time of the slowest heave-pitch mode (3 / |Re s|)
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


COLUMNS = ["speed", "cv", "tau", "lam", "lk", "lc", "draft", "s", "df", "rt", "pe", "rt_w",
           "fnv", "tau_crit", "porpoising", "dyn_stable", "settling", "m_bf", "rt_bf", "pe_bf"]

#: Blount and Fox (1976): M is for Fn∇ from this value up.
FNV_BF = 1.0
#: The data range of the porpoising limit curves: √(CLβ/2) and β (degrees).
PORPOISE_X = (0.13, 0.30)
PORPOISE_BETA = 20.0


def blount_fox(lcg_b: float, fnv: float) -> float:
    """The factor M of Blount and Fox (1976), "Small-craft power prediction", Marine Technology
    13(1), on the Savitsky resistance near and above the hump. ``lcg_b``: LCG / chine beam."""
    return (0.98 + 2 * lcg_b ** 1.45 * math.exp(-2 * (fnv - 0.85))
            - 3 * lcg_b * math.exp(-3 * (fnv - 0.85)))


def tau_crit(clb: float, beta: float) -> float:
    """Degrees: the trim above which a prismatic planing hull porpoises, from the limit curves of
    Day and Haag (1952) in Savitsky (1964) for β 0°, 10° and 20°. The cubic fits of the curves
    are from OpenPlaning (Castro-Feliciano, MIT licence); quadratic interpolation in β."""
    x = math.sqrt(clb / 2)
    t0 = -376.37 * x ** 3 + 329.74 * x ** 2 - 38.485 * x + 1.3415
    t10 = -356.05 * x ** 3 + 314.36 * x ** 2 - 41.674 * x + 3.5786
    t20 = -254.51 * x ** 3 + 239.65 * x ** 2 - 23.936 * x + 3.0195
    b = beta
    return (t0 * (b - 10) * (b - 20) / 200 - t10 * b * (b - 20) / 100 + t20 * b * (b - 10) / 200)


def ittc(re: float) -> float:
    return 0.075 / (math.log10(re) - 2) ** 2


def cl0_of(clb: float, beta: float) -> float:
    """CL0 from CLβ = CL0 − 0.0065 β CL0^0.6 (bisection: the right side grows with CL0)."""
    if beta == 0 or clb <= 0:
        return max(clb, 0.0)
    lo, hi = clb, clb + 0.0065 * beta * max(clb, 1e-6) ** 0.6 * 4 + 1.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if mid - 0.0065 * beta * mid ** 0.6 < clb:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def lam_of(cl0: float, tau: float, cv: float) -> float:
    """λ from CL0 = τ^1.1 (0.012 λ^0.5 + 0.0055 λ^2.5 / CV²) (grows with λ)."""
    t = tau ** 1.1
    lo, hi = 0.0, 1.0
    while t * (0.012 * hi ** 0.5 + 0.0055 * hi ** 2.5 / cv ** 2) < cl0 and hi < 1e4:
        hi *= 2
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if t * (0.012 * mid ** 0.5 + 0.0055 * mid ** 2.5 / cv ** 2) < cl0:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def state(p: Planing, v: float, tau: float, cv: float, cl0: float) -> dict:
    """The planing state at speed v (m/s) and trim tau (degrees)."""
    b, beta = p.beam, p.deadrise
    lam = lam_of(cl0, tau, cv)
    lp = lam * b * (0.75 - 1 / (5.21 * cv ** 2 / lam ** 2 + 2.39))
    t = math.radians(tau)
    x = (0.012 * tau ** 1.1 * lam ** -0.5 - 0.0065 * beta * (0.012 * lam ** 0.5 * tau ** 1.1) ** 0.6) / (lam * math.cos(t))
    vm = v * math.sqrt(max(1 - x, 0.0))
    re = vm * lam * b / p.nu
    cf = ittc(max(re, 1e5))   # a tiny wetted length at a large trim: keep the formula defined
    s = lam * b * b / math.cos(math.radians(beta))
    df = 0.5 * p.rho * vm * vm * s * (cf + p.dcf)
    return {"lam": lam, "lp": lp, "vm": vm, "re": re, "cf": cf, "s": s, "df": df}


def moment(p: Planing, w: float, tau: float, st: dict) -> float:
    """The moment about G (N m; > 0 bow up) for the general case, or lp − LCG for the simple case."""
    if p.vcg is None:
        return st["lp"] - p.lcg
    t, e = math.radians(tau), math.radians(p.epsilon)
    c = p.lcg - st["lp"]
    a = p.vcg - p.beam * math.tan(math.radians(p.deadrise)) / 4
    return w * (c * (1 - math.sin(t) * math.sin(t + e)) / math.cos(t) - p.f * math.sin(t)) + st["df"] * (a - p.f)


def resistance(p: Planing, w: float, tau: float, df: float) -> float:
    """RT (N): the horizontal part of the thrust that balances the weight, N and Df."""
    t = math.radians(tau)
    if p.vcg is None:
        return w * math.tan(t) + df / math.cos(t)
    # Thrust T at τ+ε to the horizontal; N normal to the keel; Df along the keel (aft).
    th = t + math.radians(p.epsilon)
    # N cos τ + T sin θ = W + Df sin τ ; −N sin τ + T cos θ = Df cos τ
    det = math.cos(t) * math.cos(th) + math.sin(t) * math.sin(th)
    T = (math.cos(t) * df * math.cos(t) + math.sin(t) * (w + df * math.sin(t))) / det
    return T * math.cos(th)


def range_notes(row: Row, beta: float) -> list[str]:
    out = []
    lo, hi = RANGE["CV"]
    if row.cv < CV_PLANING:
        out.append(f"{row.speed:g} kn: CV {row.cv:.2f} is below {CV_PLANING}: the hull is not planing yet (hump or slower)")
    elif not lo <= row.cv <= hi:
        out.append(f"{row.speed:g} kn: CV {row.cv:.2f} is outside 0.6 to 13")
    if row.tau is not None and not RANGE["tau"][0] <= row.tau <= RANGE["tau"][1]:
        out.append(f"{row.speed:g} kn: trim {row.tau:.2f}° is outside 2° to 15°")
    if row.lam is not None and row.lam > RANGE["lambda"][1]:
        out.append(f"{row.speed:g} kn: λ {row.lam:.2f} is more than 4")
    if row.lc is not None and row.lc < 0:
        out.append(f"{row.speed:g} kn: the chines are dry (wetted chine length < 0)")
    return out


def savitsky(p: Planing, speeds: list[float]) -> list[Row]:
    """The running trim, wetted lengths, resistance and effective power at each speed (kn)."""
    w = p.displacement * 1000 * G
    b, beta = p.beam, p.deadrise
    rows = []
    notes_beta = [] if RANGE["beta"][0] <= beta <= RANGE["beta"][1] else [f"deadrise {beta:g}° is outside 10° to 30°"]
    if beta > PORPOISE_BETA:
        notes_beta.append(f"deadrise {beta:g}° is above 20°: the porpoising limit is extrapolated")
    for kn in speeds:
        v = kn * KNOT
        cv = v / math.sqrt(G * b)
        if v <= 0:
            continue
        clb = w / (0.5 * p.rho * v * v * b * b)
        cl0 = cl0_of(clb, beta)
        # The trim: a sign change of the moment on a grid, then bisection.
        grid = [TAU_MIN + (TAU_MAX - TAU_MIN) * i / 120 for i in range(121)]
        vals = [moment(p, w, t, state(p, v, t, cv, cl0)) for t in grid]
        tau = None
        for i in range(120):
            if vals[i] == 0 or vals[i] * vals[i + 1] < 0:
                lo, hi = grid[i], grid[i + 1]
                flo = vals[i]
                for _ in range(80):
                    mid = 0.5 * (lo + hi)
                    fm = moment(p, w, mid, state(p, v, mid, cv, cl0))
                    if fm == 0 or (fm < 0) == (flo < 0):
                        lo, flo = mid, fm
                    else:
                        hi = mid
                tau = 0.5 * (lo + hi)
                break
        if tau is None:
            rows.append(Row(kn, cv, clb, cl0, *([None] * 14), notes=notes_beta + [
                f"{kn:g} kn: no trim from 0.2° to 25° balances the moments (LCG too far forward or aft)"]))
            continue
        st = state(p, v, tau, cv, cl0)
        rt = resistance(p, w, tau, st["df"])
        t = math.radians(tau)
        k = b * math.tan(math.radians(beta)) / (2 * math.pi * math.tan(t))   # Savitsky: Lk − Lc = b tan β / (π tan τ)
        lk, lc = st["lam"] * b + k, st["lam"] * b - k
        row = Row(kn, cv, clb, cl0, tau, st["lam"], st["lp"], lk, lc, lk * math.sin(t), st["vm"], st["re"], st["cf"], st["s"],
                  st["df"] / 1000, rt / 1000, rt * v / 1000, rt / w)
        row.notes = notes_beta + range_notes(row, beta)
        extra(p, row, v)
        rows.append(row)
    return rows


def extra(p: Planing, row: Row, v: float) -> None:
    """Fn∇, the Blount-Fox factor and the porpoising check of a row with a trim."""
    vol = p.displacement * 1000 / p.rho
    row.fnv = v / math.sqrt(G * vol ** (1 / 3))
    kn = row.speed
    if row.fnv >= FNV_BF:
        row.m_bf = blount_fox(p.lcg / p.beam, row.fnv)
        row.rt_bf, row.pe_bf = row.m_bf * row.rt, row.m_bf * row.pe
    else:
        row.notes.append(f"{kn:g} kn: Fn∇ {row.fnv:.2f} is below 1.0: no Blount-Fox factor")
    x = math.sqrt(row.clb / 2)
    if x > PORPOISE_X[1]:
        row.notes.append(f"{kn:g} kn: √(CLβ/2) {x:.3f} is above 0.30: no porpoising check (too slow)")
        return
    row.tau_crit = tau_crit(row.clb, p.deadrise)
    row.porpoising = row.tau > row.tau_crit
    if row.porpoising:
        row.notes.append(f"{kn:g} kn: trim {row.tau:.2f}° is above the porpoising limit {row.tau_crit:.2f}°")
    if x < PORPOISE_X[0]:
        row.notes.append(f"{kn:g} kn: √(CLβ/2) {x:.3f} is below 0.13: the porpoising limit is extrapolated")
    dynamic_check(p, row, v)


#: The deadrise range of the dynamic check (Faltinsen 2005, table 8.3 and the wedge constant K).
DYN_BETA = (4.0, 40.0)


def dynamic_check(p: Planing, row: Row, v: float) -> None:
    """The dynamic porpoising check of a row: the heave and pitch modes of the running hull."""
    kn = row.speed
    if p.r_g is None or p.r_g <= 0:
        return
    if p.vcg is None:
        row.notes.append(f"{kn:g} kn: no dynamic porpoising check: give the VCG (the general case)")
        return
    if not DYN_BETA[0] <= p.deadrise <= DYN_BETA[1]:
        row.notes.append(f"{kn:g} kn: no dynamic porpoising check: deadrise {p.deadrise:g}° is outside 4° to 40°")
        return
    if row.lc is None or row.lc <= 0:
        row.notes.append(f"{kn:g} kn: no dynamic porpoising check: the chines are dry")
        return
    m, b, c = eom(p, row, v)
    roots = modes(m, b, c)
    worst = max(r.real for r in roots)
    row.dyn_stable = worst < 0
    row.settling = 3 / -worst if worst < 0 else None
    if not row.dyn_stable:
        row.notes.append(f"{kn:g} kn: the dynamic check finds a heave-pitch mode that grows: porpoising")


def gamma_fn(x: float) -> float:
    return math.gamma(x)


def wedge_k(beta: float) -> float:
    """K of Faltinsen (2005), eq. 9.63: the 2D added mass of a wedge in heave is ρ K d² (β degrees)."""
    br = math.radians(beta)
    g = gamma_fn
    return (math.pi / math.sin(br) * g(1.5 - beta / 180) / (g(1 - beta / 180) ** 2 * g(0.5 + beta / 180)) - 1) / math.tan(br)


def forces(p: Planing, v: float, z_wl: float, tau: float, eta3: float, eta5: float) -> tuple[float, float]:
    """The vertical force (N, + up) and the moment about G (N m, + bow up) on the hull at heave
    eta3 (m, + up) and pitch eta5 (degrees) from the running state, with the thrust that
    balances the horizontal forces (OpenPlaning, `get_forces`, with Savitsky 1964 wetted lengths)."""
    b, beta, lcg, vcg = p.beam, p.deadrise, p.lcg, p.vcg
    w = p.displacement * 1000 * G
    t = tau + eta5
    tr = math.radians(t)
    lk = max(lcg + vcg / math.tan(tr) - (z_wl + eta3) / math.sin(tr), 0.0)
    xs = b / math.pi * math.tan(math.radians(beta)) / math.tan(tr)
    lc = lk - xs
    if lc < 0:
        lc, xs = 0.0, lk
    lam = (lk + lc) / (2 * b)
    cv = v / math.sqrt(G * b)
    cl0 = t ** 1.1 * (0.012 * lam ** 0.5 + 0.0055 * lam ** 2.5 / cv ** 2)
    clb = cl0 - 0.0065 * beta * cl0 ** 0.6
    fz = clb * 0.5 * p.rho * v * v * b * b
    fx = fz * math.tan(tr)
    lp = lam * b * (0.75 - 1 / (5.21 * (cv / lam) ** 2 + 2.39))
    m = -fz / math.cos(tr) * (lcg - lp)
    # Friction on the bottom (Shipshape: at the mean bottom speed, as in `state`).
    st = state(p, v, tau, cv, cl0)
    alpha = math.atan(b / (2 * xs)) if xs > 0 else math.pi / 2
    s1 = xs * xs * math.tan(alpha) / math.cos(math.radians(beta))
    s2 = b * lc / math.cos(math.radians(beta))
    rf = 0.5 * p.rho * st["vm"] ** 2 * (s1 + s2) * (st["cf"] + p.dcf)
    lf = (b / 4 * math.tan(math.radians(beta)) * s2 + b / 6 * math.tan(math.radians(beta)) * s1) / (s1 + s2) if s1 + s2 > 0 else 0.0
    fx += rf * math.cos(tr)
    fz += -rf * math.sin(tr)
    m += rf * (lf - vcg)
    fz -= w
    # The thrust: f below G, at ε to the keel.
    e = math.radians(p.epsilon)
    thrust = fx / math.cos(e + tr)
    fz += thrust * math.sin(e + tr)
    m += thrust * p.f
    return fz, m


def eom(p: Planing, row: Row, v: float) -> tuple[list, list, list]:
    """The mass (with added mass), damping and restoring matrices of heave (m) and pitch (rad) at
    the running state of ``row``: Faltinsen (2005), "Hydrodynamics of high-speed marine vehicles",
    section 9.4.1, as coded in OpenPlaning (E. Castro-Feliciano, MIT licence)."""
    b, beta, lcg, vcg, rho = p.beam, p.deadrise, p.lcg, p.vcg, p.rho
    mass = p.displacement * 1000
    tau = row.tau
    tr = math.radians(tau)
    lk, lc, lam = row.lk, row.lc, row.lam
    xs = lk - lc
    z_wl = (lcg + vcg / math.tan(tr) - lk) * math.sin(tr)
    zmax = 0.5 * b * math.tan(math.radians(beta)) / (xs * tr) - 1
    k = wedge_k(beta)
    # Added mass: the region before the chines are wet, then the wet-chine region.
    xg = lk - lcg
    kappa = (1 + zmax) * tr
    a33 = rho * kappa ** 2 * k * xs ** 3 / 3
    a35 = a33 * (xg - xs * 3 / 4)
    a55 = a33 * (xg ** 2 - 1.5 * xg * xs + 0.6 * xs ** 2)
    c1 = 2 * math.tan(math.radians(beta)) ** 2 / math.pi * k
    w33 = (rho * b ** 3) * c1 * math.pi / 8 * lc / b
    w35 = (rho * b ** 4) * (-c1 * math.pi / 16 * ((lk / b) ** 2 - (xs / b) ** 2) + xg / b * w33 / (rho * b ** 3))
    w55 = (rho * b ** 5) * (c1 * math.pi / 24 * ((lk / b) ** 3 - (xs / b) ** 3)
                            - c1 / 8 * math.pi * (xg / b) * ((lk / b) ** 2 - (xs / b) ** 2) + (xg / b) ** 2 * w33 / (rho * b ** 3))
    A33, A35, A55 = a33 + w33, a35 + w35, a55 + w55
    M = [[A33 + mass, A35], [A35, A55 + mass * p.r_g ** 2]]
    # Damping.
    d = 0.5 * b * math.tan(math.radians(beta))
    a2d = rho * d * d * k
    cl0 = tau ** 1.1 * 0.012 * lam ** 0.5
    dcl0 = (180 / math.pi) ** 1.1 * 0.0132 * tr ** 0.1 * lam ** 0.5
    dclb = dcl0 * (1 - 0.0039 * beta * cl0 ** -0.4)
    B33 = rho / 2 * v * b * b * dclb
    B = [[B33, -v * (A33 + lcg * a2d)], [B33 * (0.75 * lam * b - lcg), v * lcg ** 2 * a2d]]
    # Restoring: the change of the forces with heave and pitch (central differences).
    h3, h5 = 1e-4 * b, 1e-3
    def d(i3, i5):
        fp, mp = forces(p, v, z_wl, tau, i3 * h3, i5 * h5)
        fm, mm = forces(p, v, z_wl, tau, -i3 * h3, -i5 * h5)
        return (fp - fm) / (2 * (h3 if i3 else h5)), (mp - mm) / (2 * (h3 if i3 else h5))
    f3, m3 = d(1, 0)
    f5, m5 = d(0, 1)
    per_rad = 180 / math.pi
    C = [[-f3, -f5 * per_rad], [-m3, -m5 * per_rad]]
    return M, B, C


def modes(M: list, B: list, C: list) -> list[complex]:
    """The 4 roots s of det(M s² + B s + C) = 0: the heave and pitch modes."""
    def poly(i, j):
        return [M[i][j], B[i][j], C[i][j]]
    def mul(a, b):
        out = [0.0] * (len(a) + len(b) - 1)
        for i, x in enumerate(a):
            for j, y in enumerate(b):
                out[i + j] += x * y
        return out
    pa, pb = mul(poly(0, 0), poly(1, 1)), mul(poly(0, 1), poly(1, 0))
    return quartic_roots([x - y for x, y in zip(pa, pb)])


def quartic_roots(c: list[float]) -> list[complex]:
    """The roots of c[0] s⁴ + ... + c[4] (Durand-Kerner; the same code as the plugin)."""
    a = [x / c[0] for x in c]
    n = len(a) - 1
    roots = [complex(0.4, 0.9) ** k for k in range(n)]
    for _ in range(500):
        done = True
        for i in range(n):
            num = sum(a[k] * roots[i] ** (n - k) for k in range(n + 1))
            den = 1.0 + 0j
            for j in range(n):
                if j != i:
                    den *= roots[i] - roots[j]
            step = num / den
            roots[i] -= step
            if abs(step) > 1e-12 * (1 + abs(roots[i])):
                done = False
        if done:
            break
    return roots


@dataclass
class Measured:
    """What :func:`measure` found on the hull (m, degrees)."""

    x_transom: float           # ship frame x of the aft end of the hull
    beam: float                # largest breadth of the section at the LCG
    deadrise: float            # at the LCG, from the half-breadths just above the keel
    keel: float                # height of the keel at the LCG
    notes: list[str] = field(default_factory=list)
    length: float | None = None  # m, the length of the hull (x extent): r_g defaults to 0.25 of it

    def as_dict(self) -> dict:
        return asdict(self)


def measure(cad, hull, lcg: float) -> Measured:
    """The transom, the chine beam and the deadrise of the hull, at the section at the LCG (m,
    ship frame). The beam is the largest breadth of that section: for a flared hull above the
    chine, give the chine beam. The deadrise is the slope of the bottom from 3 % to 10 % of the
    beam above the keel."""
    import numpy as np

    from .hydrostatics import _ship_extent
    from .offsets import offsets

    whole = list(cad.measure(hull.bodies).values())
    x0, x1 = _ship_extent(hull.frame, whole, 0)
    z_lo, z_hi = _ship_extent(hull.frame, whole, 2)
    x = lcg * 1000
    zs = np.linspace(z_lo, z_hi, 161)
    hb = offsets(cad, hull, [x], list(zs)).hb[0]
    if not np.any(hb > 0):
        raise ValueError(f"no hull section at the LCG (x = {lcg:.3f} m)")
    i0 = int(np.argmax(hb > 0))
    keel = float(zs[max(i0 - 1, 0)])
    beam = float(hb.max() * 2)
    h1, h2 = keel + 0.03 * beam, keel + 0.10 * beam
    y1, y2 = offsets(cad, hull, [x], [h1, h2]).hb[0]
    notes = ["the chine beam is the largest breadth of the section at the LCG; for a flared hull give the chine beam"]
    if y2 <= y1:
        beta = 0.0
        notes.append("the bottom does not widen above the keel at the LCG: deadrise 0; give the deadrise")
    else:
        beta = math.degrees(math.atan2(h2 - h1, y2 - y1))
    return Measured(x0 / 1000, beam / 1000, beta, keel / 1000, notes, (x1 - x0) / 1000)
