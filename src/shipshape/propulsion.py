"""Propulsion: from the effective power to the power at the engine (spec RP-05 to RP-08, phase 5
step R3).

- ``holtrop_factors``: the wake fraction w, the thrust deduction t and the relative rotative
  efficiency ηR of Holtrop and Mennen (1982) for single screw ships with a conventional stern,
  and for twin screw ships.
- ``kt_kq``: the open-water thrust and torque coefficients of the Wageningen B-series, the
  polynomials of Oosterveld and van Oossanen (1975), Rn = 2·10⁶. ``scale_correction`` gives the
  full-scale values of the 1982 paper (the ITTC-1978 blade drag correction, kp = 30 µm).
- ``keller``: the smallest blade area ratio AE/A0 against cavitation, by Keller.
- ``propulsion``: the operating point of the propellers at each speed of a resistance table:
  J, KT, KQ, η0, ηD, rpm, thrust, torque, PD, PS and PB. With fuel data: the fuel use, the
  endurance and the range at each speed.

A propeller has a fixed pitch. Give P/D, or give the rpm at the design speed and ``propulsion``
finds the P/D, or give neither and it takes the P/D with the highest η0 at the design speed.

Gate V-06 checks w, t, ηR, the Keller AE/A0 and η0 against the worked example of the 1982
paper (``EXAMPLE_1982_PROPELLER``, ``EXAMPLE_1982_PROPULSION``).

Units: m, kN, kW, t. Speeds are in knots on input.
"""

from __future__ import annotations

import math
from pathlib import Path
from dataclasses import asdict, dataclass, field
from typing import Sequence

from .resistance import G, KNOT, Particulars, Row

#: p0 − pv for sea water at 15 °C (N/m²), the 1982 paper.
P0_MINUS_PV = 99047.0
#: The roughness of the propeller blades (m), ITTC-1978.
KP = 30e-6
#: The limits of the B-series data: Z, AE/A0 and P/D.
Z_RANGE = (2, 7)
EAR_RANGE = (0.30, 1.05)
PD_RANGE = (0.5, 1.4)

