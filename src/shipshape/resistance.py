"""Calm-water resistance of displacement hulls (spec RP-01 to RP-03, phase 5 step R1).

- ``cf_ittc57``: the ITTC-1957 model-ship correlation line (RP-01).
- ``holtrop_mennen``: the resistance components of Holtrop and Mennen, "An approximate power
  prediction method", International Shipbuilding Progress 29 (335), 1982 (RP-02).
- ``dsyhs``: the Delft Systematic Yacht Hull Series, bare canoe body upright (Keuning and
  Katgert 2008) (RP-09). ``oortmerssen``: van Oortmerssen (1971) for small ships (RP-10).
  ``resistance(p, speeds, method)`` selects one (step R4).
- ``measure``: the inputs of the method, measured on the exact B-rep at a draft (RP-03): the
  upright hydrostatics, the half-angle of entrance iE, the immersed transom area AT, the bulb
  area ABT and its centre height hB, and the wetted area of the appendages.

The formulas are the 1982 ones. Gate V-06 checks them against the worked example of the 1982
paper (``EXAMPLE_1982``). The 1982 wave resistance formula is for Fn up to about 0.45: a row
above that gets a note.

Units: m, m², m³, kg/m³, N, W. Speeds are in knots on input.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field, replace
from typing import Sequence

import numpy as np

from .cad import Cad
from .hydrostatics import (CUT_TOL, ON_PLANE, Hull, _faces_on_plane, _ship_extent, _ship_z_range, _split_at,
                           upright, with_openings)
from .units import MM, MM2

G = 9.81                  # m/s²
KNOT = 1852.0 / 3600.0    # m/s
#: Kinematic viscosity at 15 °C (m²/s), ITTC 7.5-02-01-03 (2011).
NU_SEAWATER_15C = 1.18831e-6
NU_FRESHWATER_15C = 1.13902e-6

#: The stern shape parameter Cstern of the 1982 paper.
STERN = {"pram": -25.0, "v": -10.0, "normal": 0.0, "u": 10.0}

#: Typical 1+k2 values of appendages, from the 1982 paper (a range gives its middle).
K2 = {
    "rudder behind skeg": 1.75, "rudder behind stern": 1.4, "twin-screw balance rudders": 2.8,
    "shaft brackets": 3.0, "skeg": 1.75, "strut bossings": 3.0, "hull bossings": 2.0,
    "shafts": 3.0, "stabilizer fins": 2.8, "dome": 2.7, "bilge keels": 1.4,
}

#: The highest Cp of the method: the form factor has (0.95 − Cp) to a negative power.
CP_MAX = 0.95
#: Above this Froude number the 1982 wave resistance formula is outside its data.
FN_MAX = 0.45
#: Above this Froude number a hull is past hull speed, near the resistance hump: the dynamic trim
#: and sinkage are large, and no displacement method of this module models them.
FN_HUMP = 0.5
#: The envelope of the "limits of the method" table attributed to Holtrop and Mennen (all ship
#: types, tankers to destroyers). Sources and status: docs/validity.md.
HOLTROP_RANGE = {"Cp": (0.55, 0.85), "L/B": (3.9, 9.5), "B/T": (2.1, 4.0)}
#: 1+k1 of ships is about 1.1 to 1.5. A higher value comes from proportions outside the data
#: (for example T/L above about 0.06): then the friction with the form factor is too high.
K1_MAX = 1.5
#: Below this Reynolds number the flow can be laminar on a large part of a smooth hull. The
#: ITTC-1957 line is for turbulent flow, so RF is not accurate.
RN_LAMINAR = 1e6


def cf_ittc57(rn: float) -> float:
    """The ITTC-1957 friction coefficient for a Reynolds number."""
    return 0.075 / (math.log10(rn) - 2.0) ** 2


def viscosity(density_t_m3: float) -> float:
    """Kinematic viscosity (m²/s) at 15 °C: seawater for a density of 1.01 t/m³ or more, else fresh water."""
    return NU_SEAWATER_15C if density_t_m3 >= 1.01 else NU_FRESHWATER_15C


def check(p: "Particulars") -> None:
    """Stop with a clear message when an input cannot give a valid resistance (for example a
    displacement of 0 at a draft below the keel)."""
    for name, value, unit in (("L", p.L, "m"), ("B", p.B, "m"), ("T", p.T, "m"), ("volume", p.volume, "m³")):
        if not value > 0:
            raise ValueError(f"{name} is {value:.6g} {unit}: it must be above 0; check the draft and the hull bodies")
    if p.S is not None and not p.S > 0:
        raise ValueError(f"S is {p.S:.6g} m²: it must be above 0")
    for name, value in (("Cm", p.cm), ("Cwp", p.cwp), ("Cb", p.cb)):
        if not 0 < value <= 1 + 1e-9:
            raise ValueError(f"{name} is {value:.4f}: it must be above 0 and not above 1; check the hull and the draft")
    if p.TF < 0 or p.TA < 0:
        raise ValueError(f"the drafts at FP and AP ({p.TF:.4f} m, {p.TA:.4f} m) must not be below 0")
    if p.at < 0 or p.abt < 0 or p.sapp < 0:
        raise ValueError("AT, ABT and SAPP must not be below 0")


def speed_at_fn(L: float, fn: float) -> float:
    """The speed (kn) at a Froude number for a waterline length L (m)."""
    return fn * math.sqrt(G * L) / KNOT


def laminar_note(rn: float) -> list[str]:
    """A note when Rn is below ``RN_LAMINAR``."""
    if 0 < rn < RN_LAMINAR:
        return [f"Rn {rn / 1e6:.2f}·10⁶ is below {_num(RN_LAMINAR / 1e6)}·10⁶: the flow can be laminar on a large "
                "part of the hull, and ITTC-1957 is for turbulent flow"]
    return []


def holtrop_hull_notes(p: "Particulars") -> list[str]:
    """The notes on the hull form for Holtrop-Mennen: the proportions outside the limits table and
    a form factor that is too high."""
    vals = {"Cp": p.cp, "L/B": p.L / p.B, "B/T": p.B / p.T}
    notes = _range_notes(vals, HOLTROP_RANGE, "Holtrop-Mennen")
    k1 = p.k1
    if k1 > K1_MAX:
        notes.append(f"1+k1 = {k1:.3f} is above {_num(K1_MAX)}, the usual value of ships (T/L = {p.T / p.L:.3f}): "
                     "RF(1+k1) is probably too high")
    return notes


@dataclass
class Particulars:
    """The inputs of the Holtrop-Mennen method. L is the waterline length."""

    L: float                  # m, LWL
    B: float                  # m, BWL
    TF: float                 # m, draft at FP
    TA: float                 # m, draft at AP
    volume: float             # m³, moulded displacement volume
    lcb: float                # % of L, + forward of 0.5 L
    cm: float
    cwp: float
    S: float | None = None    # m², wetted area of the bare hull; None: Holtrop's formula
    abt: float = 0.0          # m², transverse bulb area at FP
    hb: float = 0.0           # m, height of the centre of ABT above the keel
    at: float = 0.0           # m², immersed transom area at zero speed
    sapp: float = 0.0         # m², wetted area of the appendages
    k2: float = 1.5           # 1+k2 of the appendages
    cstern: float = 0.0       # see STERN
    ie: float | None = None   # degrees, half-angle of entrance; None: Holtrop's formula
    rho: float = 1025.0       # kg/m³
    nu: float = NU_SEAWATER_15C  # m²/s
    lcf: float = 0.0          # % of L, + forward of 0.5 L (DSYHS)
    hulls: int = 1            # equal demihulls (a multihull): the values above are of one demihull

    @property
    def T(self) -> float:
        return (self.TF + self.TA) / 2

    @property
    def cb(self) -> float:
        return self.volume / (self.L * self.B * self.T)

    @property
    def cp(self) -> float:
        return self.cb / self.cm

    @property
    def lr(self) -> float:
        """Length of the run (m)."""
        cp = self.cp
        return self.L * (1 - cp + 0.06 * cp * self.lcb / (4 * cp - 1))

    @property
    def ie_formula(self) -> float:
        """Holtrop's estimate of the half-angle of entrance (degrees)."""
        L, B, cp = self.L, self.B, self.cp
        return 1 + 89 * math.exp(-(L / B) ** 0.80856 * (1 - self.cwp) ** 0.30484
                                 * (1 - cp - 0.0225 * self.lcb) ** 0.6367
                                 * (self.lr / B) ** 0.34574 * (100 * self.volume / L ** 3) ** 0.16302)

    @property
    def s_formula(self) -> float:
        """Holtrop's estimate of the wetted area of the bare hull (m²)."""
        L, B, T, cm, cb = self.L, self.B, self.T, self.cm, self.cb
        return (L * (2 * T + B) * math.sqrt(cm)
                * (0.453 + 0.4425 * cb - 0.2862 * cm - 0.003467 * B / T + 0.3696 * self.cwp)
                + 2.38 * self.abt / cb)

    @property
    def k1(self) -> float:
        """The form factor 1+k1 of the bare hull."""
        tl = self.T / self.L
        if tl > 0.05:
            c12 = tl ** 0.2228446
        elif tl > 0.02:
            c12 = 48.20 * (tl - 0.02) ** 2.078 + 0.479948
        else:
            c12 = 0.479948
        c13 = 1 + 0.003 * self.cstern
        cp = self.cp
        return c13 * (0.93 + c12 * (self.B / self.lr) ** 0.92497 * (0.95 - cp) ** -0.521448
                      * (1 - cp + 0.0225 * self.lcb) ** 0.6906)

    def as_dict(self) -> dict:
        d = asdict(self)
        d.update(T=self.T, cb=self.cb, cp=self.cp, lr=self.lr, k1=self.k1,
                 ie_formula=self.ie_formula, s_formula=self.s_formula)
        return d


