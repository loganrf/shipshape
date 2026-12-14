"""ISO 12217-1:2015, stability of non-sailing small craft of 6 m to 24 m hull length (spec IS-01).

Shipshape does the calculation option of each test that it can do from the design. The user
gives the inputs that are not in the design, in an ``iso12217`` entry in the loading file (or a
file of its own)::

    "iso12217": {
      "option": 1,                           # Table 2: 1 to 6
      "crew_limit": 8,                       # CL
      "sail_area": 0.0,                      # AS, m² (5.2)
      "conditions": {"maximum_load": "Max load", "loaded_arrival": "Arrival",
                     "minimum_operating": "Min operating", "offset_load": "Max load, no crew"},
      "crew_area": {"x": [2.0, 9.0], "breadth": 2.6, "z": 1.3, "narrow_side_decks": false},
      "openings": [{"name": "Vent P", "point": [6.0, 1.1, 1.9], "area": 2000,
                    "keep_shut": false, "periphery": false, "outboard": false,
                    "recess": null}],
      "windage": [{"name": "Wheelhouse", "area": 6.0, "z": 2.6}],
      "hull_windage": true,
      "recesses": [{"name": "Cockpit", "sma": 1.2, "freeboards": [0.35, 0.40, 0.45]}],
      "length": null, "beam": null           # LH, BH (m); default: the hull's extents
    }

- Lengths are m in the ship frame (x forward, y to port, z up), areas of openings are mm².
- ``offset_load`` is the maximum load condition with no crew and with the tanks as B.3.1.3
  (50 % when a tank is wider than 0.35 BH). The test adds the crew (CL × 85 kg).
- ``crew_area``: x is the aft and forward limit of the crew area, ``breadth`` is BC and ``z`` is
  the VCG of the crew (0.1 m above the highest seats or deck, B.3.2.2).
- An opening ``recess``: ``{"quick_draining": true}`` or ``{"volume": V_R}`` (m³) for F3 of
  Annex A. ``periphery``: the opening is in the periphery of the boat (F1 = 1).
  ``outboard``: in way of an outboard engine (6.1.2.2 c). ``keep_shut``: marked "KEEP SHUT
  WHEN UNDER WAY" (not in φDA).
- A recess has ``sma`` (m⁴, 6.5.2.2) or ``length`` and ``breadth`` (m, 6.5.2.4), and the
  freeboards F_A, F_S and F_F (m, loaded arrival) of formula (5).

The tests (clause numbers of ISO 12217-1:2015):

- 5.2: non-sailing when AS < 0.07 m_LDC^(2/3).
- 6.1.2 with Annex A: the required downflooding height of each opening, with 6.1.2.2 b)
  (Figure 5: +15 % at the bow, to 0 at LH/3) and c), against the height in the maximum load
  condition.
- 6.1.3 with Annex C (C.2, by calculation): φDA against Table 3 (options 1 and 3).
- 6.2 with Annex B, the simplified method (B.3.2): LC1 and LC2, the crew heeling moment
  961 CL (BC/2 − 0.2) cos φ (or 480 CL BC cos φ with narrow side decks), φO against Table 4, the
  largest righting moment up to φD, and the freeboard margin of Table 5.
- 6.3.2 (options 1 and 3): the wind moment of formula (2) or (3) (the smaller), φR, and areas A1
  and A2 of Figure 6. 6.3.3: the righting moment and lever limits.
- 6.4 (options 2, 4, 5 and 6, when A_LV ≥ 0.5 LH BH in the minimum operating condition): φW
  against 70 % of φO(R) and of φD.
- 6.5.2 (option 1, and option 2 in category C): the loss of GM from a recess (formulae 6 or 8).

The righting moment is GZ × m × 9.806 (E.3.5) with free trim (E.3), and the free-surface
correction of the conditions (E.2.4). The boat is symmetric: an opening on one side is also
checked on the other side.

Not checked (the result lists them): 6.1.1, the method of Figures 3 and 4, the full method of
the offset-load test (B.3.3), 6.5.3, 6.5.4, 6.6 (multihulls), 6.7 (motor sailers), 6.8 and
Annex G (flotation), 6.9 and the owner's manual (Annex H). The crew limit of ISO 14946 and the
mass and VCG methods of E.2 are the user's.

Results are SI: m, t, kN·m, degrees.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Sequence

import numpy as np

#: g of E.3.5 and 3.5.10.
G_ISO = 9.806
#: The density of water of 3.4.7 (kg/m³).
RHO_ISO = 1025.0
#: Crew masses: 85 kg a person in the offset-load test (B.3.2.2).
CREW_TEST = 85.0
#: Calculation wind speeds (m/s): 6.3.2 (A, B) and 6.4.2 (C, D).
WIND = {"A": 28.0, "B": 21.0, "C": 17.0, "D": 13.0}
#: Table 2: the categories that each option can give.
OPTION_CATEGORIES = {1: "AB", 2: "CD", 3: "B", 4: "CD", 5: "CD", 6: "CD"}
#: Table 2 of ISO 12217-2:2013 (monohull sailing boats).
OPTION_CATEGORIES_2 = {1: "AB", 2: "CD", 3: "CD", 4: "CD", 5: "CD", 6: "CD", 7: "CD"}
#: Table A.1 of ISO 12217-2: (min, max) of hD(R) (m) for each category.
TABLE_A1_2 = {"A": (0.5, 1.41), "B": (0.4, 1.41), "C": (0.3, 0.75), "D": (0.2, 0.4)}
#: ISO 12217-2: Table 3 (φD(R)), Table 4 (righting energy, kg·m·°), Table 6 (STIX(R)), Table 7 (m/s).
PHI_D_REQ_2 = {"A": 40.0, "B": 40.0, "C": 35.0, "D": 30.0}
ENERGY_2 = {"A": 172000.0, "B": 57000.0}
STIX_REQ = {"A": 32.0, "B": 23.0, "C": 14.0, "D": 5.0}
WIND_STIFF_2 = {5: {"C": 13.0, "D": 8.0}, 6: {"C": 11.0, "D": 6.0}}
#: Table A.1: (min, max) of hD(R) (m) for (category, option).
TABLE_A1 = {("A", 1): (0.5, 1.41), ("B", 1): (0.4, 1.41), ("B", 3): (0.4, 1.41),
            ("C", 2): (0.3, 0.75), ("C", 4): (0.3, 0.75), ("C", 5): (0.3, 0.75), ("C", 6): (0.5, 0.75),
            ("D", 2): (0.2, 0.4), ("D", 4): (0.2, 0.4), ("D", 5): (0.2, 0.4), ("D", 6): (0.4, None)}
#: 6.5.2.1: the limit of the GM loss (%) is K FR / LH.
RECESS_K = {"A": 250.0, "B": 550.0, "C": 1200.0}

NOT_CHECKED_2 = [
    "6.2.1 Downflooding openings (closing appliances, ISO 12216)",
    "6.2.2 Figure 2 (Shipshape uses Annex A)",
    "6.3.3 Direct calculation of recess size",
    "6.5.2 b) to h) (reserve of buoyancy, compartments, signs) when category B uses 6.5.2",
    "6.1.4 Asymmetric ballast, 6.7 knockdown-recovery test, 6.9 flotation, 6.10 capsize-recovery test",
    "6.11 Detection and removal of water; Annexes E, F, G and H",
    "Multihulls (clause 7)",
]

NOT_CHECKED = [
    "6.1.1 Downflooding openings (closing appliances, ISO 12216)",
    "6.1.2 Figures 3 and 4 (Shipshape uses Annex A)",
    "6.2 Full method of the offset-load test (B.3.3); Shipshape uses the simplified method (B.3.2)",
    "6.5.3 Direct calculation of recess size; 6.5.4 drainage of recesses (option 6)",
    "6.6 Habitable multihulls, 6.7 Motor sailers",
    "6.8 Flotation requirements and Annex G",
    "6.9 Detection and removal of water; Annex H owner's manual",
    "Crew limit (ISO 14946), mass and VCG methods (E.2)",
]


# -- inputs -------------------------------------------------------------------------------------

@dataclass
class Opening:
    name: str
    point: list[float]                  # m, ship frame
    area: float = 0.0                   # mm², clear area
    keep_shut: bool = False
    periphery: bool = False
    outboard: bool = False
    recess: dict | None = None          # {"quick_draining": true} or {"volume": m³}
    kind: str | None = None             # Part 2: "hatch" (main access hatch, φDH), "cockpit" (φDC)
    casing: bool = False                # Part 2: a centreboard or keel casing on the centreline (6.2.2.2 c)


@dataclass
class Recess:
    name: str
    sma: float | None = None            # m⁴
    length: float | None = None         # m
    breadth: float | None = None        # m
    freeboards: list[float] = field(default_factory=list)   # F_A, F_S, F_F (m)

    @property
    def fr(self) -> float:
        """F_R of formula (5)."""
        if len(self.freeboards) != 3:
            raise ValueError(f"recess {self.name!r}: give 'freeboards': [F_A, F_S, F_F] (m)")
        fa, fs, ff = self.freeboards
        return (fa + 2 * fs + ff) / 4


@dataclass
class IsoInputs:
    option: int
    crew_limit: int
    conditions: dict[str, str]
    crew_area: dict = field(default_factory=dict)
    openings: list[Opening] = field(default_factory=list)
    windage: list[dict] = field(default_factory=list)
    hull_windage: bool = True
    recesses: list[Recess] = field(default_factory=list)
    sail_area: float = 0.0
    length: float | None = None
    beam: float | None = None
    categories: str | None = None       # default: all that the option can give
    part: int = 1
    # Part 2 (sailing boats)
    sail_centre_z: float | None = None  # m above the baseline: the centre of AS
    standard_sail_area: float | None = None      # A′S (6.8)
    standard_sail_centre_z: float | None = None  # m above the baseline: the centre of A′S
    h_lp: float | None = None           # m: override of hLP (default: the hull's profile)
    alternative_b: bool = False         # category B by 6.5.2 (6.5.2 b) to h) are the user's)
    fdf_bonus: bool = False             # 6.6.8: reserve of buoyancy (6.5.2 b) and GZ90 > 0 flooded

    @classmethod
    def from_json(cls, data: dict) -> "IsoInputs":
        d = dict(data)
        d["openings"] = [Opening(**o) for o in d.get("openings", [])]
        d["recesses"] = [Recess(**r) for r in d.get("recesses", [])]
        out = cls(**d)
        if out.part not in (1, 2):
            raise ValueError(f"part {out.part}: Shipshape has ISO 12217-1 and -2")
        table = OPTION_CATEGORIES if out.part == 1 else OPTION_CATEGORIES_2
        if out.option not in table:
            raise ValueError(f"option {out.option}: Table 2 of part {out.part} has options 1 to {max(table)}")
        if out.part == 2 and out.option not in (1, 2, 5, 6):
            raise ValueError(f"option {out.option} of ISO 12217-2: its main tests are physical tests "
                             "(knockdown, flotation, capsize recovery); Shipshape calculates options 1, 2, 5 and 6")
        return out

    @classmethod
    def load(cls, path: str | Path) -> "IsoInputs":
        data = json.loads(Path(path).read_text())
        return cls.from_json(data.get("iso12217", data))

    def category_list(self) -> str:
        allowed = (OPTION_CATEGORIES if self.part == 1 else OPTION_CATEGORIES_2)[self.option]
        if self.categories:
            bad = [c for c in self.categories if c not in allowed]
            if bad:
                raise ValueError(f"option {self.option} can give categories {allowed}, not {''.join(bad)}")
            return self.categories
        return allowed


# -- results ------------------------------------------------------------------------------------

@dataclass
class IsoCheck:
    clause: str
    text: str
    value: float | None
    limit: float | None
    unit: str
    passed: bool
    kind: str = "min"                    # "min": value ≥ limit; "max": value ≤ limit (or <, see detail)
    condition: str = ""
    detail: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


# -- the separate calculations (no CAD) --------------------------------------------------------

def non_sailing(sail_area: float, m_ldc: float) -> IsoCheck:
    """5.2: AS < 0.07 m_LDC^(2/3) (m², kg)."""
    lim = 0.07 * m_ldc ** (2 / 3)
    return IsoCheck("5.2", "Non-sailing: reference sail area", sail_area, lim, "m²", sail_area < lim, "max",
                    detail="AS < 0.07 m_LDC^(2/3); a sailing boat is assessed by ISO 12217-2")


def offset_heel_limit(lh: float) -> float:
    """φO(R) of 6.2.3 a) and Table 4 (degrees)."""
    return 11.5 + (24 - lh) ** 3 / 520


def freeboard_margin_limit(category: str, option: int, lh: float) -> float | None:
    """Table 5 (m), or None where it does not apply."""
    if category in "AB" or option in (1, 3):
        return None
    if option in (2, 4):
        return max(0.014 * lh, 0.1) if category == "C" else 0.010
    return 0.110 * math.sqrt(lh) if category == "C" else 0.070 * math.sqrt(lh)


def required_height(op: Opening, category: str, option: int, lh: float, bh: float, fm: float, m_ldc: float,
                    x_aft: float, half_breadth: float, a: float | None, part: int = 1) -> tuple[float, dict]:
    """hD(R) of Annex A (formula A.1, limits of Table A.1) with 6.1.2.2 b) and c), and the factors.

    ``half_breadth`` is the half breadth of the boat at the opening (m), for y_D. ``a`` is the
    combined area of openings (mm²) up to the top of this opening; None gives F2 = 1."""
    x, y = op.point[0], op.point[1]
    x_fwd = x_aft + lh
    xd = max(min(x - x_aft, x_fwd - x), 0.0)
    xd_fwd = max(x_fwd - x, 0.0)
    yd = max(half_breadth - abs(y), 0.0)
    h1 = lh / 15
    f1 = 1.0 if op.periphery else max(1 - xd / lh, 1 - yd / bh)
    if a is None or a >= (30 * lh) ** 2:
        f2 = 1.0
    else:
        f2 = 1 + xd_fwd / lh * (math.sqrt(a) / (75 * lh) - 0.4)
    if not op.recess:
        f3 = 1.0
    elif op.recess.get("quick_draining"):
        f3 = 0.7
    else:
        k = float(op.recess["volume"]) / (lh * bh * fm)
        f3 = min(0.7 + math.sqrt(k), 1.2)
    vd = m_ldc / RHO_ISO
    f4 = (10 * vd / (lh * bh ** 2)) ** (1 / 3)
    f5 = 0.8 if option in (3, 4) else 1.0
    h = h1 * f1 * f2 * f3 * f4 * f5
    lo, hi = TABLE_A1[(category, option)] if part == 1 else TABLE_A1_2[category]
    h = max(h, lo)
    if hi is not None:
        h = min(h, hi)
    if part == 2:
        # 6.2.2.2 c): half for a centreboard, drop keel or dagger-board casing on the centreline.
        half = 0.5 if op.casing else 1.0
        return h * half, {"H1": h1, "F1": f1, "F2": f2, "F3": f3, "F4": f4, "F5": f5, "casing": half,
                          "xD": xd, "x'D": xd_fwd, "yD": yd, "a": a}
    bow = 1.0
    if option in (3, 4, 6) and xd_fwd < lh / 3:
        bow = 1 + 0.15 * (1 - xd_fwd / (lh / 3))       # Figure 5
    out = 0.8 if (op.outboard and option in (3, 4, 6)) else 1.0
    return h * bow * out, {"H1": h1, "F1": f1, "F2": f2, "F3": f3, "F4": f4, "F5": f5, "bow": bow, "outboard": out,
                           "xD": xd, "x'D": xd_fwd, "yD": yd, "a": a}


def downflooding_angle_area(angles: dict[str, float | None], areas: dict[str, float], limit_cm2: float) -> float | None:
    """φDA (3.2.2): the heel at which the openings that go under have a combined area of more than
    ``limit_cm2`` (1.2 LH BH FM). ``angles`` and ``areas`` (mm²) are for the openings that count."""
    total = 0.0
    for name, phi in sorted(((n, p) for n, p in angles.items() if p is not None), key=lambda t: t[1]):
        total += areas.get(name, 0.0) / 100.0
        if total > limit_cm2:
            return phi
    return None


def required_downflooding_angle(category: str, phi_o: float) -> float:
    """Table 3 (options 1 and 3)."""
    return max(phi_o + 25, 30.0) if category == "A" else max(phi_o + 15, 25.0)


def _roots(f: Callable[[float], float], lo: float, hi: float, n: int = 2000) -> list[tuple[float, int]]:
    from .weather import _roots as roots

    return roots(f, lo, hi, n)


@dataclass
class OffsetLoad:
    """One loading condition (LC1 or LC2) of the simplified offset-load test (B.3.2)."""

    name: str
    phi_o: float | None          # degrees
    heeling_moment: float        # kN·m at 0°
    heeling_at_phi_o: float | None
    rm_max: float                # kN·m, up to φD
    phi_rm_max: float
    phi_d: float | None
    margin: float | None         # m, the least height of an opening above the water at φO
    margin_opening: str | None

    def as_dict(self) -> dict:
        return asdict(self)


def crew_moment(crew_limit: int, breadth: float, narrow_side_decks: bool) -> float:
    """B.3.2.4: the crew heeling moment at 0° (N·m)."""
    if narrow_side_decks:
        return 480.0 * crew_limit * breadth
    return 961.0 * crew_limit * (breadth / 2 - 0.2)


def offset_load(name: str, rm: Callable[[float], float], hi: float, m0: float, phi_d: float | None,
                heights: Callable[[float], dict[str, float]] | None = None) -> OffsetLoad:
    """φO and the righting moment limits of B.3.2.5 for a righting moment function (kN·m of the
    heel in degrees, 0 to ``hi``) and the crew moment ``m0`` (kN·m at 0°)."""
    f = (lambda p: rm(p) - m0 * math.cos(math.radians(p)))
    ups = [r for r, s in _roots(f, 0.0, hi) if s > 0]
    phi_o = ups[0] if ups else None
    top = min(phi_d, hi) if phi_d is not None else hi
    ts = np.linspace(0.0, top, 801)
    vs = [rm(t) for t in ts]
    k = int(np.argmax(vs))
    margin = opening = None
    if phi_o is not None and heights is not None:
        hs = heights(phi_o)
        if hs:
            opening, margin = min(hs.items(), key=lambda t: t[1])
    return OffsetLoad(name=name, phi_o=phi_o, heeling_moment=m0,
                      heeling_at_phi_o=m0 * math.cos(math.radians(phi_o)) if phi_o is not None else None,
                      rm_max=float(vs[k]), phi_rm_max=float(ts[k]), phi_d=phi_d, margin=margin, margin_opening=opening)


def wind_moment(area: float, h: float | None, lwl: float, tm: float, vw: float) -> tuple[float, dict]:
    """6.3.2: MW (N·m), the smaller of formulae (2) and (3); formula (2) needs h."""
    mw2 = 0.30 * area * (area / lwl + tm) * vw ** 2
    mw1 = 0.53 * area * h * vw ** 2 if h is not None else None
    mw = min(mw2, mw1) if mw1 is not None else mw2
    return mw, {"MW1": mw1, "MW2": mw2, "formula": "2" if mw1 is not None and mw1 <= mw2 else "3"}


def roll_angle(category: str, vd: float) -> float:
    """φR of formula (4) (degrees; VD in m³)."""
    return (25.0 if category == "A" else 20.0) + 20.0 / vd


@dataclass
class WavesWind:
    """6.3.2 (Figure 6) and 6.3.3 for one condition and category."""

    mw: float                    # kN·m
    phi_r: float
    phi_e: float | None          # first wind heel equilibrium
    phi_2: float | None          # second
    phi_a2: float | None
    a1: float                    # kN·m·degree
    a2: float
    phi_gz_max: float
    rm_max: float                # kN·m
    gz_max: float                # m
    rm_30: float
    gz_30: float
    limit_angle: float           # the least of φDA, φV and 50°

    def as_dict(self) -> dict:
        return asdict(self)


def waves_and_wind(rm: Callable[[float], float], rm_area: Callable[[float, float], float], lo: float, hi: float,
                   mw: float, phi_r: float, phi_da: float | None, phi_v: float | None, mass: float) -> WavesWind:
    """Figure 6: A1 from φe − φR to φe (between MW and the righting moment), A2 from φe to φA2,
    the least of φDA, 50° and the second equilibrium. ``rm`` is kN·m of the heel (degrees, + to
    the side the wind heels the boat to, from ``lo`` < 0 to ``hi``); ``rm_area`` its integral.
    Also 6.3.3 up to the least of φDA, φV and 50° (``mass`` in kg for GZ = RM / (9.806 m))."""
    f = (lambda p: rm(p) - mw)
    roots = _roots(f, 0.0, hi)
    ups = [r for r, s in roots if s > 0]
    phi_e = ups[0] if ups else None
    phi_2 = next((r for r, s in roots if s < 0 and phi_e is not None and r > phi_e), None)
    if phi_e is None:
        a1, a2, phi_a2 = math.inf, 0.0, None
    else:
        start = phi_e - phi_r
        if start < lo:
            raise ValueError(f"area A1 needs the righting moment curve from {start:.1f}°; it starts at {lo:.1f}°")
        phi_a2 = min([50.0] + [v for v in (phi_da, phi_2) if v is not None])
        a1 = mw * phi_r - rm_area(start, phi_e)
        a2 = rm_area(phi_e, phi_a2) - mw * (phi_a2 - phi_e) if phi_a2 > phi_e else 0.0
    lim = min([50.0] + [v for v in (phi_da, phi_v) if v is not None])
    ts = np.linspace(0.0, lim, 1001)
    vs = np.array([rm(t) for t in ts])
    k = int(np.argmax(vs))
    w = mass * G_ISO / 1000.0          # kN per m of GZ
    return WavesWind(mw=mw, phi_r=phi_r, phi_e=phi_e, phi_2=phi_2, phi_a2=phi_a2, a1=a1, a2=a2,
                     phi_gz_max=float(ts[k]), rm_max=float(vs[k]), gz_max=float(vs[k]) / w,
                     rm_30=rm(30.0), gz_30=rm(30.0) / w, limit_angle=lim)


def waves_checks(category: str, ww: WavesWind, condition: str) -> list[IsoCheck]:
    """6.3.2 (A2 > A1) and 6.3.3 a) or b)."""
    out = [IsoCheck("6.3.2", "Area A2 (more than A1)", ww.a2, ww.a1, "kN·m·°", ww.a2 > ww.a1, "min", condition,
                    f"MW {ww.mw:.3f} kN·m, φR {ww.phi_r:.2f}°, φe "
                    + (f"{ww.phi_e:.2f}°" if ww.phi_e is not None else "none (capsize)")
                    + (f", φA2 {ww.phi_a2:.2f}°" if ww.phi_a2 is not None else ""))]
    if ww.phi_gz_max >= 30:
        need = 25.0 if category == "A" else 7.0
        out.append(IsoCheck("6.3.3 a)", "Righting moment at 30°", ww.rm_30, need, "kN·m", ww.rm_30 >= need, "min",
                            condition, f"maximum at {ww.phi_gz_max:.1f}°"))
        out.append(IsoCheck("6.3.3 a)", "Righting lever at 30°", ww.gz_30, 0.2, "m", ww.gz_30 >= 0.2, "min", condition))
    else:
        phi = max(ww.phi_gz_max, 1e-6)
        need = (750.0 if category == "A" else 210.0) / phi
        out.append(IsoCheck("6.3.3 b)", "Maximum righting moment", ww.rm_max, need, "kN·m", ww.rm_max >= need, "min",
                            condition, f"at {ww.phi_gz_max:.1f}° (less than 30°)"))
        out.append(IsoCheck("6.3.3 b)", "Maximum righting lever", ww.gz_max, 6.0 / phi, "m", ww.gz_max >= 6.0 / phi,
                            "min", condition))
    return out


def wind_heel(rm: Callable[[float], float], hi: float, mw: float) -> float | None:
    """6.4.3 a): φW, where the righting moment (kN·m) first reaches MW (kN·m)."""
    ups = [r for r, s in _roots(lambda p: rm(p) - mw, 0.0, hi) if s > 0]
    return ups[0] if ups else None


def recess_loss(rc: Recess, lh: float, bh: float, m_la: float, gmt: float, part: int = 1) -> tuple[float, str]:
    """Part 1, 6.5.2: the loss of GM_T (%) by formula (6) when ``sma`` is given, else formula (8).
    Part 2, 6.3.2: formula (1) or formula (3) (factor 240 in place of 270)."""
    if rc.sma is not None:
        return 102500.0 * rc.sma / (m_la * gmt), ("6.5.2.2" if part == 1 else "6.3.2.2")
    if rc.length is None or rc.breadth is None:
        raise ValueError(f"recess {rc.name!r}: give 'sma' (m⁴) or 'length' and 'breadth' (m)")
    k = 270.0 if part == 1 else 240.0
    return k * (rc.length * rc.breadth ** 3 / (lh * bh ** 3)) ** 0.7, ("6.5.2.4" if part == 1 else "6.3.2.4")


# -- ISO 12217-2 (sailing boats) ---------------------------------------------------------------

def vanishing_angle_required(category: str, m: float, alternative_b: bool = False) -> float:
    """Table 5 (6.5.1), or 6.5.2 a) for category B (m in kg)."""
    if category == "A":
        return max(130 - 0.002 * m, 100.0)
    if category == "B":
        return max(130 - 0.005 * m, 75.0 if alternative_b else 95.0)
    return 90.0 if category == "C" else 75.0


def _clamp(v: float, lo: float, hi: float) -> float:
    return min(max(v, lo), hi)


def stix(lh: float, lwl: float, bh: float, bwl: float, m: float, agz: float, phi_v: float, gz90: float,
         sail_area: float, h_ce: float, phi_dc: float | None, phi_dh: float | None, phi_da: float | None,
         gz_dw: float | None, h_ce_lp: float | None, fdf_bonus: bool = False) -> dict:
    """STIX of ISO 12217-2:2013, 6.6 (formulae 5 to 20). m in kg, lengths in m, AGZ in m·°,
    angles in degrees. ``gz_dw``: GZ at φDW (the lesser of φDC and φDH); ``h_ce_lp``: hCE + hLP of
    6.6.7 (the above-water and below-water profiles with the sails). Each factor is given raw
    and limited."""
    raw, f = {}, {}
    raw["FDS"] = (agz / (15.81 * math.sqrt(lh))) ** 0.3
    f["FDS"] = _clamp(raw["FDS"], 0.5, 1.5)
    raw["FIR"] = phi_v / (125 - m / 1600) if m < 40000 else phi_v / 100
    f["FIR"] = _clamp(raw["FIR"], 0.4, 1.5)
    fr = gz90 * m / (2 * sail_area * h_ce) if sail_area > 0 and h_ce > 0 else math.inf
    if phi_v < 90:
        raw["FKR"] = 0.5
    elif fr >= 1.5:
        raw["FKR"] = 0.875 + 0.0833 * fr
    else:
        raw["FKR"] = 0.5 + 0.333 * fr
    f["FKR"] = _clamp(raw["FKR"], 0.5, 1.5)
    lbs = (2 * lwl + lh) / 3
    fl = (lbs / 11) ** 0.2
    raw["FDL"] = (0.6 + 15 * m * fl / (lbs ** 3 * (333 - 8 * lbs))) ** 0.5
    f["FDL"] = _clamp(raw["FDL"], 0.75, 1.25)
    fb = 3.3 * bh / (0.03 * m) ** (1 / 3)
    if fb > 2.20:
        raw["FBD"] = (13.31 * bwl / (bh * fb ** 3)) ** 0.5
    elif fb < 1.45:
        raw["FBD"] = (bwl * fb ** 2 / (1.682 * bh)) ** 0.5
    else:
        raw["FBD"] = 1.118 * (bwl / bh) ** 0.5
    f["FBD"] = _clamp(raw["FBD"], 0.75, 1.25)
    dws = [v for v in (phi_dc, phi_dh) if v is not None]
    phi_dw = min(dws) if dws else None
    vaw = None
    if phi_dw is None or phi_dw >= 90:
        raw["FWM"] = 1.0
    else:
        if gz_dw is None or h_ce_lp is None or not sail_area > 0:
            raise ValueError("FWM needs GZ at φDW, hCE + hLP and the sail area")
        vaw = math.sqrt(max(13 * m * gz_dw, 0.0) / (sail_area * h_ce_lp * abs(math.cos(math.radians(phi_dw))) ** 1.3))
        raw["FWM"] = vaw / 17
    f["FWM"] = _clamp(raw["FWM"], 0.5, 1.0)
    phi_df = min(v for v in (phi_dc, phi_dh, phi_da, phi_v) if v is not None)
    raw["FDF"] = phi_df / 90
    f["FDF"] = _clamp(raw["FDF"], 0.5, 1.25)
    if fdf_bonus:
        f["FDF"] *= 1.2
    prod = 1.0
    for v in f.values():
        prod *= v
    value = (7 + 2.25 * lbs) * prod ** 0.5
    return {"stix": value, "factors": f, "raw": raw, "LBS": lbs, "FL": fl, "FR": fr, "FB": fb,
            "phi_dw": phi_dw, "vAW": vaw, "phi_df": phi_df}


def wind_stiffness(rm: Callable[[float], float], hi: float, bh: float, area: float, h_ce_lp: float, vw: float,
                   phi_d: float | None) -> tuple[float | None, float]:
    """ISO 12217-2, 6.8.3: the heel at which RM + 294 BH cos φ (N·m) is equal to
    0.75 vW² A′S (h′CE + hLP) cos^1.3 φ, and the limit (the least of φD and 45°). ``rm`` in N·m."""
    def f(p):
        c = math.cos(math.radians(p))
        return rm(p) + 294.0 * bh * c - 0.75 * vw ** 2 * area * h_ce_lp * abs(c) ** 1.3
    lim = min(45.0, phi_d) if phi_d is not None else 45.0
    ups = [r for r, s in _roots(f, 0.0, min(hi, 89.0)) if s > 0]
    if f(0.0) >= 0:
        return 0.0, lim
    return (ups[0] if ups else None), lim


# -- the whole assessment, from the design -----------------------------------------------------

@dataclass
class CategoryResult:
    category: str
    checks: list[IsoCheck]

    @property
    def passed(self) -> bool:
        return all(c.passed for c in self.checks)

    def as_dict(self) -> dict:
        return {"category": self.category, "passed": self.passed, "checks": [c.as_dict() for c in self.checks]}


@dataclass
class Iso12217Result:
    option: int
    lh: float
    bh: float
    fm: float
    lwl: float
    m_ldc: float                         # kg
    categories: list[CategoryResult]
    offset: list[OffsetLoad]
    conditions: dict[str, dict]          # per condition: displacement, KG, GM, φD, φDA, ALV, ...
    openings: list[dict]                 # per opening: height, required height (by category), angles
    warnings: list[str] = field(default_factory=list)
    not_checked: list[str] = field(default_factory=lambda: list(NOT_CHECKED))
    part: int = 1

    @property
    def category(self) -> str | None:
        """The best category for which all the calculated tests pass ("A" best)."""
        ok = sorted(c.category for c in self.categories if c.passed)
        return ok[0] if ok else None

    def as_dict(self) -> dict:
        return {"standard": "ISO 12217-1:2015" if self.part == 1 else "ISO 12217-2:2013", "option": self.option, "category": self.category,
                "lh": self.lh, "bh": self.bh, "fm": self.fm, "lwl": self.lwl, "m_ldc": self.m_ldc,
                "categories": [c.as_dict() for c in self.categories],
                "offset_load": [o.as_dict() for o in self.offset], "conditions": self.conditions,
                "openings": self.openings, "warnings": self.warnings, "not_checked": self.not_checked}


def _mirror(points: dict[str, list[float]]) -> dict[str, list[float]]:
    """The points and their mirror images (name + "~"): with a symmetric boat, a heel to starboard
    of the mirror image is the heel to port of the point."""
    out = dict(points)
    out.update({f"{k}~": [v[0], -v[1], v[2]] for k, v in points.items()})
    return out


def _angle(curve, name: str) -> float | None:
    """The heel at which an opening (either side) first goes under."""
    a = [v for v in (curve.flooding.get(name), curve.flooding.get(f"{name}~")) if v is not None]
    return min(a) if a else None


def _rm_spline(curve, mass_kg: float):
    """The righting moment (kN·m) as a spline of the heel, mirrored to negative heels."""
    from .criteria import Spline

    gz = {float(p.heel): p.gz for p in curve.points}
    heels = sorted(set([-h for h in gz] + list(gz)))
    w = mass_kg * G_ISO / 1000.0
    return Spline(heels, [(gz[h] if h >= 0 else -gz[-h]) * w for h in heels]), heels[0], heels[-1]


def _heights(curve, names: Sequence[str]):
    """Heights (m) of the named points above the water as splines of the heel."""
    from .criteria import Spline

    hs = [p.heel for p in curve.points]
    sp = {n: Spline(hs, [p.heights[n] for p in curve.points]) for n in names}
    return lambda phi: {n: s(phi) for n, s in sp.items()}


def _vanishing(curve) -> float | None:
    """φV: the first heel after the upright at which GZ goes from + to 0 or less."""
    from .criteria import Spline

    hs = sorted(float(p.heel) for p in curve.points)
    gz = {float(p.heel): p.gz for p in curve.points}
    for a, b in zip(hs, hs[1:]):
        if gz[a] > 0 >= gz[b]:
            sp = Spline(hs, [gz[h] for h in hs])
            for _ in range(60):
                m = (a + b) / 2
                a, b = (m, b) if sp(m) > 0 else (a, m)
            return (a + b) / 2
    return None


def _analyse_condition(cad, hull, loading, name, heels, pts, ops, lh, bh, fm, iso, x1, x_ref,
                       extra: Sequence[tuple[str, float, float, float, float]] = ()):
    """Equilibrium, the GZ curve, the opening angles, φD, φDA, φV and the windage of a condition.
    ``extra`` adds weights (name, t, x, y, z) to the condition."""
    from .hydrostatics import upright
    from .stability import equilibrium, gz_curve
    from .units import MM
    from .weather import combine, windage

    r = loading.evaluate(cad, hull, name)
    disp, lcg, tcg, kg = r.displacement, r.lcg, r.tcg, r.kg_fluid
    for _, m, x, y, z in extra:
        lcg, tcg, kg = ((disp * lcg + m * x) / (disp + m), (disp * tcg + m * y) / (disp + m),
                        (disp * kg + m * z) / (disp + m))
        disp += m
    fl = equilibrium(cad, hull, disp, lcg, tcg, kg, x_ref=x_ref)
    cv = gz_curve(cad, hull, disp, lcg, tcg, kg, heels, points=pts, x_ref=x_ref)
    rm, lo, hi = _rm_spline(cv, disp * 1000.0)
    angles = {n: _angle(cv, n) for n in ops}
    phi_d = min([a for a in angles.values() if a is not None], default=None)
    lim_cm2 = 1.2 * lh * bh * fm
    phi_da = downflooding_angle_area({n: a for n, a in angles.items() if not ops[n].keep_shut},
                                     {n: o.area for n, o in ops.items()}, lim_cm2)
    phi_v = _vanishing(cv)
    ap, fp = fl.draft_ap, fl.draft_fp
    L = (hull.lpp * MM if hull.lpp is not None else x1)

    def wl(x: float, ap=ap, fp=fp, L=L) -> float:
        return ap + (fp - ap) * x / L

    parts = [(float(w["area"]), float(w["z"])) for w in iso.windage]
    under_z = None
    if iso.hull_windage:
        prof = windage(cad, hull, wl)
        parts.append((prof.area_above, prof.z_above))
        under_z = prof.z_below
    alv, z_alv = combine(parts)
    h = (z_alv - under_z) if under_z is not None and alv > 0 else None
    tm = fl.draft
    (row,) = upright(cad, hull, [(ap + fp) / 2])
    cd = dict(r=r, fl=fl, curve=cv, rm=rm, lo=lo, hi=hi, phi_d=phi_d, phi_da=phi_da, phi_v=phi_v, alv=alv,
              z_alv=z_alv, parts=parts, under_z=under_z, h=h, tm=tm, angles=angles, mass=disp * 1000.0,
              lwl=row.lwl, bwl=row.bwl, wl_mid=(ap + fp) / 2)
    summary = {"name": r.name, "displacement": disp, "kg_fluid": kg, "gmt": fl.gmt, "phi_d": phi_d,
               "phi_da": phi_da, "phi_da_area_cm2": lim_cm2, "phi_v": phi_v, "alv": alv, "z_alv": z_alv, "h": h,
               "tm": tm, "lwl": row.lwl, "bwl": row.bwl, "angles": angles,
               "gz": [{"heel": p.heel, "gz": p.gz} for p in cv.points]}
    return cd, summary


def _common(cad, hull, loading, iso: IsoInputs, x_ref, say) -> dict:
    """What both parts need: LH, BH, the deck edge, the maximum load condition (FM, LWL, the
    height of each opening) and the required downflooding heights of Annex A."""
    from .hydrostatics import _ship_extent, upright
    from .stability import deck_edge, equilibrium, gz_curve
    from .units import MM

    warnings: list[str] = []
    whole = cad.measure(hull.bodies)
    x0, x1 = (v * MM for v in _ship_extent(hull.frame, list(whole.values()), 0))
    y0, y1 = (v * MM for v in _ship_extent(hull.frame, list(whole.values()), 1))
    lh = iso.length if iso.length is not None else x1 - x0
    bh = iso.beam if iso.beam is not None else y1 - y0
    if iso.part == 1 and not 6.0 <= lh <= 24.0:
        warnings.append(f"LH = {lh:.2f} m: ISO 12217-1 is for boats of 6 m to 24 m hull length (clause 1)")
    if iso.part == 2 and lh < 6.0:
        warnings.append(f"LH = {lh:.2f} m: ISO 12217-2 is for boats of 6 m hull length and more (clause 1)")
    needed = ["maximum_load", "loaded_arrival", "minimum_operating"]
    needed += ["offset_load"] if iso.part == 1 else (["wind_stiffness"] if iso.option in (5, 6) else [])
    for key in needed:
        if key not in iso.conditions:
            raise ValueError(f"iso12217 'conditions' needs {key!r}")
    cats = iso.category_list()

    say("deck edge")
    deck = deck_edge(cad, hull)
    port = sorted((v for k, v in deck.items() if k.startswith("deck_p")), key=lambda v: v[0])
    deck_x = [v[0] for v in port]

    def half_breadth(x: float) -> float:
        return float(np.interp(x, deck_x, [v[1] for v in port]))

    def deck_z(x: float) -> float:
        return float(np.interp(x, deck_x, [v[2] for v in port]))

    ops = {o.name: o for o in iso.openings}
    pts = _mirror({o.name: list(o.point) for o in iso.openings})

    # -- maximum load: heights of the openings, FM, LWL ---------------------------------------
    say("maximum load")
    res_ml = loading.evaluate(cad, hull, iso.conditions["maximum_load"])
    m_ldc = res_ml.displacement * 1000.0
    fl_ml = equilibrium(cad, hull, res_ml.displacement, res_ml.lcg, res_ml.tcg, res_ml.kg_fluid, x_ref=x_ref)
    xm = (x0 + x1) / 2
    probe = dict(pts)
    probe["_deck_mid"] = [xm, 0.0, deck_z(xm)]
    c0 = gz_curve(cad, hull, res_ml.displacement, res_ml.lcg, res_ml.tcg, res_ml.kg_fluid, [fl_ml.heel],
                  points=probe, x_ref=x_ref)
    h0 = c0.points[0].heights
    fm = h0["_deck_mid"]
    d_mean = (fl_ml.draft_ap + fl_ml.draft_fp) / 2
    (row,) = upright(cad, hull, [d_mean])
    lwl = row.lwl
    if abs(res_ml.tcg) > 1e-6:
        warnings.append("TCG ≠ 0: the boat is taken as symmetric (an opening is checked on both sides)")

    # -- 6.1.2 downflooding height --------------------------------------------------------------
    hd = {n: min(h0[n], h0[f"{n}~"]) for n in ops}
    open_rows = []
    req_by_cat: dict[str, list[IsoCheck]] = {c: [] for c in cats}
    for name, op in ops.items():
        below = [o for o in ops.values() if hd[o.name] <= hd[name] + 1e-9]
        a = sum(o.area for o in below) if all(o.area > 0 for o in below) else None
        row_o = {"name": name, "height": hd[name], "area": op.area, "required": {}}
        for cat in cats:
            req, fac = required_height(op, cat, iso.option, lh, bh, fm, m_ldc, x0, half_breadth(op.point[0]), a,
                                       iso.part)
            row_o["required"][cat] = {"height": req, **fac}
            req_by_cat[cat].append(IsoCheck("6.1.2" if iso.part == 1 else "6.2.2", f"Downflooding height, {name}", hd[name], req, "m",
                                            hd[name] >= req, "min", iso.conditions["maximum_load"],
                                            "Annex A" + (", F2 = 1 (no area)" if a is None else "")))
        open_rows.append(row_o)
    return dict(x0=x0, x1=x1, lh=lh, bh=bh, cats=cats, ops=ops, pts=pts, half_breadth=half_breadth,
                res_ml=res_ml, fl_ml=fl_ml, m_ldc=m_ldc, fm=fm, lwl=lwl, hd=hd, open_rows=open_rows,
                req_by_cat=req_by_cat, warnings=warnings)


def assess_part1(cad, hull, loading, iso: IsoInputs, heels: Sequence[float] = tuple(range(0, 75, 5)),
                 x_ref: float | None = None, progress: Callable[[str], None] | None = None) -> Iso12217Result:
    """ISO 12217-1:2015 by calculation for a design and a loading file (see the module text)."""
    from .stability import gz_curve

    say = progress or (lambda s: None)
    warnings: list[str] = []
    heels = sorted(set(float(h) for h in heels) | {0.0})
    if heels[0] < 0:
        raise ValueError("give heels of 0° and more: the boat is symmetric")
    c = _common(cad, hull, loading, iso, x_ref, say)
    x1, lh, bh, cats, ops, pts = c["x1"], c["lh"], c["bh"], c["cats"], c["ops"], c["pts"]
    res_ml, fl_ml, m_ldc, fm, lwl = c["res_ml"], c["fl_ml"], c["m_ldc"], c["fm"], c["lwl"]
    open_rows, req_by_cat = c["open_rows"], c["req_by_cat"]
    warnings += c["warnings"]
    common = [non_sailing(iso.sail_area, m_ldc)]

    conditions: dict[str, dict] = {"maximum_load": {"name": res_ml.name, "displacement": res_ml.displacement,
                                                    "kg_fluid": res_ml.kg_fluid, "gmt": fl_ml.gmt,
                                                    "draft_ap": fl_ml.draft_ap, "draft_fp": fl_ml.draft_fp}}

    # -- 6.2 offset-load test (simplified) -------------------------------------------------------
    ca = iso.crew_area
    for k in ("x", "breadth", "z"):
        if k not in ca:
            raise ValueError(f"iso12217 'crew_area' needs {k!r} (B.3.2)")
    res_ol = loading.evaluate(cad, hull, iso.conditions["offset_load"])
    m_crew = iso.crew_limit * CREW_TEST / 1000.0          # t
    m0 = crew_moment(iso.crew_limit, float(ca["breadth"]), bool(ca.get("narrow_side_decks", False))) / 1000.0
    xa, xf = (float(v) for v in ca["x"])
    offs = []
    for lc, frac in (("LC1", 0.75), ("LC2", 0.25)):
        say(f"offset-load test {lc}")
        disp = res_ol.displacement + m_crew
        xc = xa + frac * (xf - xa)
        lcg = (res_ol.displacement * res_ol.lcg + m_crew * xc) / disp
        tcg = res_ol.displacement * res_ol.tcg / disp
        kg = (res_ol.displacement * res_ol.kg_fluid + m_crew * float(ca["z"])) / disp
        cv = gz_curve(cad, hull, disp, lcg, tcg, kg, heels, points=pts, x_ref=x_ref)
        rm, _, hi = _rm_spline(cv, disp * 1000.0)
        phi_d = min([a for a in (_angle(cv, n) for n in ops) if a is not None], default=None)
        offs.append(offset_load(lc, rm, hi, m0, phi_d, _heights(cv, list(pts)) if pts else None))
        conditions[f"offset_{lc}"] = {"displacement": disp, "lcg": lcg, "kg_fluid": kg, "crew_x": xc,
                                      "gz": [{"heel": p.heel, "gz": p.gz} for p in cv.points]}
    phi_o_list = [o.phi_o for o in offs]
    phi_o = max(phi_o_list) if all(p is not None for p in phi_o_list) else None
    phi_o_lim = offset_heel_limit(lh)

    # -- the conditions of 6.1.3, 6.3 and 6.4 ----------------------------------------------------
    cond_data = {}
    for key in ("minimum_operating", "loaded_arrival"):
        if key not in iso.conditions:
            continue
        say(key.replace("_", " "))
        cd, summary = _analyse_condition(cad, hull, loading, iso.conditions[key], heels, pts, ops, lh, bh, fm, iso,
                                         x1, x_ref)
        cond_data[key], conditions[key] = cd, summary
        if not cd["alv"] > 0:
            warnings.append(f"{cd['r'].name}: no windage area (give 'windage' items or use the hull's)")

    # -- each category ---------------------------------------------------------------------------
    results = []
    for cat in cats:
        checks = list(common) + list(req_by_cat[cat])
        # 6.2
        for o in offs:
            cn = f"offset-load {o.name}"
            if o.phi_o is None:
                checks.append(IsoCheck("6.2", "Offset-load heel φO", None, phi_o_lim, "°", False, "max", cn,
                                       "the crew moment is more than the righting moment at all heels"))
                continue
            enclosed = iso.option in (1, 2)
            if not (cat == "D" and not enclosed):
                checks.append(IsoCheck("6.2.3 a)", "Offset-load heel φO", o.phi_o, phi_o_lim, "°",
                                       o.phi_o <= phi_o_lim, "max", cn, f"crew moment {o.heeling_moment:.3f} kN·m at 0°"))
            checks.append(IsoCheck("B.3.2.5", "Largest righting moment up to φD", o.rm_max, o.heeling_at_phi_o, "kN·m",
                                   o.rm_max > o.heeling_at_phi_o, "min", cn,
                                   f"at {o.phi_rm_max:.1f}°" + (f", φD {o.phi_d:.1f}°" if o.phi_d is not None else "")))
            need = freeboard_margin_limit(cat, iso.option, lh)
            if need is not None:
                if o.margin is None:
                    checks.append(IsoCheck("6.2.3 b)", "Freeboard margin at φO", None, need, "m", False, "min", cn,
                                           "no openings: give the openings and the gunwale points"))
                else:
                    checks.append(IsoCheck("6.2.3 b)", "Freeboard margin at φO", o.margin, need, "m",
                                           o.margin >= need, "min", cn, f"to {o.margin_opening.rstrip('~')}"))
        # 6.1.3
        if iso.option in (1, 3):
            for key in ("minimum_operating", "loaded_arrival"):
                cd = cond_data[key]
                if phi_o is None:
                    continue
                need = required_downflooding_angle(cat, phi_o)
                v = cd["phi_da"]
                checks.append(IsoCheck("6.1.3", "Downflooding angle φDA", v, need, "°",
                                       v is None or v > need, "min", cd["r"].name,
                                       "no openings of that area go under" if v is None else f"φO {phi_o:.2f}°"))
        # 6.3
        if cat in "AB":
            for key in ("minimum_operating", "loaded_arrival"):
                cd = cond_data[key]
                r = cd["r"]
                alv = max(cd["alv"], 0.5 * lh * bh)
                mw, info = wind_moment(alv, cd["h"], lwl, cd["tm"], WIND[cat])
                vd = r.displacement * 1000.0 / RHO_ISO
                ww = waves_and_wind(cd["rm"], cd["rm"].integral, cd["lo"], cd["hi"], mw / 1000.0,
                                    roll_angle(cat, vd), cd["phi_da"], cd["phi_v"], r.displacement * 1000.0)
                conditions[key].setdefault("waves_wind", {})[cat] = {**ww.as_dict(), **info, "a_lv_used": alv}
                checks += waves_checks(cat, ww, r.name)
        # 6.4
        if cat in "CD" and iso.option in (2, 4, 5, 6):
            mo = cond_data.get("minimum_operating")
            applies = mo is not None and mo["alv"] >= 0.5 * lh * bh
            if applies:
                for key in ("minimum_operating", "loaded_arrival"):
                    cd = cond_data[key]
                    mw, info = wind_moment(cd["alv"], cd["h"], lwl, cd["tm"], WIND[cat])
                    phi_w = wind_heel(cd["rm"], cd["hi"], mw / 1000.0)
                    conditions[key].setdefault("wind_heel", {})[cat] = {"mw": mw / 1000.0, "phi_w": phi_w, **info}
                    checks.append(IsoCheck("6.4.3", "Wind heel φW (less than 70 % of φO(R))", phi_w, 0.7 * phi_o_lim,
                                           "°", phi_w is not None and phi_w < 0.7 * phi_o_lim, "max", cd["r"].name,
                                           f"MW {mw / 1000:.3f} kN·m (formula {info['formula']})"))
                    if cd["phi_d"] is not None:
                        checks.append(IsoCheck("6.4.3", "Wind heel φW (less than 70 % of φD)", phi_w,
                                               0.7 * cd["phi_d"], "°",
                                               phi_w is not None and phi_w < 0.7 * cd["phi_d"], "max", cd["r"].name))
        # 6.5.2
        if iso.recesses and (iso.option == 1 or (iso.option == 2 and cat == "C")):
            cd = cond_data["loaded_arrival"]
            gmt = cd["fl"].gmt
            for rc in iso.recesses:
                loss, how = recess_loss(rc, lh, bh, cd["r"].displacement * 1000.0, gmt)
                lim = RECESS_K[cat] * rc.fr / lh
                checks.append(IsoCheck(how, f"Loss of GM, {rc.name}", loss, lim, "%", loss <= lim, "max",
                                       cd["r"].name, f"FR {rc.fr:.3f} m, GMT {gmt:.3f} m"))
        results.append(CategoryResult(cat, checks))
    for o in open_rows:
        o["angles"] = {k: cond_data[k]["angles"].get(o["name"]) for k in cond_data}
    return Iso12217Result(option=iso.option, lh=lh, bh=bh, fm=fm, lwl=lwl, m_ldc=m_ldc, categories=results,
                          offset=offs, conditions=conditions, openings=open_rows, warnings=warnings)


def _gz_spline(curve):
    from .criteria import Spline

    hs = sorted(float(p.heel) for p in curve.points)
    gz = {float(p.heel): p.gz for p in curve.points}
    return Spline(hs, [gz[h] for h in hs])


def assess_part2(cad, hull, loading, iso: IsoInputs, heels: Sequence[float] = tuple(range(0, 185, 5)),
                 x_ref: float | None = None, progress: Callable[[str], None] | None = None) -> Iso12217Result:
    """ISO 12217-2:2013 (monohull sailing boats) by calculation, options 1, 2, 5 and 6.

    Inputs as Part 1 (see the module text), with: ``sail_area`` AS and ``sail_centre_z`` (m above
    the baseline, the centre of AS); for options 5 and 6, ``standard_sail_area`` A′S and
    ``standard_sail_centre_z``, and a ``wind_stiffness`` condition (light craft and one crew of
    75 kg on the centreline). Opening ``kind``: "hatch" for a main access hatch (φDH) and
    "cockpit" for the edge of a recess that is not quick-draining (φDC). ``casing``: a
    centreboard casing on the centreline (6.2.2.2 c)).

    Tests: 6.2.2 (Annex A), 6.2.3 (Table 3), 6.3.2 (when it applies), 6.4 (Table 4), 6.5.1
    (Table 5) or 6.5.2 a), 6.6 (STIX, Table 6) and 6.8.3 (Table 7), in the minimum operating and
    the loaded arrival conditions (6.1.3)."""
    from .weather import combine

    say = progress or (lambda s: None)
    warnings: list[str] = []
    heels = sorted(set(float(h) for h in heels) | {0.0} | ({90.0} if iso.option in (1, 2) else set()))
    if heels[0] < 0 or heels[-1] > 180:
        raise ValueError("give heels from 0° to 180°: the boat is symmetric")
    if iso.option in (1, 2) and (not iso.sail_area > 0 or iso.sail_centre_z is None):
        raise ValueError("STIX needs 'sail_area' (AS) and 'sail_centre_z' (the centre of AS, m above the baseline)")
    if iso.option in (5, 6) and (not (iso.standard_sail_area or 0) > 0 or iso.standard_sail_centre_z is None):
        raise ValueError("6.8 needs 'standard_sail_area' (A′S) and 'standard_sail_centre_z'")
    c = _common(cad, hull, loading, iso, x_ref, say)
    x1, lh, bh, cats, ops, pts = c["x1"], c["lh"], c["bh"], c["cats"], c["ops"], c["pts"]
    m_ldc, fm, lwl = c["m_ldc"], c["fm"], c["lwl"]
    warnings += c["warnings"]
    conditions: dict[str, dict] = {"maximum_load": {"name": c["res_ml"].name, "displacement": c["res_ml"].displacement,
                                                    "gmt": c["fl_ml"].gmt}}
    hatches = [n for n, o in ops.items() if o.kind == "hatch"]
    cockpits = [n for n, o in ops.items() if o.kind == "cockpit"]

    cond_data = {}
    keys = ["minimum_operating", "loaded_arrival"] + (["wind_stiffness"] if iso.option in (5, 6) else [])
    for key in keys:
        say(key.replace("_", " "))
        hs = heels if key != "wind_stiffness" else [h for h in heels if h <= 90]
        cd, summary = _analyse_condition(cad, hull, loading, iso.conditions[key], hs, pts, ops, lh, bh, fm, iso,
                                         x1, x_ref)
        under = iso.h_lp if iso.h_lp is not None else (cd["wl_mid"] - cd["under_z"] if cd["under_z"] is not None
                                                        else None)
        if under is None:
            raise ValueError("hLP needs the hull's profile ('hull_windage': true) or 'h_lp'")
        cd["h_lp"] = under
        conditions[key] = summary
        cond_data[key] = cd
        if key == "wind_stiffness":
            continue
        gz = _gz_spline(cd["curve"])
        top = cd["phi_v"] if cd["phi_v"] is not None else heels[-1]
        if cd["phi_v"] is None:
            warnings.append(f"{cd['r'].name}: GZ is positive to {heels[-1]:g}°; φV and AGZ use {heels[-1]:g}°")
        agz = gz.integral(0.0, top)
        a = {n: cd["angles"][n] for n in hatches}
        phi_dh = min([v for v in a.values() if v is not None], default=None)
        phi_dc = min([cd["angles"][n] for n in cockpits if cd["angles"][n] is not None], default=None)
        dws = [v for v in (phi_dc, phi_dh) if v is not None]
        phi_dw = min(dws) if dws else None
        h_ce = iso.sail_centre_z - cd["wl_mid"]
        above_a, above_z = combine(cd["parts"] + [(iso.sail_area, iso.sail_centre_z)])
        h_ce_lp = above_z - (cd["wl_mid"] - under)
        st = stix(lh, cd["lwl"], bh, cd["bwl"], cd["mass"], agz, top, gz(90.0), iso.sail_area, h_ce,
                  phi_dc, phi_dh, cd["phi_da"], gz(phi_dw) if phi_dw is not None and phi_dw < 90 else None,
                  h_ce_lp, iso.fdf_bonus)
        cd.update(agz=agz, phi_dc=phi_dc, phi_dh=phi_dh, stix=st, h_ce=h_ce, h_ce_lp=h_ce_lp, gz90=gz(90.0))
        summary.update(agz=agz, phi_dc=phi_dc, phi_dh=phi_dh, gz90=gz(90.0), h_ce=h_ce, h_lp=under,
                       h_ce_lp=h_ce_lp, stix=st)

    results = []
    for cat in cats:
        checks = list(c["req_by_cat"][cat])
        mo, la = cond_data["minimum_operating"], cond_data["loaded_arrival"]
        if iso.option in (1, 2):
            for cd in (mo, la):
                name = cd["r"].name
                v = cd["phi_d"]
                checks.append(IsoCheck("6.2.3", "Downflooding angle φD", v, PHI_D_REQ_2[cat], "°",
                                       v is None or v > PHI_D_REQ_2[cat], "min", name,
                                       "no opening goes under" if v is None else ""))
            if cat in "AB":
                e = mo["mass"] * mo["agz"]
                checks.append(IsoCheck("6.4", "Righting energy m_MO × AGZ", e, ENERGY_2[cat], "kg·m·°",
                                       e > ENERGY_2[cat], "min", mo["r"].name))
            alt = iso.alternative_b and cat == "B"
            for cd in (mo, la):
                need = vanishing_angle_required(cat, cd["mass"], alt)
                v = cd["phi_v"]
                checks.append(IsoCheck("6.5.2 a)" if alt else "6.5.1", "Angle of vanishing stability φV",
                                       v if v is not None else heels[-1], need, "°", v is None or v >= need, "min",
                                       cd["r"].name, "" if v is not None else f"GZ > 0 to {heels[-1]:g}°"))
            for cd in (mo, la):
                st = cd["stix"]
                checks.append(IsoCheck("6.6", "STIX", st["stix"], STIX_REQ[cat], "-", st["stix"] > STIX_REQ[cat],
                                       "min", cd["r"].name,
                                       ", ".join(f"{k} {v:.3f}" for k, v in st["factors"].items())
                                       + f", LBS {st['LBS']:.2f} m"))
        recess_applies = ((cat == "B" and iso.alternative_b and la["phi_v"] is not None and la["phi_v"] < 90)
                          or (iso.option in (5, 6) and cat == "C"))
        if iso.recesses and recess_applies:
            gmt = la["fl"].gmt
            for rc in iso.recesses:
                loss, how = recess_loss(rc, lh, bh, la["mass"], gmt, part=2)
                lim = RECESS_K[cat] * rc.fr / lh
                checks.append(IsoCheck(how, f"Loss of GM, {rc.name}", loss, lim, "%", loss <= lim, "max",
                                       la["r"].name, f"FR {rc.fr:.3f} m, GMT {gmt:.3f} m"))
        if iso.option in (5, 6):
            ws = cond_data["wind_stiffness"]
            vw = WIND_STIFF_2[iso.option][cat]
            h = iso.standard_sail_centre_z - ws["wl_mid"] + ws["h_lp"]
            phi, lim = wind_stiffness(lambda p, f=ws["rm"]: f(p) * 1000.0, ws["hi"], bh, iso.standard_sail_area, h, vw,
                                      ws["phi_d"])
            conditions["wind_stiffness"].setdefault("stiffness", {})[cat] = {"vw": vw, "phi": phi, "limit": lim,
                                                                              "h_ce_lp": h}
            checks.append(IsoCheck("6.8.3", f"Wind stiffness: heel at {vw:g} m/s", phi, lim, "°",
                                   phi is not None and phi < lim, "max", ws["r"].name,
                                   f"h′CE + hLP {h:.3f} m"))
        results.append(CategoryResult(cat, checks))
    for o in c["open_rows"]:
        o["angles"] = {k: cond_data[k]["angles"].get(o["name"]) for k in cond_data}
    return Iso12217Result(option=iso.option, lh=lh, bh=bh, fm=fm, lwl=lwl, m_ldc=m_ldc, categories=results,
                          offset=[], conditions=conditions, openings=c["open_rows"], warnings=warnings,
                          not_checked=list(NOT_CHECKED_2), part=2)


def assess(cad, hull, loading, iso: IsoInputs, heels: Sequence[float] | None = None, x_ref: float | None = None,
           progress: Callable[[str], None] | None = None) -> Iso12217Result:
    """ISO 12217-1 or -2, from ``iso.part``."""
    if iso.part == 1:
        return assess_part1(cad, hull, loading, iso, heels if heels is not None else tuple(range(0, 75, 5)),
                            x_ref, progress)
    return assess_part2(cad, hull, loading, iso, heels if heels is not None else tuple(range(0, 185, 5)),
                        x_ref, progress)