# Oosterveld and van Oossanen (1975), Table A1 of DTIC ADA455497: C, s (J), t (P/D), u (AE/A0), v (Z).
KT_TERMS = (
    (8.80496e-03, 0, 0, 0, 0), (-2.04554e-01, 1, 0, 0, 0), (1.66351e-01, 0, 1, 0, 0),
    (1.58114e-01, 0, 2, 0, 0), (-1.47581e-01, 2, 0, 1, 0), (-4.81497e-01, 1, 1, 1, 0),
    (4.15437e-01, 0, 2, 1, 0), (1.44043e-02, 0, 0, 0, 1), (-5.30054e-02, 2, 0, 0, 1),
    (1.43481e-02, 0, 1, 0, 1), (6.06826e-02, 1, 1, 0, 1), (-1.25894e-02, 0, 0, 1, 1),
    (1.09689e-02, 1, 0, 1, 1), (-1.33698e-01, 0, 3, 0, 0), (6.38407e-03, 0, 6, 0, 0),
    (-1.32718e-03, 2, 6, 0, 0), (1.68496e-01, 3, 0, 1, 0), (-5.07214e-02, 0, 0, 2, 0),
    (8.54559e-02, 2, 0, 2, 0), (-5.04475e-02, 3, 0, 2, 0), (1.04650e-02, 1, 6, 2, 0),
    (-6.48272e-03, 2, 6, 2, 0), (-8.41728e-03, 0, 3, 0, 1), (1.68424e-02, 1, 3, 0, 1),
    (-1.02296e-03, 3, 3, 0, 1), (-3.17791e-02, 0, 3, 1, 1), (1.86040e-02, 1, 0, 2, 1),
    (-4.10798e-03, 0, 2, 2, 1), (-6.06848e-04, 0, 0, 0, 2), (-4.98190e-03, 1, 0, 0, 2),
    (2.59830e-03, 2, 0, 0, 2), (-5.60528e-04, 3, 0, 0, 2), (-1.63652e-03, 1, 2, 0, 2),
    (-3.28787e-04, 1, 6, 0, 2), (1.16502e-04, 2, 6, 0, 2), (6.90904e-04, 0, 0, 1, 2),
    (4.21749e-03, 0, 3, 1, 2), (5.65229e-05, 3, 6, 1, 2), (-1.46564e-03, 0, 3, 2, 2),
)
KQ_TERMS = (
    (3.79368e-03, 0, 0, 0, 0), (8.86523e-03, 2, 0, 0, 0), (-3.22410e-02, 1, 1, 0, 0),
    (3.44778e-03, 0, 2, 0, 0), (-4.08811e-02, 0, 1, 1, 0), (-1.08009e-01, 1, 1, 1, 0),
    (-8.85381e-02, 2, 1, 1, 0), (1.88561e-01, 0, 2, 1, 0), (-3.70871e-03, 1, 0, 0, 1),
    (5.13696e-03, 0, 1, 0, 1), (2.09449e-02, 1, 1, 0, 1), (4.74319e-03, 2, 1, 0, 1),
    (-7.23408e-03, 2, 0, 1, 1), (4.38388e-03, 1, 1, 1, 1), (-2.69403e-02, 0, 2, 1, 1),
    (5.58082e-02, 3, 0, 1, 0), (1.61886e-02, 0, 3, 1, 0), (3.18086e-03, 1, 3, 1, 0),
    (1.58960e-02, 0, 0, 2, 0), (4.71729e-02, 1, 0, 2, 0), (1.96283e-02, 3, 0, 2, 0),
    (-5.02782e-02, 0, 1, 2, 0), (-3.00550e-02, 3, 1, 2, 0), (4.17122e-02, 2, 2, 2, 0),
    (-3.97722e-02, 0, 3, 2, 0), (-3.50024e-03, 0, 6, 2, 0), (-1.06854e-02, 3, 0, 0, 1),
    (1.10903e-03, 3, 3, 0, 1), (-3.13912e-04, 0, 6, 0, 1), (3.58950e-03, 3, 0, 1, 1),
    (-1.42121e-03, 0, 6, 1, 1), (-3.83637e-03, 1, 0, 2, 1), (1.26803e-02, 0, 2, 2, 1),
    (-3.18278e-03, 2, 3, 2, 1), (3.34268e-03, 0, 6, 2, 1), (-1.83491e-03, 1, 1, 0, 2),
    (1.12451e-04, 3, 2, 0, 2), (-2.97228e-05, 3, 6, 0, 2), (2.69551e-04, 1, 0, 1, 2),
    (8.32650e-04, 2, 0, 1, 2), (1.55334e-03, 0, 2, 1, 2), (3.02683e-04, 0, 6, 1, 2),
    (-1.84300e-04, 0, 0, 2, 2), (-4.25399e-04, 0, 3, 2, 2), (8.69243e-05, 3, 3, 2, 2),
    (-4.65900e-04, 0, 6, 2, 2), (5.54194e-05, 1, 6, 2, 2),
)


def _poly(terms, J: float, pd: float, ear: float, z: float) -> float:
    return sum(c * J ** s * pd ** t * ear ** u * z ** v for c, s, t, u, v in terms)


def kt_kq(J: float, pd: float, ear: float, z: int) -> tuple[float, float]:
    """KT and KQ of a B-series propeller in open water (model scale, Rn = 2·10⁶)."""
    return _poly(KT_TERMS, J, pd, ear, z), _poly(KQ_TERMS, J, pd, ear, z)


