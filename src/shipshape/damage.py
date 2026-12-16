"""Damaged stability by the lost-buoyancy method (spec DS-01 to DS-05).

The loading file (see :mod:`shipshape.loading`) can hold the compartments and the damage
cases::

    "compartments": [
      {"name": "Engine room", "box": {"x": [8.0, 14.0]}, "permeability": 0.85},
      {"name": "Void 2S", "box": {"x": [14.0, 18.0], "y": [-3.0, 0.0], "z": [0.0, 1.5]}},
      {"name": "Fore peak", "body": "ForePeak", "permeability": 0.95}
    ],
    "damage_cases": [
      {"name": "ER flooded", "compartments": ["Engine room"]},
      {"name": "ER and void 2S", "compartments": ["Engine room", "Void 2S"]}
    ]

A ``downflooding`` entry ({name: [x, y, z]}, m) adds openings for the damage cases only.
The compartments and cases can be in the loading file or in a file of their own.

A compartment is the hull's inside cut by a box of ship planes (m; leave out an axis for no
cut on it), or a closed body inside the hull. The permeability μ (default 0.95) is the part
of the compartment's volume that the sea can fill.

Method (DS-03, DS-04): the displacement and the centre of gravity do not change. A flooded
compartment gives no buoyancy below the waterplane: the buoyant volume is the hull below the
waterplane minus μ times the compartment below the waterplane, and the same for the
waterplane area and its moments. So the free surface of the flood water is in the results.
The solver is the intact solver (:class:`shipshape.stability.Floater`) with a weight for each
piece of the hull: 1 − μ for a piece in a flooded box, −μ for a flooded compartment body.

Limits: the contents of a tank in a flooded compartment stay on board. Structure inside a
compartment is in μ only. Intermediate stages of flooding and cross-flooding are not
calculated.

Results are SI: m, m³, t, degrees.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Sequence

import numpy as np

from .cad import Cad, CadError
from .criteria import Assessment, Check, Spline
from .hydrostatics import ON_PLANE, Hull, _ship_extent, _split_at, with_openings
from .stability import (LEVER_TOL, STEP_ANGLE, STEP_T, VOL_TOL, Floater, Floating, GzCurve, _newton, _target_volume,
                        earth_axes, equilibrium, gz_curve, up_vector, upright_draft)
from .units import MM

#: Default permeability: the usual value for spaces that are not stores, cargo or machinery.
PERMEABILITY = 0.95


@dataclass
class Compartment:
    """A compartment that can flood (DS-01): a box of ship planes ``{"x": [a, b], "y": [c, d],
    "z": [e, f]}`` (m) that cuts the hull's inside, or a closed ``body``."""

    name: str
    permeability: float = PERMEABILITY
    box: dict[str, Sequence[float]] | None = None
    body: str | None = None
    battery: bool = False      # a battery space (EL4): the report says when it floods

    def __post_init__(self) -> None:
        if (self.body is None) == (self.box is None):
            raise ValueError(f"compartment {self.name}: give a body or a box, not both")
        if not 0 < self.permeability <= 1:
            raise ValueError(f"compartment {self.name}: the permeability must be more than 0 and not more than 1")
        if self.box is not None:
            for k, v in self.box.items():
                if k not in ("x", "y", "z") or len(v) != 2 or not float(v[0]) < float(v[1]):
                    raise ValueError(f"compartment {self.name}: box {k} must be [low, high] with low < high")


@dataclass
class DamageCase:
    """A damage case (DS-02): the compartments that are open to the sea together."""

    name: str
    compartments: list[str]


@dataclass
class Damage:
    compartments: list[Compartment]
    cases: list[DamageCase]
    downflooding: dict[str, list[float]] = field(default_factory=dict)   # added to the loading's points

    @classmethod
    def from_json(cls, data: dict) -> "Damage":
        return cls(compartments=[Compartment(**c) for c in data.get("compartments", [])],
                   cases=[DamageCase(**c) for c in data.get("damage_cases", [])],
                   downflooding={k: list(v) for k, v in data.get("downflooding", {}).items()})

    @classmethod
    def load(cls, path: str | Path) -> "Damage":
        return cls.from_json(json.loads(Path(path).read_text()))

    def case(self, name: str) -> DamageCase:
        for c in self.cases:
            if c.name == name:
                return c
        raise KeyError(f"no damage case {name!r}; there are {[c.name for c in self.cases]}")

    def flooded(self, case: str | DamageCase) -> list[Compartment]:
        dc = self.case(case) if isinstance(case, str) else case
        by_name = {c.name: c for c in self.compartments}
        missing = [n for n in dc.compartments if n not in by_name]
        if missing:
            raise KeyError(f"damage case {dc.name}: no compartment {missing}")
        if not dc.compartments:
            raise ValueError(f"damage case {dc.name} has no compartments")
        return [by_name[n] for n in dc.compartments]