@dataclass
class Row:
    """The resistance at one speed. Forces in kN, power in kW."""

    speed: float     # kn
    v: float         # m/s
    fn: float
    rn: float
    cf: float
    k1: float        # 1+k1
    rf: float        # frictional, the flat plate
    rapp: float      # appendages
    rw: float        # wave making and wave breaking
    rb: float        # bulbous bow near the surface
    rtr: float       # immersed transom
    ra: float        # model-ship correlation
    rt: float        # total
    pe: float        # effective power, kW
    ct: float        # RT / (0.5 rho V² S)
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


COLUMNS = [f for f in Row.__dataclass_fields__ if f != "notes"]


def holtrop_mennen(p: Particulars, speeds_kn: Sequence[float]) -> list[Row]:
    """The resistance components at each speed (kn), by Holtrop and Mennen (1982)."""
    check(p)
    if not p.cp < CP_MAX:
        raise ValueError(f"Cp is {p.cp:.3f}: Holtrop-Mennen is for ship forms with Cp below {CP_MAX}")
    hull_notes = holtrop_hull_notes(p)
    L, B, T, TF, V = p.L, p.B, p.T, p.TF, p.volume
    cp, cb, cm = p.cp, p.cb, p.cm
    S = p.S if p.S is not None else p.s_formula
    ie = p.ie if p.ie is not None else p.ie_formula
    k1 = p.k1
    rho, g = p.rho, G

    # Wave resistance: the speed-independent coefficients.
    bl = B / L
    c7 = 0.229577 * bl ** 0.33333 if bl < 0.11 else (bl if bl < 0.25 else 0.5 - 0.0625 * L / B)
    c1 = 2223105 * c7 ** 3.78613 * (T / B) ** 1.07961 * (90 - ie) ** -1.37565
    if p.abt > 0:
        c3 = 0.56 * p.abt ** 1.5 / (B * T * (0.31 * math.sqrt(p.abt) + TF - p.hb))
    else:
        c3 = 0.0
    c2 = math.exp(-1.89 * math.sqrt(c3))
    c5 = 1 - 0.8 * p.at / (B * T * cm)
    c16 = 8.07981 * cp - 13.8673 * cp ** 2 + 6.984388 * cp ** 3 if cp < 0.8 else 1.73014 - 0.7067 * cp
    m1 = 0.0140407 * L / T - 1.75254 * V ** (1 / 3) / L - 4.79323 * B / L - c16
    r = L ** 3 / V
    c15 = -1.69385 if r < 512 else (0.0 if r > 1727 else -1.69385 + (L / V ** (1 / 3) - 8) / 2.36)
    lam = 1.446 * cp - 0.03 * L / B if L / B < 12 else 1.446 * cp - 0.36
    # Model-ship correlation allowance.
    c4 = min(TF / L, 0.04)
    ca = 0.006 * (L + 100) ** -0.16 - 0.00205 + 0.003 * math.sqrt(L / 7.5) * cb ** 4 * c2 * (0.04 - c4)

    rows = []
    for kn in speeds_kn:
        v = kn * KNOT
        notes: list[str] = list(hull_notes)
        if v <= 0:
            rows.append(Row(kn, v, 0.0, 0.0, 0.0, k1, 0, 0, 0, 0, 0, 0, 0, 0, 0.0, notes))
            continue
        q = 0.5 * rho * v * v
        fn = v / math.sqrt(g * L)
        rn = v * L / p.nu
        cf = cf_ittc57(rn)
        rf = q * S * cf
        rapp = q * p.sapp * p.k2 * cf
        m2 = c15 * cp ** 2 * math.exp(-0.1 * fn ** -2)
        rw = c1 * c2 * c5 * V * rho * g * math.exp(m1 * fn ** -0.9 + m2 * math.cos(lam * fn ** -2))
        rb = 0.0
        if p.abt > 0:
            pb = 0.56 * math.sqrt(p.abt) / (TF - 1.5 * p.hb)
            fni = v / math.sqrt(g * (TF - p.hb - 0.25 * math.sqrt(p.abt)) + 0.15 * v * v)
            rb = 0.11 * math.exp(-3 * pb ** -2) * fni ** 3 * p.abt ** 1.5 * rho * g / (1 + fni ** 2)
        rtr = 0.0
        if p.at > 0:
            fnt = v / math.sqrt(2 * g * p.at / (B + B * p.cwp))
            rtr = q * p.at * (0.2 * (1 - 0.2 * fnt) if fnt < 5 else 0.0)
        ra = q * S * ca
        rt = rf * k1 + rapp + rw + rb + rtr + ra
        if fn > FN_MAX:
            notes.append(f"Fn {fn:.3f} is above {FN_MAX}: the 1982 wave resistance formula is outside its data")
            notes.append(f"Fn {FN_MAX} is {speed_at_fn(L, FN_MAX):.2f} kn at this LWL: speeds above it are extrapolated")
        if fn > FN_HUMP:
            notes.append(f"Fn {fn:.3f} is above {FN_HUMP}: the resistance hump, trim and sinkage are not in the method; "
                         "use planing for a planing form, else a tow test or CFD")
        notes += laminar_note(rn)
        rows.append(Row(speed=kn, v=v, fn=fn, rn=rn, cf=cf, k1=k1, rf=rf / 1e3, rapp=rapp / 1e3, rw=rw / 1e3,
                        rb=rb / 1e3, rtr=rtr / 1e3, ra=ra / 1e3, rt=rt / 1e3, pe=rt * v / 1e3,
                        ct=rt / (q * S), notes=notes))
    return rows