def scale_correction(pd: float, ear: float, z: int, D: float) -> tuple[float, float]:
    """ΔKT and ΔKQ from model to full scale (the 1982 paper, after ITTC-1978): KT ship = KT − ΔKT,
    KQ ship = KQ − ΔKQ. The blade section at 0.75 R has the chord and thickness of the B-series."""
    c = 2.073 * ear * D / z
    tc = (0.0185 - 0.00125 * z) * D / c
    dcd = (2 + 4 * tc) * (0.003605 - (1.89 + 1.62 * math.log10(c / KP)) ** -2.5)
    return dcd * 0.3 * pd * c * z / D, dcd * 0.25 * c * z / D


def keller(thrust_kN: float, D: float, z: int, h: float, k: float, rho: float = 1025.0) -> float:
    """The smallest AE/A0 against cavitation, by Keller. thrust: one propeller; h: immersion of
    the shaft centre below the waterline (m); k: 0.2 for single screw, 0 to 0.1 for twin screw."""
    return (1.3 + 0.3 * z) * thrust_kN * 1e3 / (D * D * (P0_MINUS_PV + rho * G * h)) + k


@dataclass
class Propeller:
    """The propellers of the ship: ``count`` equal B-series propellers (1 or 2)."""

    D: float                       # m
    Z: int = 4
    count: int = 1                 # 1: single screw, conventional stern; 2: twin screw
    hub: float | None = None       # m, shaft centre above the baseline; None: D/2 + 0.2 m (V-06 clearance)
    ear: float | None = None       # AE/A0; None: Keller at the design speed
    pd: float | None = None        # P/D; None: from rpm, or the highest η0
    rpm: float | None = None       # at the design speed, when pd is None
    keller_k: float | None = None  # None: 0.2 single screw, 0.1 twin screw
    eta_s: float = 0.99            # shaft (bearings, seals)
    eta_g: float = 1.0             # gearbox, or the electric drive (motor, converter)
    scale: bool = True             # full-scale correction of KT and KQ

    def __post_init__(self) -> None:
        if self.count not in (1, 2):
            raise ValueError("count: 1 (single screw) or 2 (twin screw)")
        if self.D <= 0:
            raise ValueError("D must be above 0")

    @property
    def hub_height(self) -> float:
        return self.hub if self.hub is not None else self.D / 2 + 0.2

    @property
    def k(self) -> float:
        return self.keller_k if self.keller_k is not None else (0.2 if self.count == 1 else 0.1)


@dataclass
class Fuel:
    """The data for the fuel use and the range."""

    mass: float                    # t, fuel on board
    sfc: float = 210.0             # g/kWh at PB
    reserve: float = 10.0          # % of the fuel that is not used
    aux_kw: float = 0.0            # kW, other loads on the same fuel (hotel, pumps)
    margin: float = 15.0           # % sea margin on PB for the range


@dataclass
class Factors:
    w: float
    t: float
    etar: float


def holtrop_factors(p: Particulars, row: Row, prop: Propeller, pd: float, ear: float) -> Factors:
    """w, t and ηR of the 1982 paper at one speed (w changes with CV)."""
    L, B, T, TA = p.L, p.B, p.T, p.TA
    cb, cp, lcb, D = p.cb, p.cp, p.lcb, prop.D
    ca = row.ra / row.rf * row.cf if row.rf > 0 else 0.0
    cv = row.k1 * row.cf + ca
    if prop.count == 2:
        w = 0.3095 * cb + 10 * cv * cb - 0.23 * D / math.sqrt(B * T)
        t = 0.325 * cb - 0.1885 * D / math.sqrt(B * T)
        etar = 0.9737 + 0.111 * (cp - 0.0225 * lcb) - 0.06325 * pd
        return Factors(w, t, etar)
    S = p.S if p.S is not None else p.s_formula
    cs = p.cstern
    c8 = B * S / (L * D * TA) if B / TA < 5 else S * (7 * B / TA - 25) / (L * D * (B / TA - 3))
    c9 = c8 if c8 < 28 else 32 - 16 / (c8 - 24)
    c11 = TA / D if TA / D < 2 else 0.0833333 * (TA / D) ** 3 + 1.33333
    cp1 = 1.45 * cp - 0.315 - 0.0225 * lcb
    w = (c9 * cv * L / TA * (0.0661875 + 1.21756 * c11 * cv / (1 - cp1))
         + 0.24558 * math.sqrt(B / (L * (1 - cp1))) - 0.09726 / (0.95 - cp) + 0.11434 / (0.95 - cb)
         + 0.75 * cs * cv + 0.002 * cs)
    c10 = B / L if L / B > 5.2 else 0.25 - 0.003328402 / (B / L - 0.134615385)
    t = 0.001979 * L / (B - B * cp1) + 1.0585 * c10 - 0.00524 - 0.1418 * D * D / (B * T) + 0.0015 * cs
    etar = 0.9922 - 0.05908 * ear + 0.07424 * (cp - 0.0225 * lcb)
    return Factors(w, t, etar)