# -- the flooded hull ------------------------------------------------------------------------

def flood_weights(cad: Cad, hull: Hull, compartments: Sequence[Compartment]) -> dict[str, float]:
    """Make the flooded hull in the design (use it inside ``cad.scratch()``): cut the hull at the
    planes of each box compartment. Returns the buoyancy weight of each body: 1 − μ for the
    pieces in a box, −μ for a compartment body, 1 for the rest of the hull."""
    weights = {b: 1.0 for b in hull.bodies}
    for c in compartments:
        if c.body is not None:
            if c.body in weights:
                raise ValueError(f"compartment {c.name}: body {c.body} is a hull body or is in two compartments")
            weights[c.body] = -c.permeability
        else:
            weights = _cut_box(cad, hull, weights, c)
    return weights


def _cut_box(cad: Cad, hull: Hull, weights: dict[str, float], c: Compartment) -> dict[str, float]:
    frame = hull.frame
    axes = {"x": (0, frame.fwd), "y": (1, frame.port), "z": (2, frame.upv)}
    inside = {n: w for n, w in weights.items() if w > 0}
    out = {n: w for n, w in weights.items() if w <= 0}
    for key, (axis, direction) in axes.items():
        if key not in c.box:
            continue
        lo, hi = (float(v) / MM for v in c.box[key])
        for value, keep_above in ((lo, True), (hi, False)):
            p = np.zeros(3)
            p[axis] = value
            origin = frame.to_model(p)
            kept: dict[str, float] = {}
            for name, w in inside.items():
                lo_b, hi_b = _ship_extent(frame, [cad.measure([name])[name]], axis)
                is_in = lo_b >= value - ON_PLANE if keep_above else hi_b <= value + ON_PLANE
                is_out = hi_b <= value + ON_PLANE if keep_above else lo_b >= value - ON_PLANE
                if is_in:
                    kept[name] = w
                elif is_out:
                    out[name] = w
                else:
                    for piece in _split_at(cad, frame, name, origin, direction, []):
                        ctr = cad.measure([piece])[piece].center
                        if ((ctr - origin) @ direction > 0) == keep_above:
                            kept[piece] = w
                        else:
                            out[piece] = w
            inside = kept
    if not inside:
        raise CadError(f"compartment {c.name}: the box does not cut the hull")
    for name, w in inside.items():
        out[name] = w * (1 - c.permeability)
    return out


def flood_fn(compartments: Sequence[Compartment]):
    """The ``flood`` argument of :func:`shipshape.stability.equilibrium` and ``gz_curve``."""
    return lambda cad, hull: flood_weights(cad, hull, compartments)


@with_openings
def damaged_equilibrium(cad: Cad, hull: Hull, compartments: Sequence[Compartment], displacement: float,
                        lcg: float, tcg: float, kg: float, x_ref: float | None = None) -> Floating:
    """The floating position after flooding (DS-03): draft, trim, heel and GM at that attitude."""
    return equilibrium(cad, hull, displacement, lcg, tcg, kg, x_ref=x_ref, flood=flood_fn(compartments))


@with_openings
def upright_gm(cad: Cad, hull: Hull, compartments: Sequence[Compartment], displacement: float,
               lcg: float, tcg: float, kg: float, x_ref: float | None = None) -> float:
    """GM (m) of the damaged ship held upright (heel 0, free trim), as 46 CFR 42.20-12 (d) asks."""
    G = np.array([lcg, tcg, kg]) / MM
    with cad.scratch() as s:
        fl = Floater(cad, hull, s, x_ref, weights=flood_weights(cad, hull, compartments))
        V0 = _target_volume(hull, displacement)
        start = upright_draft(fl, V0)

        def fun(x):
            im = fl.immerse(x[0], x[1], 0.0)
            a, _ = earth_axes(im.u)
            return np.array([(im.volume - V0) / V0, (im.cob - G) @ a]), im

        sol = _newton(fun, np.array([start.level, 0.0]), np.array([STEP_T, STEP_ANGLE]), np.array([VOL_TOL, LEVER_TOL]))
        im = sol.value
        it = fl.waterplane_it(im)
        gm = (it / im.volume + float((im.cob - G) @ im.u)) * MM
        fl.release()
    return gm