# -- other methods (RP-09, RP-10, phase 5 step R4) ------------------------------------------------

#: Keuning and Katgert (2008), Table 2: the upright residuary resistance of the bare canoe body,
#: DSYHS. Columns a0..a7 at Fn 0.15 to 0.75. Cross-read from three independent copies of the table.
DSYHS_FN = (0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75)
DSYHS_A = (
    (-0.0005, 0.0023, -0.0086, -0.0015, 0.0061, 0.0010, 0.0001, 0.0052),
    (-0.0003, 0.0059, -0.0064, 0.0070, 0.0014, 0.0013, 0.0005, -0.0020),
    (-0.0002, -0.0156, 0.0031, -0.0021, -0.0070, 0.0148, 0.0010, -0.0043),
    (-0.0009, 0.0016, 0.0337, -0.0285, -0.0367, 0.0218, 0.0015, -0.0172),
    (-0.0026, -0.0567, 0.0446, -0.1091, -0.0707, 0.0914, 0.0021, -0.0078),
    (-0.0064, -0.4034, -0.1250, 0.0273, -0.1341, 0.3578, 0.0045, 0.1115),
    (-0.0218, -0.5261, -0.2945, 0.2485, -0.2428, 0.6293, 0.0081, 0.2086),
    (-0.0388, -0.5986, -0.3038, 0.6033, -0.0430, 0.8332, 0.0106, 0.1336),
    (-0.0347, -0.4764, -0.2361, 0.8726, 0.4219, 0.8990, 0.0096, -0.2272),
    (-0.0361, 0.0037, -0.2960, 0.9661, 0.6123, 0.7534, 0.0100, -0.3352),
    (0.0008, 0.3728, -0.3667, 1.3957, 1.0343, 0.3230, 0.0072, -0.4632),
    (0.0108, -0.1238, -0.2026, 1.1282, 1.1836, 0.4973, 0.0038, -0.4477),
    (0.1023, 0.7726, 0.5040, 1.7867, 2.1934, -1.5479, -0.0115, -0.0977),
)
#: The ranges of the DSYHS models (Keuning and Katgert 2008, Table 1).
DSYHS_RANGE = {"Cp": (0.52, 0.60), "Cm": (0.65, 0.78), "L/B": (2.73, 5.00), "B/Tc": (2.46, 19.38),
               "L/vol^(1/3)": (4.34, 8.50), "LCB from FP / L": (0.50, 0.56)}