def _open_water(J: float, pd: float, ear: float, prop: Propeller) -> tuple[float, float]:
    kt, kq = kt_kq(J, pd, ear, prop.Z)
    if prop.scale:
        dkt, dkq = scale_correction(pd, ear, prop.Z, prop.D)
        kt, kq = kt - dkt, kq - dkq
    return kt, kq


def solve_j(c: float, pd: float, ear: float, prop: Propeller) -> float:
    """The J at which KT = c·J² (c = T / (ρ VA² D²)): bisection on 0 < J < 2."""
    lo, hi = 1e-6, 2.0
    if _open_water(lo, pd, ear, prop)[0] - c * lo * lo <= 0:
        raise ValueError(f"P/D {pd:.3f}: the propeller gives no thrust")
    for _ in range(100):
        m = (lo + hi) / 2
        if _open_water(m, pd, ear, prop)[0] - c * m * m > 0:
            lo = m
        else:
            hi = m
    return (lo + hi) / 2


def _eta0(J: float, kt: float, kq: float) -> float:
    return J * kt / (2 * math.pi * kq) if kq > 0 else 0.0


@dataclass
class Point:
    """The propulsion at one speed. Thrust and torque: one propeller. Powers: all propellers."""

    speed: float       # kn
    rt: float          # kN
    pe: float          # kW
    w: float
    t: float
    etar: float
    J: float
    kt: float
    kq: float
    eta0: float
    etah: float
    etad: float
    rpm: float
    thrust: float      # kN, one propeller
    torque: float      # kNm, one propeller
    pd_kw: float       # delivered power
    ps_kw: float       # shaft power
    pb_kw: float       # brake power (at the engine or the motor)
    keller: float      # the smallest AE/A0 at this speed
    fuel_kg_h: float | None = None
    endurance_h: float | None = None
    range_nm: float | None = None
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


COLUMNS = [f for f in Point.__dataclass_fields__ if f != "notes"]


@dataclass
class Result:
    """The propeller as used (P/D and AE/A0 found or given) and the points."""

    D: float
    Z: int
    count: int
    pd: float
    ear: float
    design_speed: float
    hub_immersion: float       # m, shaft centre below the waterline at AP
    points: list[Point]
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if k != "points"} | {
            "points": [q.as_dict() for q in self.points]}


def _requirement(p: Particulars, row: Row, f: Factors, prop: Propeller) -> tuple[float, float]:
    """Thrust of one propeller (N) and the advance speed (m/s)."""
    return row.rt * 1e3 / ((1 - f.t) * prop.count), row.v * (1 - f.w)