# -- damage criteria (DS-05) ------------------------------------------------------------------

#: 46 CFR 42.20-12, conditions of equilibrium after flooding (US load lines; read on 14 Dec 2026
#: at ecfr.gov). (b) progressive flooding and (f) intermediate stages are not checked.
CFR42_DAMAGE = {
    "name": "46 CFR 42.20-12, conditions of equilibrium after flooding",
    "note": "Paragraphs (b) (progressive flooding through pipes and ducts) and (f) (intermediate stages of flooding) "
            "are not checked. The range ends where a downflooding point goes under: give only openings that "
            "are not weathertight.",
    "criteria": [
        {"id": "(a)", "text": "Openings above the final waterline", "kind": "openings_clear", "min": 0.0, "unit": "m"},
        {"id": "(c)", "text": "Angle of heel", "kind": "heel", "max": 15.0, "max_deck_dry": 17.0, "unit": "°"},
        {"id": "(d)", "text": "GM upright, damaged", "kind": "gm_upright", "min": 0.0, "strict": True, "unit": "m"},
        {"id": "(e)", "text": "Range of positive GZ beyond φe", "kind": "range", "min": 20.0, "unit": "°"},
        {"id": "(e)", "text": "Maximum GZ in the range", "kind": "gz_max_range", "range": 20.0, "min": 0.1, "unit": "m"},
        {"id": "(e)", "text": "Area in the range", "kind": "area_range", "range": 20.0, "min": 0.0175, "unit": "m·rad"},
    ],
}

SETS = {"cfr42-damage": CFR42_DAMAGE}


def load_set(spec: str | Path | dict) -> dict:
    """A damage criteria set: a built-in name (``cfr42-damage``), a JSON file, or a dict."""
    if isinstance(spec, dict):
        return spec
    if str(spec) in SETS:
        return SETS[str(spec)]
    return json.loads(Path(spec).read_text())


@dataclass
class DamagedCurve:
    """The damaged GZ curve on the side the ship lists to, as positive heels φ' = s φ and levers
    GZ' = s GZ (s = +1 to starboard, −1 to port)."""

    side: str                 # "starboard" | "port"
    heels: list[float]        # degrees, φ'
    gz: list[float]           # m, GZ'
    phi_e: float              # degrees, the equilibrium heel φ'e
    phi_v: float | None       # degrees, where GZ' goes to zero after φ'e (None: not in the curve)
    phi_f: float | None       # degrees, where the first downflooding point goes under (φ')

    def spline(self) -> Spline:
        return Spline(self.heels, self.gz)


def _side_curve(curve: GzCurve, sign: float, phi_e: float, flood: Sequence[str]) -> DamagedCurve:
    heels = [sign * p.heel for p in curve.points]
    gz = [sign * p.gz for p in curve.points]
    order = np.argsort(heels)
    heels = [float(heels[i]) for i in order]
    gz = [float(gz[i]) for i in order]
    sp = Spline(heels, gz)
    phi_v = None
    start = max(phi_e, heels[0])
    ts = np.linspace(start, heels[-1], 4001)[1:]
    prev_t, prev_v = start, sp(start)
    for t in ts:
        v = sp(t)
        if prev_v > 0 and v <= 0:
            a, b = prev_t, t
            for _ in range(60):
                m = (a + b) / 2
                a, b = (m, b) if sp(m) > 0 else (a, m)
            phi_v = (a + b) / 2
            break
        prev_t, prev_v = t, v
    angles = [curve.flooding.get(n) for n in flood]
    angles = [sign * a for a in angles if a is not None]
    phi_f = min(angles) if angles else None
    return DamagedCurve(side="starboard" if sign > 0 else "port", heels=heels, gz=gz, phi_e=phi_e,
                        phi_v=phi_v, phi_f=phi_f)


