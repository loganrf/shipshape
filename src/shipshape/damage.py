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

The compartments, the flooded hull, the damaged curve on one side and the floodable length
are in marinekit (``marinekit.damage``, Shipshape 0.8.0). The 46 CFR 42.20-12 set and the damage
stability of a condition stay here.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Sequence


from .cad import Cad
from .criteria import Assessment, Check
from .hydrostatics import Hull
from .stability import Floating, GzCurve, gz_curve

from marinekit.damage import (  # noqa: F401 (moved names, kept here for old imports)
    PERMEABILITY,
    Compartment,
    DamageCase,
    Damage,
    flood_weights,
    _cut_box,
    flood_fn,
    damaged_equilibrium,
    upright_gm,
    DamagedCurve,
    _side_curve,
    _height,
    battery_spaces,
    MARGIN,
    margin_line,
    FloodablePoint,
    FloodableCurve,
    _hull_x,
    floodable_length,
)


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