def propulsion(p: Particulars, rows: Sequence[Row], prop: Propeller, *, design_speed: float | None = None,
               fuel: Fuel | None = None, max_power_kw: float | None = None,
               wake: tuple[float, float] | None = None) -> Result:
    """The operating point at each row of a resistance table. ``design_speed`` (kn): where the
    propeller is chosen (P/D from rpm or the highest η0, AE/A0 by Keller); default: the fastest row.
    ``max_power_kw``: the installed brake power of all the engines or motors; a speed that needs
    more gets a note. ``wake`` (w, t): fixed factors with ηR = 1 in place of Holtrop's (the planing
    path, EL3; an outboard or a stern drive)."""
    if wake is not None and not (0 <= wake[0] < 1 and 0 <= wake[1] < 1):
        raise ValueError("wake fraction w and thrust deduction t: 0 to below 1")
    factors = (lambda *_: Factors(wake[0], wake[1], 1.0)) if wake is not None else holtrop_factors
    if max_power_kw is not None and not max_power_kw > 0:
        raise ValueError("the installed power must be above 0")
    rows = [r for r in rows if r.v > 0]
    if not rows:
        raise ValueError("no speed above 0")
    rho, D, Z = p.rho, prop.D, prop.Z
    notes: list[str] = []
    h = p.TA - prop.hub_height
    if h <= 0:
        raise ValueError(f"the shaft centre ({prop.hub_height:.3f} m) is above the waterline at AP ({p.TA:.3f} m)")
    if prop.hub_height + D / 2 > p.TA:
        notes.append("the propeller tip comes above the waterline at AP")
    if p.sapp <= 0 and wake is None:
        notes.append("SAPP is 0: RT has no drag of shafts, struts, rudders or thruster bodies; "
                     "give the appendages, they can be a large part of RT on a small craft")
    dspeed = design_speed if design_speed is not None else max(r.speed for r in rows)
    drow = min(rows, key=lambda r: abs(r.speed - dspeed))
    if abs(drow.speed - dspeed) > 1e-9:
        notes.append(f"the design speed {dspeed} kn is not a row: the row at {drow.speed} kn is used")

    # Choose AE/A0 and P/D at the design speed. ηR (single screw) needs AE/A0, ηR (twin) needs P/D:
    # a few passes make them agree.
    ear = prop.ear if prop.ear is not None else 0.6
    optimum = False
    pd = prop.pd if prop.pd is not None else 1.0
    for _ in range(30):
        f = factors(p, drow, prop, pd, ear)
        thrust, va = _requirement(p, drow, f, prop)
        old = (pd, ear)
        if prop.ear is None:
            ear = min(max(keller(thrust / 1e3, D, Z, h, prop.k, rho), EAR_RANGE[0]), EAR_RANGE[1])
        c = thrust / (rho * va * va * D * D)
        if prop.pd is not None:
            pd = prop.pd
        elif prop.rpm is not None:
            J = va / (prop.rpm / 60 * D)
            pd = _bisect(lambda x: _open_water(J, x, ear, prop)[0] - c * J * J, *PD_RANGE)
            if pd is None:
                raise ValueError(f"no P/D in {PD_RANGE} gives the thrust at {prop.rpm} rpm: change the rpm or D")
        else:
            pd = _golden(lambda x: _eta0_at(c, x, ear, prop), *PD_RANGE)
            optimum = True
        if abs(pd - old[0]) < 1e-9 and abs(ear - old[1]) < 1e-9:
            break

    if optimum and min(pd - PD_RANGE[0], PD_RANGE[1] - pd) < 1e-3:
        notes.append(f"the highest η0 is at the end of the P/D range ({pd:.2f}): give the rpm or the P/D")
    if prop.ear is None and ear <= EAR_RANGE[0] + 1e-9:
        notes.append(f"Keller gives less than AE/A0 {EAR_RANGE[0]}: the smallest B-series AE/A0 is used")
    if not Z_RANGE[0] <= Z <= Z_RANGE[1]:
        notes.append(f"Z = {Z} is outside the B-series ({Z_RANGE[0]} to {Z_RANGE[1]})")
    if not EAR_RANGE[0] - 1e-9 <= ear <= EAR_RANGE[1] + 1e-9:
        notes.append(f"AE/A0 = {ear:.3f} is outside the B-series ({EAR_RANGE[0]} to {EAR_RANGE[1]})")
    if not PD_RANGE[0] - 1e-9 <= pd <= PD_RANGE[1] + 1e-9:
        notes.append(f"P/D = {pd:.3f} is outside the B-series ({PD_RANGE[0]} to {PD_RANGE[1]})")

    points = []
    for r in rows:
        f = factors(p, r, prop, pd, ear)
        thrust, va = _requirement(p, r, f, prop)
        c = thrust / (rho * va * va * D * D)
        J = solve_j(c, pd, ear, prop)
        kt, kq = _open_water(J, pd, ear, prop)
        n = va / (J * D)
        eta0 = _eta0(J, kt, kq)
        etah = (1 - f.t) / (1 - f.w)
        etad = eta0 * etah * f.etar
        pd_kw = r.pe / etad
        ps = pd_kw / prop.eta_s
        pb = ps / prop.eta_g
        kel = keller(thrust / 1e3, D, Z, h, prop.k, rho)
        pn: list[str] = []
        if ear < kel - 1e-9:
            pn.append(f"AE/A0 {ear:.3f} is below Keller's {kel:.3f}: risk of cavitation")
        if J > 1.6 or J < 0.05:
            pn.append(f"J = {J:.3f} is near the end of the B-series data")
        if max_power_kw is not None and pb > max_power_kw:
            pn.append(f"PB {pb:.3f} kW is above the installed power {max_power_kw:.3f} kW: "
                      f"the ship cannot make {r.speed:.2f} kn")
        q = Point(speed=r.speed, rt=r.rt, pe=r.pe, w=f.w, t=f.t, etar=f.etar, J=J, kt=kt, kq=kq, eta0=eta0,
                  etah=etah, etad=etad, rpm=n * 60, thrust=thrust / 1e3, torque=kq * rho * n * n * D ** 5 / 1e3,
                  pd_kw=pd_kw, ps_kw=ps, pb_kw=pb, keller=kel, notes=pn)
        if fuel is not None:
            q.fuel_kg_h = (pb * (1 + fuel.margin / 100) + fuel.aux_kw) * fuel.sfc / 1e3
            q.endurance_h = fuel.mass * 1e3 * (1 - fuel.reserve / 100) / q.fuel_kg_h
            q.range_nm = q.endurance_h * r.speed
        points.append(q)
    return Result(D=D, Z=Z, count=prop.count, pd=pd, ear=ear, design_speed=drow.speed, hub_immersion=h,
                  points=points, notes=notes)