def assess(dc: DamagedCurve, gm_upright: float, openings: dict[str, float], deck_dry: bool,
           criteria: str | Path | dict = "cfr42-damage", condition: str = "", displacement: float = float("nan"),
           kg_fluid: float = float("nan")) -> Assessment:
    """Check a damaged GZ curve against a damage criteria set (DS-05).

    Kinds: ``openings_clear`` (the least height of the downflooding points above the final
    waterline, m), ``heel`` (φe; the limit is ``max``, or ``max_deck_dry`` when no deck edge point
    is under water), ``gm_upright`` (GM of the damaged ship held upright), ``range`` (from φe to
    the smaller of φv and φf, degrees), ``gz_max_range`` and ``area_range`` (from φe to the
    smaller of φe + ``range``, φv and φf).
    """
    cs = load_set(criteria)
    sp = dc.spline()
    rad = math.pi / 180
    end = dc.heels[-1]
    stops = [v for v in (dc.phi_v, dc.phi_f) if v is not None]
    stop = min(stops + [end])
    stop_note = ("φv" if dc.phi_v is not None and stop == dc.phi_v else
                 "φf" if dc.phi_f is not None and stop == dc.phi_f else "the end of the curve")
    out = []
    for c in cs["criteria"]:
        kind = c["kind"]
        detail = ""
        if kind == "heel":
            limit = float(c.get("max_deck_dry", c["max"])) if deck_dry else float(c["max"])
            value = dc.phi_e
            detail = f"to {dc.side}; deck edge {'out of' if deck_dry else 'in'} the water"
            out.append(Check(id=c["id"], text=c.get("text", c["id"]), value=value, limit=limit, unit=c.get("unit", "°"),
                             margin=limit - value, passed=bool(value <= limit), detail=detail))
            continue
        limit = float(c["min"])
        if kind == "openings_clear":
            if openings:
                name = min(openings, key=openings.get)
                value = openings[name]
                detail = f"lowest: {name}"
            else:
                value, detail = float("inf"), "no downflooding points given"
        elif kind == "gm_upright":
            value = gm_upright
        elif kind == "range":
            value = max(stop - dc.phi_e, 0.0)
            detail = f"φe {dc.phi_e:.2f}° to {stop_note} {stop:.2f}°"
            if stop == end and dc.phi_v is None:
                detail += " (GZ is still positive there: the true range is larger)"
        elif kind in ("gz_max_range", "area_range"):
            hi = min(dc.phi_e + float(c["range"]), stop)
            if hi > end:
                raise ValueError(f"criterion {c['id']} needs the GZ curve to {hi:.1f}°; it ends at {end}°")
            if hi <= dc.phi_e:
                value = 0.0
            elif kind == "gz_max_range":
                value, at = sp.maximum(dc.phi_e, hi)
                detail = f"at {at:.1f}°"
            else:
                value = sp.integral(dc.phi_e, hi) * rad
                detail = f"φe {dc.phi_e:.2f}° to {hi:.2f}°"
        else:
            raise ValueError(f"unknown damage criterion kind {kind!r}")
        passed = (value > limit) if c.get("strict") else (value >= limit)
        out.append(Check(id=c["id"], text=c.get("text", c["id"]), value=float(value), limit=limit,
                         unit=c.get("unit", ""), margin=float(value - limit), passed=bool(passed), detail=detail))
    return Assessment(set_name=cs["name"], note=cs.get("note", ""), condition=condition, displacement=displacement,
                      kg_fluid=kg_fluid, gm0=gm_upright, flooding_angle=dc.phi_f, checks=out)


# -- a damage case at a loading condition, end to end -----------------------------------------

@dataclass
class DamageStability:
    case: str
    compartments: list[dict]          # name, permeability, box or body
    condition: object                 # loading.ConditionResult
    floating: Floating                # damaged equilibrium
    gm_upright: float                 # m
    curve: GzCurve                    # damaged GZ curve, heels to the side of the list
    damaged: DamagedCurve
    openings: dict[str, float]        # m, height of each downflooding point above the final waterline
    deck_dry: bool                    # no deck edge point under the final waterline
    assessment: Assessment
    battery: list[dict] = field(default_factory=list)   # flooded battery spaces (EL4)

    def as_dict(self) -> dict:
        d = {
            "case": self.case, "compartments": self.compartments, "condition": self.condition.as_dict(),
            "floating": self.floating.as_dict(), "gm_upright": self.gm_upright,
            "gz": [{"heel": p.heel, "gz": p.gz, "draft": p.draft, "trim": p.trim} for p in self.curve.points],
            "side": self.damaged.side, "phi_e": self.damaged.phi_e, "phi_v": self.damaged.phi_v,
            "phi_f": self.damaged.phi_f, "openings": self.openings, "deck_dry": self.deck_dry,
            "criteria": self.assessment.as_dict(), "battery": self.battery,
        }
        return d