#: Van Oortmerssen (1971), Table II: d[i][j] for C1..C4 (rows: constant, lcb, lcb², Cp, Cp², L/B,
#: (L/B)², Cwl, Cwl², B/T, (B/T)², Cm). As in the open-source Hullform program (oortme.c).
OORTMERSSEN_D = (
    (79.32134, 6714.88397, -908.44371, 3012.14549),
    (-0.09287, 19.83000, 2.52704, 2.71437),
    (-0.00209, 2.66997, -0.35794, 0.25521),
    (-246.45896, -19662.02400, 755.18660, -9198.80840),
    (187.13664, 14099.90400, -48.93952, 6886.60416),
    (-1.42893, 137.33613, 9.86873, -159.92694),
    (0.11898, -13.36938, -0.77652, 16.23621),
    (0.15727, -4.49852, 3.79020, -0.82014),
    (-0.00064, 0.02100, -0.01879, 0.00225),
    (-2.52862, 216.44923, -9.24399, 236.37970),
    (0.50619, -35.07602, 1.28571, -44.17820),
    (1.62851, -128.72535, 250.64910, 207.25580),
)
#: The ranges of van Oortmerssen's data.
OORTMERSSEN_RANGE = {"L": (8.0, 80.0), "volume": (5.0, 3000.0), "L/B": (3.0, 6.2), "B/T": (1.9, 4.0),
                     "Cp": (0.50, 0.73), "Cm": (0.70, 0.97), "lcb": (-7.0, 2.8), "iE": (10.0, 46.0)}
#: Van Oortmerssen's roughness allowance on CF.
OORTMERSSEN_CA = 0.00035
OORTMERSSEN_FN_MAX = 0.5


def _num(x: float) -> str:
    """A number as Rust prints an f64 (4.0 is "4"), so that the plugin's notes are the same."""
    t = repr(float(x))
    return t[:-2] if t.endswith(".0") else t


def _range_notes(values: dict, ranges: dict, method: str) -> list[str]:
    return [f"{k} = {values[k]:.3f} is outside the {method} data ({_num(lo)} to {_num(hi)})"
            for k, (lo, hi) in ranges.items() if not lo - 1e-9 <= values[k] <= hi + 1e-9]


def dsyhs_rr(p: Particulars, fn: float) -> tuple[float, list[str]]:
    """The DSYHS residuary resistance (N) of the canoe body at Fn, by linear interpolation in
    Table 2 of Keuning and Katgert (2008)."""
    notes = []
    L, B, T, V = p.L, p.B, p.T, p.volume
    x = (0.5 - p.lcb / 100, p.cp, V ** (2 / 3) / (p.cwp * L * B), B / L,
         (0.5 - p.lcb / 100) / (0.5 - p.lcf / 100), B / T, p.cm)

    def poly(a):
        return a[0] + V ** (1 / 3) / L * sum(ai * xi for ai, xi in zip(a[1:], x))

    f = fn
    if fn > DSYHS_FN[-1]:
        notes.append(f"Fn {fn:.3f} is above {DSYHS_FN[-1]}: RR of Fn {DSYHS_FN[-1]} is used")
        f = DSYHS_FN[-1]
    if f < DSYHS_FN[0]:
        r = poly(DSYHS_A[0]) * f / DSYHS_FN[0]
    else:
        i = min(int((f - DSYHS_FN[0]) / 0.05 + 1e-9), len(DSYHS_FN) - 2)
        u = (f - DSYHS_FN[i]) / 0.05
        r = (1 - u) * poly(DSYHS_A[i]) + u * poly(DSYHS_A[i + 1])
    if r < 0:
        notes.append(f"Fn {fn:.3f}: the DSYHS polynomial gives RR below 0; 0 is used")
        r = 0.0
    return r * p.rho * G * V, notes