def _eta0_at(c: float, pd: float, ear: float, prop: Propeller) -> float:
    try:
        J = solve_j(c, pd, ear, prop)
    except ValueError:
        return 0.0
    kt, kq = _open_water(J, pd, ear, prop)
    return _eta0(J, kt, kq)


def _bisect(fn, lo: float, hi: float) -> float | None:
    a, b = fn(lo), fn(hi)
    if a * b > 0:
        return None
    for _ in range(100):
        m = (lo + hi) / 2
        fm = fn(m)
        if (fm > 0) == (a > 0):
            lo, a = m, fm
        else:
            hi = m
    return (lo + hi) / 2


def _golden(fn, lo: float, hi: float) -> float:
    """The x with the highest fn(x) on [lo, hi] (fn has one peak)."""
    g = (math.sqrt(5) - 1) / 2
    a, b = lo, hi
    c, d = b - g * (b - a), a + g * (b - a)
    fc, fd = fn(c), fn(d)
    for _ in range(80):
        if fc > fd:
            b, d, fd = d, c, fc
            c = b - g * (b - a)
            fc = fn(c)
        else:
            a, c, fc = c, d, fd
            d = a + g * (b - a)
            fd = fn(d)
    return (a + b) / 2


#: The propeller of the worked example of the 1982 paper: D 8 m, Z 4, 0.2 m clear of the keel.
EXAMPLE_1982_PROPELLER = Propeller(D=8.0, Z=4, count=1, hub=4.2)
#: What the paper prints for the example at 25 kn.
EXAMPLE_1982_PROPULSION = {"w": 0.2584, "t": 0.1747, "etar": 0.9931, "eta0": 0.6461, "thrust": 2172.75,
                           "n_hz": 1.6594, "ps_kw": 32621.0}