def _height(fl: Floating, x_ref: float, p: Sequence[float]) -> float:
    """Height (m) of a ship-frame point (m) above the waterplane of a floating position."""
    u = up_vector(fl.trim_angle, fl.heel)
    level = fl.draft * u[2]
    return float((np.asarray(p, dtype=float) - np.array([x_ref, 0.0, 0.0])) @ u) - level


def damage_stability(cad: Cad, hull: Hull, loading, damage: Damage, condition: str, case: str,
                     criteria: str | Path | dict = "cfr42-damage", heels: Sequence[float] = tuple(range(0, 65, 5)),
                     x_ref: float | None = None) -> DamageStability:
    """A damage case at a loading condition (DS-02 to DS-05): the damaged equilibrium, the GZ
    curve with free trim to the side of the list, and the damage criteria.

    KG includes the free-surface correction of the tanks (as the intact condition). The
    downflooding points are the loading's ``downflooding`` points and the damage file's
    ``downflooding`` points; the deck edge comes from :func:`shipshape.stability.deck_edge`.
    """
    from .stability import deck_edge

    comps = damage.flooded(case)
    res = loading.evaluate(cad, hull, condition)
    fl = damaged_equilibrium(cad, hull, comps, res.displacement, res.lcg, res.tcg, res.kg_fluid, x_ref=x_ref)
    sign = -1.0 if fl.heel < -1e-6 else 1.0
    points = {**loading.downflooding, **damage.downflooding}
    flood = list(points)
    deck = deck_edge(cad, hull)
    run = [sign * float(h) for h in heels if float(h) >= 0]
    curve = gz_curve(cad, hull, res.displacement, res.lcg, res.tcg, res.kg_fluid, run, points=points, x_ref=x_ref,
                     flood=flood_fn(comps))
    gm0 = upright_gm(cad, hull, comps, res.displacement, res.lcg, res.tcg, res.kg_fluid, x_ref=x_ref)
    xr = curve.x_ref
    openings = {k: _height(fl, xr, v) for k, v in points.items()}
    deck_dry = all(_height(fl, xr, v) > 0 for v in deck.values())
    dc = _side_curve(curve, sign, abs(fl.heel), flood)
    a = assess(dc, gm0, openings, deck_dry, criteria, condition=f"{res.name}, {case}", displacement=res.displacement,
               kg_fluid=res.kg_fluid)
    return DamageStability(case=case, compartments=[{k: v for k, v in asdict(c).items() if v is not None and v is not False}
                                                    for c in comps],
                           condition=res, floating=fl, gm_upright=gm0, curve=curve, damaged=dc, openings=openings,
                           deck_dry=deck_dry, assessment=a, battery=battery_spaces(comps, fl, xr))


def battery_spaces(comps: Sequence[Compartment], fl: Floating, x_ref: float) -> list[dict]:
    """The flooded battery spaces of a damage case (EL4): name, the height (m) of the top of the
    space (box top, at the middle of the box) above the damaged waterline, and a note. A space
    from a body has no top height."""
    out = []
    for c in comps:
        if not c.battery:
            continue
        top = None
        if c.box is not None and "z" in c.box:
            mid = {k: (float(c.box[k][0]) + float(c.box[k][1])) / 2 for k in ("x", "y") if k in c.box}
            top = _height(fl, x_ref, [mid.get("x", x_ref), mid.get("y", 0.0), float(c.box["z"][1])])
        note = f"battery space {c.name} is flooded"
        if top is not None and top < 0:
            note += f"; the top of the space is {-top:.3f} m below the damaged waterline"
        out.append({"name": c.name, "top_height": top, "below": None if top is None else bool(top < 0), "note": note})
    return out


# -- margin line and floodable length (DS-06) --------------------------------------------------

#: The margin line is this far (m) below the bulkhead deck at the side.
MARGIN = 0.076


def margin_line(cad: Cad, hull: Hull, n: int = 20, margin: float = MARGIN) -> list[list[float]]:
    """Points (m, ship frame) of the margin line: ``margin`` below the deck edge
    (:func:`shipshape.stability.deck_edge`) at n + 1 stations, on the port side (the line is
    symmetric; the floodable length has no heel)."""
    from .stability import deck_edge

    pts = deck_edge(cad, hull, n)
    return [[p[0], p[1], p[2] - margin] for k, p in sorted(pts.items()) if k.startswith("deck_p")]