def dsyhs(p: Particulars, speeds_kn: Sequence[float]) -> list[Row]:
    """Bare canoe body resistance of a sailing yacht, upright, by the DSYHS (Keuning and Katgert
    2008): RF by ITTC-1957 at 0.7 LWL with no form factor, plus RR. The hull bodies are the
    canoe body; a keel and a rudder are appendages (their friction, with 1+k2)."""
    check(p)
    S = p.S if p.S is not None else p.s_formula
    vals = {"Cp": p.cp, "Cm": p.cm, "L/B": p.L / p.B, "B/Tc": p.B / p.T,
            "L/vol^(1/3)": p.L / p.volume ** (1 / 3), "LCB from FP / L": 0.5 - p.lcb / 100}
    hull_notes = _range_notes(vals, DSYHS_RANGE, "DSYHS")
    rows = []
    for kn in speeds_kn:
        v = kn * KNOT
        if v <= 0:
            rows.append(Row(kn, v, 0.0, 0.0, 0.0, 1.0, 0, 0, 0, 0, 0, 0, 0, 0, 0.0, list(hull_notes)))
            continue
        q = 0.5 * p.rho * v * v
        fn = v / math.sqrt(G * p.L)
        rn = v * 0.7 * p.L / p.nu
        cf = cf_ittc57(rn)
        rf = q * S * cf
        rapp = q * p.sapp * p.k2 * cf
        rr, notes = dsyhs_rr(p, fn)
        notes += laminar_note(rn)
        rt = rf + rapp + rr
        rows.append(Row(speed=kn, v=v, fn=fn, rn=rn, cf=cf, k1=1.0, rf=rf / 1e3, rapp=rapp / 1e3, rw=rr / 1e3,
                        rb=0.0, rtr=0.0, ra=0.0, rt=rt / 1e3, pe=rt * v / 1e3, ct=rt / (q * S),
                        notes=hull_notes + notes))
    return rows


def oortmerssen(p: Particulars, speeds_kn: Sequence[float]) -> list[Row]:
    """Resistance of small ships (tugs, trawlers, coasters) by van Oortmerssen, "A power
    prediction method and its application to small ships", International Shipbuilding Progress
    18, 1971: RR from the regression, RF by ITTC-1957 with CA = 0.00035 (in RA). L is LWL."""
    check(p)
    S = p.S if p.S is not None else p.s_formula
    ie = p.ie if p.ie is not None else p.ie_formula
    L, B, T, cp = p.L, p.B, p.T, p.cp
    cwl = ie * L / B
    x = (1.0, p.lcb, p.lcb ** 2, cp, cp ** 2, L / B, (L / B) ** 2, cwl, cwl ** 2, B / T, (B / T) ** 2, p.cm)
    c = [sum(OORTMERSSEN_D[k][i] * x[k] for k in range(12)) * 1e-3 for i in range(4)]
    m = 0.14347 * cp ** -2.1976
    vals = {"L": L, "volume": p.volume, "L/B": L / B, "B/T": B / T, "Cp": cp, "Cm": p.cm, "lcb": p.lcb, "iE": ie}
    hull_notes = _range_notes(vals, OORTMERSSEN_RANGE, "van Oortmerssen")
    rows = []
    for kn in speeds_kn:
        v = kn * KNOT
        if v <= 0:
            rows.append(Row(kn, v, 0.0, 0.0, 0.0, 1.0, 0, 0, 0, 0, 0, 0, 0, 0, 0.0, list(hull_notes)))
            continue
        q = 0.5 * p.rho * v * v
        fn = v / math.sqrt(G * L)
        rn = v * L / p.nu
        cf = cf_ittc57(rn)
        f2 = fn ** -2
        rr = p.rho * G * p.volume * (c[0] * math.exp(-m * f2 / 9)
                                     + math.exp(-m * f2) * (c[1] + c[2] * math.sin(f2) + c[3] * math.cos(f2)))
        rf = q * S * cf
        ra = q * S * OORTMERSSEN_CA
        rapp = q * p.sapp * p.k2 * cf
        rt = rf + rapp + rr + ra
        notes = list(hull_notes)
        if fn > OORTMERSSEN_FN_MAX:
            notes.append(f"Fn {fn:.3f} is above {OORTMERSSEN_FN_MAX}: outside the van Oortmerssen data")
        notes += laminar_note(rn)
        rows.append(Row(speed=kn, v=v, fn=fn, rn=rn, cf=cf, k1=1.0, rf=rf / 1e3, rapp=rapp / 1e3, rw=rr / 1e3,
                        rb=0.0, rtr=0.0, ra=ra / 1e3, rt=rt / 1e3, pe=rt * v / 1e3, ct=rt / (q * S), notes=notes))
    return rows