# -- battery (EL1) -----------------------------------------------------------------------------

#: The η_G below which a note says that the motor loss can be counted two times.
ETA_G_BATTERY = 0.9


def battery_inputs(args):
    """``marinekit.energy`` Battery and Drive from the ``shipshape propulsion`` options."""
    from marinekit.energy import Battery, Drive

    battery = Battery(energy=args.battery_kwh, voltage=args.pack_v, chemistry=args.chemistry, dod=args.dod,
                      soh=args.soh, temp_factor=args.temp_factor, eta_bus=args.eta_bus, c_rate=args.c_rate,
                      peukert=args.peukert, rated_hours=args.rated_hours, reserve=args.battery_reserve)
    drive = Drive(motor_rated=args.motor_rated, motor_eta=args.motor_eta, ctrl_eta=args.ctrl_eta, hotel=args.hotel,
                  margin=args.margin)
    return battery, drive


def add_battery(res: Result, battery, drive, eta_g: float = 1.0):
    """The battery result (``marinekit.energy.battery_range``) at each point of ``res``. It fills
    ``endurance_h`` and ``range_nm`` of the points, adds the battery notes to the points and to
    ``res.notes``, and gives the ``EnergyResult``."""
    from marinekit.energy import battery_range, hotel_share_note

    energy = battery_range(res.points, battery, drive)
    by_speed = {e.speed: e for e in energy.points}
    for q in res.points:
        e = by_speed.get(q.speed)
        if e is None:  # no power at this speed (thrusters that cannot give the thrust)
            continue
        q.endurance_h, q.range_nm = e.endurance_h, e.range_nm
        q.notes.extend(n for n in e.notes if n not in q.notes)
    if eta_g < ETA_G_BATTERY:
        res.notes.append(f"ηG {eta_g:g} and the motor efficiency are both below 1: the motor loss can be counted "
                         "two times (with a battery, put the motor in --motor-eta and keep ηG for a gearbox)")
    if energy.points:
        mid = energy.points[len(energy.points) // 2]
        note = hotel_share_note(mid, drive, battery)
        if note:
            res.notes.append(note)
    res.notes.extend(n for n in energy.notes if n not in res.notes)
    return energy


# -- thrusters from a data sheet (EL2) ---------------------------------------------------------------


def thruster_inputs(args):
    """``marinekit.thruster.Thruster`` from the ``shipshape propulsion`` options, or None."""
    from marinekit.thruster import Thruster

    if not args.thruster:
        return None
    speed_table = Path(args.thruster_speed_table).read_text() if args.thruster_speed_table else None
    return Thruster.from_csv(Path(args.thruster).read_text(), v_max=args.thruster_vmax, count=args.thruster_count,
                             voltage=args.thruster_volts, speed_table=speed_table)


def thruster_notes(thruster, points) -> list[str]:
    """The notes of a thruster result: the table notes, the safe-side note (bollard model only) and
    the speeds where the thrusters cannot give the thrust."""
    from marinekit.thruster import SAFE_SIDE_NOTE

    notes = list(thruster.notes)
    if thruster.speed_table is None:
        notes.append(SAFE_SIDE_NOTE)
    slow = [q.speed for q in points if q.power_w is None]
    if slow:
        notes.append(f"the thrusters cannot give the thrust at {', '.join(f'{v:g}' for v in slow)} kn")
    return notes


# -- thrust and ventilation checks (v0.9.0) ----------------------------------------------------------

#: Bow-up trim (degrees) from the largest thrust above which ``drive_checks`` gives a note. An
#: engineering choice: a small displacement craft that trims more than this at full thrust has
#: a thrust line that is too low, or too much thrust for its length.
TRIM_LIMIT = 2.0
#: Tip immersion (fraction of D) below which ``drive_checks`` gives a ventilation note. An
#: engineering choice: there is no general ventilation limit; the risk increases at heavy loading
#: (low speed, full power) and in waves.
TIP_LIMIT = 0.25


def drive_checks(thrust_n: float, z_shaft: float, D: float, draft_ap: float, draft: float,
                 displacement_t: float, kb: float | None, bml: float | None, vcg: float | None,
                 trim: bool = True) -> tuple[dict, list[str]]:
    """The thrust against the weight of the craft and the propeller tip immersion.

    ``thrust_n``: the largest thrust of all propellers or thrusters (N). ``z_shaft``: shaft centre
    above the keel (m). ``draft_ap``: draft at AP; ``draft``: mean draft (m). ``kb``, ``bml``: at
    the mean draft (m). ``vcg``: m above the keel; None: G at the waterline. ``trim``: False for a
    planing hull (Savitsky has the thrust moment in the equilibrium).

    The thrust T acts at the shaft height and G is at the VCG, so the moment T·(VCG − z) trims the
    craft bow-up when the shaft is below G. The trim angle is that moment / (Δ·g·GMl), with
    GMl = KB + BMl − VCG (small angles)."""
    weight = displacement_t * 1000 * G
    zg = draft if vcg is None else vcg
    out = {"thrust_n": thrust_n, "weight_n": weight, "thrust_weight": thrust_n / weight if weight > 0 else None,
           "shaft_height": z_shaft, "g_height": zg, "g_from": "waterline" if vcg is None else "VCG",
           "gml": None, "trim_deg": None, "tip_immersion": draft_ap - z_shaft - D / 2, "tip_immersion_d": None}
    notes: list[str] = []
    out["tip_immersion_d"] = out["tip_immersion"] / D
    if 0 <= out["tip_immersion"] < TIP_LIMIT * D:
        notes.append(f"the propeller tip is only {out['tip_immersion']:.3f} m ({out['tip_immersion_d']:.2f} D) below the "
                     f"waterline at AP: it can ventilate at heavy loading (low speed, full power) or in waves; "
                     f"put the shaft deeper than {draft_ap - TIP_LIMIT * D - D / 2:.3f} m above the keel")
    if trim and kb is not None and bml is not None and weight > 0:
        gml = out["gml"] = kb + bml - zg
        if gml > 0:
            deg = math.degrees(thrust_n * (zg - z_shaft) / (weight * gml))
            out["trim_deg"] = deg
            if deg > TRIM_LIMIT:
                notes.append(f"at full thrust ({thrust_n:.0f} N, {out['thrust_weight']:.2f} of the weight) the thrust line "
                             f"{zg - z_shaft:.3f} m below G trims the craft {deg:.1f}° bow-up (static estimate, G from the "
                             f"{out['g_from']}): put the thrust line nearer to G, or limit the thrust")
    return out, notes


# -- planing hulls (EL3) ---------------------------------------------------------------------------


@dataclass
class PlaningRow:
    """A Savitsky row in the form that ``propulsion`` and the thruster path use (kn, m/s, kN, kW)."""

    speed: float
    v: float
    rt: float
    pe: float
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


def planing_rows(rows) -> tuple[list[PlaningRow], list[str]]:
    """The Savitsky rows (``shipshape.planing.Row``) with a result, and a note for the speeds with
    none (below planing speed, or no trim that balances the moments)."""
    out, none = [], []
    for r in rows:
        if r.rt is None or r.pe is None:
            none.append(r.speed)
            continue
        out.append(PlaningRow(r.speed, r.speed * KNOT, r.rt, r.pe, list(r.notes)))
    notes = [f"Savitsky gives no result at {', '.join(f'{v:g}' for v in none)} kn: no power there"] if none else []
    return out, notes
