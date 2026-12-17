"""Floating position and large-angle stability on the exact B-rep (spec HS-05, ST-01 to ST-03).

Method: cut the hull with an inclined waterplane (``solid.split_body`` with ``{origin, normal}``)
and measure the submerged pieces. A Newton solver with Broyden updates finds the waterplane
that gives the target volume and puts the centre of buoyancy B on the vertical through the
centre of gravity G. All temporary geometry is undone with a checkpoint.

Conventions (ship frame, as :mod:`shipshape.frame`):

- The attitude is a level, a trim angle θ and a heel angle φ. The level is the height of the
  waterplane, along the earth's up direction, above the point (x_ref, 0, 0) on the baseline. It
  changes smoothly at all heels (the draft on the centreplane does not near 90°). In the ship frame, the earth's up direction is
  u = (sin θ, cos θ sin φ, cos θ cos φ). θ > 0 is trim by the stern (bow up); φ > 0 is heel to
  starboard (the port side goes up).
- The waterplane is the plane through (x_ref, 0, 0) + level·u, normal to u. The draft T is
  where it crosses the centreplane at x_ref. The trim in m is T_AP − T_FP, from the drafts at AP
  and FP on the centreplane.
- GZ is the horizontal distance from G to the vertical through B, positive when the buoyancy
  turns the ship back to upright: GZ = (B − G) · h, with h the horizontal direction at right
  angles to the ship's x axis, to the low side.

Results are SI: m, m³, t, degrees.

The floating position, GZ curves and the deck edge are in marinekit (``marinekit.stability``,
Shipshape 0.8.0). The KN table and the condition stability with the criteria stay here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np

from .cad import Cad
from .hydrostatics import Hull, _ship_extent, with_openings
from .units import MM

from marinekit.stability import (  # noqa: F401 (moved names, kept here for old imports)
    up_vector,
    earth_axes,
    Immersion,
    Floater,
    _Solve,
    _newton,
    VOL_TOL,
    LEVER_TOL,
    STEP_T,
    STEP_ANGLE,
    Floating,
    _target_volume,
    upright_draft,
    equilibrium,
    _floating,
    GzPoint,
    GzCurve,
    _first_under,
    gz_curve,
    deck_edge,
)


@dataclass
class KnTable:
    """KN cross curves (ST-02): ``kn[i, j]`` at displacement i and heel j (m), with free trim
    for G at the upright LCB (KG = 0)."""

    displacements: list[float]  # t
    heels: list[float]          # degrees
    kn: np.ndarray              # m
    lcg: list[float]            # m, the LCG used at each displacement (the upright LCB)


@with_openings
def kn_table(cad: Cad, hull: Hull, displacements: Sequence[float], heels: Sequence[float] = tuple(range(0, 85, 5)),
             x_ref: float | None = None) -> KnTable:
    """KN cross curves (ST-02). For each displacement, G is on the baseline at the upright
    even-keel LCB and on the centreplane, so KN = GZ for KG = 0. Then GZ = KN − KG sin φ."""
    kn = np.zeros((len(displacements), len(heels)))
    lcgs = []
    for i, disp in enumerate(displacements):
        with cad.scratch() as s:
            fl = Floater(cad, hull, s, x_ref)
            im = upright_draft(fl, _target_volume(hull, disp))
            lcb = im.cob[0] * MM
        lcgs.append(lcb)
        c = gz_curve(cad, hull, disp, lcb, 0.0, 0.0, heels, x_ref=x_ref)
        kn[i] = c.gz
    return KnTable(displacements=list(displacements), heels=list(heels), kn=kn, lcg=lcgs)


# -- deck edge (ST-03) -------------------------------------------------------------------------

@dataclass
class ConditionStability:
    condition: object          # loading.ConditionResult
    floating: Floating         # at KG corrected for free surface
    curve: GzCurve
    assessment: object         # criteria.Assessment


def condition_stability(cad: Cad, hull: Hull, loading, condition: str, criteria="is2008-2.2",
                        heels: Sequence[float] = tuple(range(0, 85, 5)), x_ref: float | None = None) -> ConditionStability:
    """Equilibrium, the GZ curve with free trim and the criteria for a loading condition.

    KG is corrected for free surface: KG_fluid = KG + ΣFSM / Δ, so GZ = GZ_solid − (ΣFSM / Δ) sin φ.
    The downflooding angle φf is the smallest immersion angle of the loading's ``downflooding``
    points (ST-03).

    When the criteria set has the weather criterion (Part A, 2.3), the loading's ``weather`` entry
    gives its inputs (all optional)::

        "weather": {"windage": [{"name": "Wheelhouse", "area": 14.0, "z": 5.2}],
                    "hull_windage": true, "bilge_keel_area": 0.0, "sharp_bilge": false,
                    "roll_period": null, "deck_edge": true}

    ``windage`` items are lateral areas (m²) above the waterline with their centre height (m above
    the baseline): deckhouses, masts, deck cargo. With ``hull_windage`` (default true) the hull's
    own profile above and below the waterline comes from the design (:func:`weather.windage`);
    without it, Z is measured to half the mean draught. With ``windage_from_assembly`` (AS-10),
    the lateral area above and below the waterline is the side silhouette of the hull and of all
    the assembly's bodies with the roles in ``assembly.WINDAGE_ROLES``
    (:func:`weather.silhouette`), in place of the hull's profile. Typed ``windage`` items are
    still added: use them only for what the assembly does not model. With ``deck_edge`` (default true) the deck
    edge immersion angle comes from :func:`deck_edge`. The wind can heel the ship to either side:
    with TCG = 0 the two sides are the same; with TCG ≠ 0 the curve is also found to port and the
    worse side counts.
    """
    from .criteria import assess, needs_weather

    res = loading.evaluate(cad, hull, condition)
    fl = equilibrium(cad, hull, res.displacement, res.lcg, res.tcg, res.kg_fluid, x_ref=x_ref)
    points = dict(loading.downflooding)
    flood = list(loading.downflooding)
    weather_on = needs_weather(criteria)
    wcfg = dict(loading.weather) if weather_on else {}
    deck: dict[str, list[float]] = {}
    if weather_on and wcfg.get("deck_edge", True):
        deck = deck_edge(cad, hull)
        points.update(deck)
    symmetric = abs(res.tcg) < 1e-9
    if weather_on and symmetric:
        # A heel to port by φ is the mirror of a heel to starboard by φ: mirror the points.
        points.update({f"{k}~": [v[0], -v[1], v[2]] for k, v in list(points.items())})
    curve = gz_curve(cad, hull, res.displacement, res.lcg, res.tcg, res.kg_fluid, heels, points=points, x_ref=x_ref)
    phi_f = curve.first_immersion(flood) if flood else None
    weather = None
    if weather_on:
        weather = _weather_both_sides(cad, hull, loading, res, fl, curve, heels, points, flood, deck, symmetric, wcfg, x_ref)
    a = assess(curve.heel, curve.gz, fl.gmt if fl.gmt is not None else float("nan"), criteria, phi_f,
               condition=res.name, displacement=res.displacement, kg_fluid=res.kg_fluid, weather=weather)
    return ConditionStability(res, fl, curve, a)


def _weather_both_sides(cad, hull, loading, res, fl, curve, heels, points, flood, deck, symmetric, wcfg, x_ref):
    """Part A, 2.3 with the wind to starboard and to port (weather.WeatherResult for each)."""
    from .criteria import Spline
    from .hydrostatics import upright
    from .weather import WeatherInputs, combine, weather, windage

    lpp = (hull.lpp if hull.lpp is not None else None)
    whole = cad.measure(hull.bodies)
    x0, x1 = _ship_extent(hull.frame, list(whole.values()), 0)
    y0, y1 = _ship_extent(hull.frame, list(whole.values()), 1)
    L = (lpp if lpp is not None else x1) * MM
    d = (fl.draft_ap + fl.draft_fp) / 2
    ap, fp = fl.draft_ap, fl.draft_fp

    def wl(x: float) -> float:
        return ap + (fp - ap) * x / L

    parts = [(float(w["area"]), float(w["z"])) for w in wcfg.get("windage", [])]
    under_z = d / 2
    if wcfg.get("windage_from_assembly", False):
        from .assembly import read
        from .weather import silhouette

        asm = read(cad, hull.frame)
        bodies = list(dict.fromkeys(list(hull.bodies) + asm.windage_bodies()))
        prof = silhouette(cad, bodies, hull.frame, wl)
        parts.append((prof.area_above, prof.z_above))
        under_z = prof.z_below
    elif wcfg.get("hull_windage", True):
        prof = windage(cad, hull, wl)
        parts.append((prof.area_above, prof.z_above))
        under_z = prof.z_below
    A, zA = combine(parts)
    if not A > 0:
        raise ValueError("the weather criterion needs a windage area: give 'windage' items or use the hull's")
    (row,) = upright(cad, hull, [d])
    if symmetric:
        port_curve = None
        heels_all = sorted(set([-h for h in curve.heel] + list(curve.heel)))
        gz_of = {float(p.heel): p.gz for p in curve.points}
        gz_all = [gz_of[h] if h >= 0 else -gz_of[-h] for h in heels_all]
    else:
        port_heels = [-h for h in heels]
        port_pts = {k: v for k, v in points.items() if not k.endswith("~")}
        port_curve = gz_curve(cad, hull, res.displacement, res.lcg, res.tcg, res.kg_fluid, port_heels,
                              points=port_pts, x_ref=x_ref)
        merged = {float(p.heel): p.gz for p in port_curve.points}
        merged.update({float(p.heel): p.gz for p in curve.points})
        heels_all = sorted(merged)
        gz_all = [merged[h] for h in heels_all]
    sp = Spline(heels_all, gz_all)
    lo, hi = heels_all[0], heels_all[-1]
    out = []
    for side, sgn in (("starboard", 1.0), ("port", -1.0)):
        if side == "starboard":
            f_names, d_names, src = flood, [k for k in deck if k.startswith("deck_s")], curve
        elif symmetric:
            f_names = [f"{k}~" for k in flood]
            d_names = [f"{k}~" for k in deck if k.startswith("deck_p")]
            src = curve
        else:
            f_names, d_names, src = flood, [k for k in deck if k.startswith("deck_p")], port_curve
        phi_f = src.first_immersion(f_names) if f_names else None
        deck_angle = src.first_immersion(d_names) if d_names else None
        if phi_f is not None:
            phi_f = abs(phi_f)
        if deck_angle is not None:
            deck_angle = abs(deck_angle)
        w = WeatherInputs(displacement=res.displacement, windage_area=A, windage_z=zA, underwater_z=under_z,
                          breadth=(y1 - y0) * MM, draft=d, lwl=row.lwl, cb=row.cb, kg=res.kg_fluid,
                          gm=fl.gmt if fl.gmt is not None else float("nan"),
                          bilge_keel_area=float(wcfg.get("bilge_keel_area", 0.0)),
                          sharp_bilge=bool(wcfg.get("sharp_bilge", False)), roll_period=wcfg.get("roll_period"),
                          deck_edge_angle=deck_angle)
        g = (lambda p, s=sgn: s * sp(s * p))
        if sgn > 0:
            area = sp.integral
            rng = (lo, hi)
        else:
            area = (lambda a, b: -sp.integral(-b, -a))
            rng = (-hi, -lo)
        out.append(weather(g, area, rng, w, phi_f, side))
        if symmetric:
            out[-1].warnings = list(out[-1].warnings)
    return out