#: The resistance methods by name. ``rw`` is the residuary resistance for DSYHS and van Oortmerssen.
METHODS = {"holtrop": holtrop_mennen, "dsyhs": dsyhs, "oortmerssen": oortmerssen}
METHOD_NAMES = {"holtrop": "Holtrop and Mennen (1982), ITTC-1957",
                "dsyhs": "DSYHS, Keuning and Katgert (2008), ITTC-1957 at 0.7 LWL",
                "oortmerssen": "van Oortmerssen (1971), ITTC-1957 + 0.00035"}


def speed_marks(cruise: float | None, top: float | None) -> list[tuple[str, float]]:
    """The marked speeds: ("Cruise", kn) and ("Top", kn), for the ones above 0."""
    return [(n, v) for n, v in (("Cruise", cruise), ("Top", top)) if v and v > 0]


def with_marks(speeds_kn: Sequence[float], marks: Sequence[tuple[str, float]]) -> list[float]:
    """The speeds with the marked speeds added, in order."""
    out = list(speeds_kn)
    for _, s in marks:
        if not any(abs(x - s) < 1e-9 for x in out):
            out.append(s)
    return sorted(out)


def marked_points(rows: Sequence, marks: Sequence[tuple[str, float]], keys: Sequence[str],
                  notes: list[str] | None = None) -> list[dict]:
    """The rows at the marked speeds: {name, speed, and ``keys`` of the row}. A marked speed with
    no row (left out above the hull speed) gives a note in ``notes``."""
    out = []
    for name, s in marks:
        row = next((r for r in rows if abs(r.speed - s) < 1e-9), None)
        if row is None:
            if notes is not None:
                notes.append(f"the {name.lower()} speed {s:g} kn has no result")
            continue
        out.append({"name": name, "speed": s, **{k: getattr(row, k) for k in keys}})
    return out


HULL_SPEED_RATIO = 1.34  # kn per √(LWL in ft): the classic hull speed, Fn 0.40


def hull_speed(lwl: float) -> float:
    """kn, the hull speed 1.34 √LWL (LWL in ft) of the waterline length ``lwl`` (m)."""
    return HULL_SPEED_RATIO * math.sqrt(lwl / 0.3048)


def up_to_hull_speed(speeds_kn: Sequence[float], lwl: float) -> tuple[list[float], float, list[str]]:
    """The speeds not above the hull speed. When speeds are left out, the hull speed becomes the
    last speed. Also gives the hull speed (kn) and a note when speeds are left out."""
    vh = round(hull_speed(lwl), 2)
    kept = [v for v in speeds_kn if v <= vh + 1e-9]
    gone = [v for v in speeds_kn if v > vh + 1e-9]
    if gone and (not kept or max(kept) < vh - 1e-6):
        kept.append(vh)
    notes = [f"speeds above the hull speed {vh:.2f} kn (1.34 √LWL ft) are left out"] if gone else []
    return kept, vh, notes


def resistance(p: Particulars, speeds_kn: Sequence[float], method: str = "holtrop") -> list[Row]:
    if method not in METHODS:
        raise ValueError(f"method: one of {', '.join(METHODS)}")
    rows = METHODS[method](p, speeds_kn)
    if p.hulls > 1:
        # A multihull: the forces and powers of all demihulls (CT does not change).
        for r in rows:
            for k in FORCE_KEYS:
                setattr(r, k, getattr(r, k) * p.hulls)
    return rows


#: The force and power columns of a row.
FORCE_KEYS = ("rf", "rapp", "rw", "rb", "rtr", "ra", "rt", "pe")
#: Demihull volumes that differ by more than this fraction are not "equal" (``demihulls``).
DEMIHULL_TOL = 0.02


def demihulls(p: Particulars, parts: Sequence[tuple[float, float, float]]) -> tuple[Particulars, list[str]]:
    """The particulars of one demihull when the hull below the waterline is in separate parts side
    by side (a catamaran or a trimaran of equal hulls). ``parts``: (y min, y max, volume) of the
    pieces below the waterplane, y in m. Parts that overlap in y are one hull. With one hull,
    ``p`` does not change. With equal hulls (volumes within 2 %): B is the breadth of one hull and
    the volume, S, Am, Awp, ABT, AT and SAPP are divided by the number of hulls; ``hulls`` is
    that number, and ``resistance`` multiplies the forces by it. There is no interference term.
    iE comes from Holtrop's formula: the half-breadths of ``offsets`` are from the centreplane."""
    groups: list[list[float]] = []
    for lo, hi, vol in sorted(parts):
        if groups and lo <= groups[-1][1] + 1e-6:
            groups[-1][1] = max(groups[-1][1], hi)
            groups[-1][2] += vol
        else:
            groups.append([lo, hi, vol])
    n = len(groups)
    if n == 1:
        return p, []
    vols = [g[2] for g in groups]
    if max(vols) > (1 + DEMIHULL_TOL) * min(vols):
        return p, [f"the hull has {n} separate parts below the waterline with unequal volumes: the resistance "
                   f"is for one hull of breadth {p.B:.3f} m, which is not correct for a multihull"]
    b = sum(g[1] - g[0] for g in groups) / n
    am, awp = p.cm * p.B * p.T, p.cwp * p.L * p.B
    q = replace(p, B=b, volume=p.volume / n, cm=am / n / (b * p.T), cwp=awp / n / (p.L * b),
                S=p.S / n if p.S is not None else None, abt=p.abt / n, at=p.at / n, sapp=p.sapp / n, hulls=n, ie=None)
    centres = [(g[0] + g[1]) / 2 for g in groups]
    spacing = (centres[-1] - centres[0]) / (n - 1)
    return q, [f"a multihull of {n} equal hulls ({spacing:.3f} m apart, centre to centre): the resistance is "
               f"{n} × that of one demihull (B {b:.3f} m), with no interference between the hulls; the true "
               f"resistance can be higher or lower, check it with CFD or a tow test; iE is from Holtrop's formula"]