@dataclass
class FloodablePoint:
    x: float                  # m, centre of the compartment
    length: float             # m, floodable length
    limited: bool             # True when the compartment reaches an end of the hull before the margin line goes under
    evaluations: int


@dataclass
class FloodableCurve:
    """Floodable length (DS-06) for one permeability: at each centre x, the longest compartment
    (full breadth and depth) that floods with the waterline at or below the margin line."""

    permeability: float
    displacement: float       # t
    lcg: float                # m
    kg: float                 # m
    margin: list[list[float]]  # the margin line points (m)
    intact_clearance: float   # m, least height of the margin line above the intact waterline
    points: list[FloodablePoint] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


def _hull_x(cad: Cad, hull: Hull) -> tuple[float, float]:
    whole = cad.measure(hull.bodies)
    x0, x1 = _ship_extent(hull.frame, list(whole.values()), 0)
    return x0 * MM, x1 * MM


@with_openings
def floodable_length(cad: Cad, hull: Hull, displacement: float, lcg: float, kg: float,
                     centres: Sequence[float], permeability: float = PERMEABILITY,
                     margin: Sequence[Sequence[float]] | None = None, tol: float = 0.01) -> FloodableCurve:
    """The floodable length curve (DS-06) for a displacement (t), LCG and KG (m; TCG = 0).

    At each centre x (m), the compartment is x ± l/2, cut at the hull's ends, full breadth and
    depth, with the permeability μ. Its length l is found by an Illinois search on the clearance
    c(l): the least height of the margin line above the damaged waterline (free trim, no heel).
    c falls as l grows; the floodable length is where c = 0 (to ``tol`` m). When the compartment
    reaches an end of the hull with c > 0, the length is the length to that end (``limited``).
    A compartment that sinks the ship has c < 0.
    """
    x0, x1 = _hull_x(cad, hull)
    x_ref = (x0 + x1) / 2
    marg = [list(map(float, p)) for p in (margin if margin is not None else margin_line(cad, hull))]

    def clearance(xc: float, length: float) -> float:
        if length <= 0:
            fl = equilibrium(cad, hull, displacement, lcg, 0.0, kg, x_ref=x_ref / MM, gm=False)
        else:
            c = Compartment("Floodable", permeability=permeability, box={"x": [xc - length / 2, xc + length / 2]})
            try:
                fl = equilibrium(cad, hull, displacement, lcg, 0.0, kg, x_ref=x_ref / MM, gm=False, flood=flood_fn([c]))
            except (ValueError, CadError):
                return -1.0   # no equilibrium: the ship sinks or the solver cannot hold it
        return min(_height(fl, x_ref, p) for p in marg)

    c0 = clearance(0.0, 0.0)
    if c0 <= 0:
        raise ValueError(f"the margin line is under the intact waterline ({c0:.3f} m)")
    curve = FloodableCurve(permeability=permeability, displacement=displacement, lcg=lcg, kg=kg, margin=marg,
                           intact_clearance=c0)
    for xc in centres:
        xc = float(xc)
        lmax = 2 * min(xc - x0, x1 - xc)
        if lmax <= 0:
            raise ValueError(f"the centre {xc} m is not on the hull ({x0:.3f} to {x1:.3f} m)")
        n = 1
        f_hi = clearance(xc, lmax)
        if f_hi > 0:
            curve.points.append(FloodablePoint(x=xc, length=lmax, limited=True, evaluations=n))
            continue
        lo, hi, f_lo = 0.0, lmax, c0
        side = 0
        length = lmax * f_lo / (f_lo - f_hi)
        while hi - lo > tol:
            f = clearance(xc, length)
            n += 1
            if f > 0:
                lo, f_lo = length, f
                if side == -1:
                    f_hi /= 2
                side = -1
            else:
                hi, f_hi = length, f
                if side == 1:
                    f_lo /= 2
                side = 1
            if abs(f) < 1e-4:
                lo = hi = length
                break
            length = lo + (hi - lo) * f_lo / (f_lo - f_hi)
            # Keep the next try off the bracket's ends, so that the bracket closes.
            length = min(max(length, lo + tol / 2), hi - tol / 2) if hi - lo > tol else length
            if n > 40:
                raise CadError(f"floodable length at x = {xc} m: no result after 40 tries")
        curve.points.append(FloodablePoint(x=xc, length=(lo + hi) / 2, limited=False, evaluations=n))
    return curve