#: The worked example of the 1982 paper (single screw, 25 kn). Gate V-06.
EXAMPLE_1982 = Particulars(
    L=205.0, B=32.0, TF=10.0, TA=10.0, volume=37500.0, lcb=-0.75, cm=0.98, cwp=0.75,
    abt=20.0, hb=4.0, at=16.0, sapp=50.0, k2=1.5, cstern=10.0, ie=12.08,
)
#: The results that the paper prints for the example at 25 kn (kN, kW, m², degrees).
EXAMPLE_1982_RESULTS = {"S": 7381.45, "lr": 81.385, "ie_formula": 12.08, "rf": 869.63, "rapp": 8.83,
                        "rw": 557.11, "rb": 0.049, "rtr": 0.0, "ra": 221.98, "rt": 1793.26, "pe": 23063.0}


# -- measurement on the B-rep (RP-03) ---------------------------------------------------------

@dataclass
class Measured:
    """What ``measure`` found, in m, m² and degrees, with how it found it."""

    particulars: Particulars
    x_ap: float               # m, aft end of the waterline (ship frame)
    x_fp: float               # m, forward end of the waterline
    ie_fit: list[float]       # m from FP, the stations of the iE fit
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"particulars": self.particulars.as_dict(), "x_ap": self.x_ap, "x_fp": self.x_fp,
                "ie_fit": self.ie_fit, "notes": self.notes}


#: The iE fit uses half-breadths from 1 % to 5 % of LWL aft of FP: this skips the local shape at the stem.
IE_FIT = (0.01, 0.02, 0.03, 0.04, 0.05)


def _section(cad: Cad, frame, pieces, x: float, normal: np.ndarray, notes: list[str]) -> tuple[float, float]:
    """Area (mm²) and centroid height (mm) of the section of the pieces at ``x`` (mm). A piece
    that ends on the plane gives its end face; a piece that crosses the plane is cut."""
    fwd = frame.fwd
    area = moment = 0.0
    for b in pieces:
        bx0, bx1 = _ship_extent(frame, [b], 0)
        faces = []
        if bx0 + ON_PLANE < x < bx1 - ON_PLANE:
            for piece in _split_at(cad, frame, b.name, frame.to_model([x, 0.0, 0.0]), fwd, notes):
                faces += _faces_on_plane(cad, frame, piece, 0, x, fwd)
        elif abs(bx0 - x) <= ON_PLANE:
            faces += _faces_on_plane(cad, frame, b.name, 0, x, -fwd)
        elif abs(bx1 - x) <= ON_PLANE:
            faces += _faces_on_plane(cad, frame, b.name, 0, x, fwd)
        for f in faces:
            area += f.area
            moment += f.area * frame.to_ship(f.centroid)[2]
    return area, (moment / area if area else 0.0)


def _wetted(cad: Cad, frame, bodies: Sequence[str], T: float, notes: list[str]) -> float:
    """Wetted area (mm²) of bodies below the waterplane z = T (mm), the waterplane faces excluded."""
    up = frame.upv
    total = 0.0
    measured = cad.measure(list(bodies))
    for name, b in measured.items():
        lo, hi = _ship_z_range(frame, b)
        if hi <= T:
            total += b.area
        elif lo < T:
            for piece, pb in cad.measure(_split_at(cad, frame, name, frame.to_model([0.0, 0.0, T]), up, notes)).items():
                if _ship_z_range(frame, pb)[1] <= T + CUT_TOL:
                    total += pb.area - sum(f.area for f in _faces_on_plane(cad, frame, piece, 2, T, up, CUT_TOL))
    return total


@with_openings
def measure(cad: Cad, hull: Hull, draft_m: float, *, cstern: float = 0.0, appendages: Sequence[str] = (),
            k2: float = 1.5, sapp: float | None = None) -> Measured:
    """The Holtrop-Mennen inputs of the hull upright at an even-keel draft (m).

    - L, B, volume, LCB, Cm, Cwp and S come from ``hydrostatics.upright``.
    - x_ap and x_fp are the ends of the waterline. LCB is in % of L from its middle.
    - AT is the area, below the waterplane, of the hull's faces on the aft end plane of the
      waterline's hull pieces (a transom normal to x). A raked or a pointed stern gives 0.
    - ABT and hB are the area and centroid height of the section at x_fp of the hull pieces
      that go forward of it (a bulb). With no bulb, ABT is 0.
    - iE is the angle of a least-squares line through the half-breadths of the waterline at
      1 % to 5 % of LWL aft of x_fp (``IE_FIT``).
    - SAPP is the wetted area of the appendage bodies, or the value given.
    """
    from .offsets import offsets

    frame = hull.frame
    up = frame.upv
    (row,) = upright(cad, hull, [draft_m])
    notes = list(row.notes)
    T = draft_m / MM
    with cad.scratch() as scr:
        whole = cad.measure(hull.bodies)
        pieces: list[str] = []
        for body in hull.bodies:
            lo, hi = _ship_z_range(frame, whole[body])
            if hi <= T:
                pieces.append(body)
            elif lo < T:
                pieces += _split_at(cad, frame, body, frame.to_model([0.0, 0.0, T]), up, notes)
        sub = [b for b in cad.measure(pieces).values() if _ship_z_range(frame, b)[1] <= T + CUT_TOL]
        # The waterline's ends: the extent of thin prisms on the waterplane faces (a bulb that
        # goes forward of the waterline is in the same piece, so the piece's box is not enough).
        wl, slabs = [], []
        for b in sub:
            faces = _faces_on_plane(cad, frame, b.name, 2, T, up, CUT_TOL)
            if faces:
                wl.append(b)
                slabs += [cad.extrude_face(b.name, f.point, 1.0, scr.name("wl")) for f in faces]
        x_ap, x_fp = _ship_extent(frame, list(cad.measure(slabs).values()), 0)
        # Transom: faces on the aft end plane of the waterline pieces, normal aft.
        at = sum(f.area for b in wl if abs(_ship_extent(frame, [b], 0)[0] - x_ap) <= ON_PLANE
                 for f in _faces_on_plane(cad, frame, b.name, 0, x_ap, -frame.fwd))
        # Bulb: the section at FP of the pieces that go forward of it.
        ahead = [b for b in sub if _ship_extent(frame, [b], 0)[1] > x_fp + ON_PLANE]
        abt, hb = _section(cad, frame, ahead, x_fp, frame.fwd, notes) if ahead else (0.0, 0.0)
        s_app = _wetted(cad, frame, appendages, T, notes) * MM2 if appendages and sapp is None else (sapp or 0.0)
    lwl = (x_fp - x_ap)
    if abs(lwl * MM - row.lwl) > 1e-3:
        notes.append(f"the waterline ends give LWL {lwl * MM:.3f} m, the hydrostatics {row.lwl:.3f} m")
    xs = [x_fp - k * lwl for k in IE_FIT]
    off = offsets(cad, hull, xs, [T])
    hbr = off.hb[:, 0]
    slope = -np.polyfit(np.array(xs), hbr, 1)[0]   # half-breadth grows aft
    ie = math.degrees(math.atan(max(slope, 0.0)))
    if slope <= 0:
        notes.append("the waterline does not narrow toward the bow near FP: iE is 0; give iE or use the formula")
    x_mid = (x_ap + x_fp) / 2
    rho = hull.density * 1000
    parts = [(*(v * MM for v in _ship_extent(frame, [b], 1)), b.volume) for b in sub]
    p = Particulars(
        L=row.lwl, B=row.bwl, TF=draft_m, TA=draft_m, volume=row.volume,
        lcb=(row.lcb - x_mid * MM) / row.lwl * 100, lcf=(row.lcf - x_mid * MM) / row.lwl * 100,
        cm=row.cm, cwp=row.cwp, S=row.wsa,
        abt=abt * MM2, hb=hb * MM, at=at * MM2, sapp=s_app, k2=k2, cstern=cstern, ie=ie,
        rho=rho, nu=viscosity(hull.density),
    )
    p, extra = demihulls(p, parts)
    if p.hulls > 1:
        notes = [n for n in notes if not n.startswith("the waterline does not narrow")]
    notes += extra
    return Measured(p, x_ap=x_ap * MM, x_fp=x_fp * MM, ie_fit=[k * lwl * MM for k in IE_FIT], notes=notes)


@dataclass
class Afloat:
    """The floating position of a loading condition, for the resistance (m, degrees)."""

    condition: str
    displacement: float
    draft_ap: float
    draft_fp: float
    trim: float
    heel: float

    @property
    def mean(self) -> float:
        return (self.draft_ap + self.draft_fp) / 2

    def as_dict(self) -> dict:
        return {**asdict(self), "mean": self.mean}


#: Above this heel (degrees) the condition gets a note: the method is for the upright hull.
HEEL_NOTE = 0.5


def afloat(cad: Cad, hull: Hull, loading, condition: str) -> Afloat:
    """The free-floating position (HS-05) of a loading condition (KG with the free-surface moment)."""
    from .stability import equilibrium

    c = loading.evaluate(cad, hull, condition)
    f = equilibrium(cad, hull, c.displacement, c.lcg, c.tcg, c.kg_fluid, gm=False)
    return Afloat(condition, f.displacement, f.draft_ap, f.draft_fp, f.trim, f.heel)


def at_condition(cad: Cad, hull: Hull, fl: Afloat, **kw) -> Measured:
    """The inputs of the hull at a floating position: the hull is measured upright at the mean
    draft, and TF and TA are the drafts at FP and AP. A heel is left out (with a note)."""
    m = measure(cad, hull, fl.mean, **kw)
    m.particulars = replace(m.particulars, TF=fl.draft_fp, TA=fl.draft_ap)
    if abs(fl.heel) > HEEL_NOTE:
        m.notes.append(f"the condition heels {fl.heel:.2f}°: the resistance is for the upright hull")
    return m


def with_formulas(p: Particulars, ie: bool = False, s: bool = False) -> Particulars:
    """The particulars with Holtrop's formula for iE and/or S in place of the measured values."""
    return replace(p, ie=None if ie else p.ie, S=None if s else p.S)
