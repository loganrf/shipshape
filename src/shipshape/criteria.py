"""Stability criteria (spec ST-04 to ST-06).

A criteria set is JSON: a name, a note and a list of checks. Each check has an ``id``, a
``text``, a ``kind`` and a limit (``min``)::

    {"id": "2.2.1.1", "kind": "area", "from": 0, "to": 30, "min": 0.055}
    {"id": "2.2.1.3", "kind": "area", "from": 30, "to": 40, "to_flooding": true, "min": 0.030}
    {"id": "2.2.2",   "kind": "gz_max_from", "from": 30, "min": 0.20}
    {"id": "2.2.3",   "kind": "angle_of_max_gz", "min": 25}
    {"id": "2.2.4",   "kind": "gm0", "min": 0.15}

Kinds:

- ``area``: the area under the GZ curve (m·rad) from ``from`` to ``to`` degrees. With
  ``to_flooding``, ``to`` is the smaller of ``to`` and the downflooding angle φf.
- ``gz_max_from``: the largest GZ (m) at ``from`` degrees or more, to the end of the curve (or
  to φf with ``to_flooding``).
- ``angle_of_max_gz``: the heel (degrees) of the largest GZ. When GZ is not positive at any heel
  (the largest GZ is ``gz_tol`` or less), the angle is not defined: the value is NaN and the
  check fails (flag ``undefined``).
- ``gm0``: the initial GM (m), corrected for free surface.
- ``gz_at``: GZ (m) at ``at`` degrees.
- ``weather_heel``: the steady wind heel θ0 of Part A, 2.3 (degrees). Its limit is ``max``: 16°,
  or 80 % of the deck edge immersion angle when that is less.
- ``weather_area``: area b of Part A, 2.3 (m·rad). Its limit is area a.

The two weather kinds need the results of :func:`shipshape.weather.weather`, one for each side
the wind can heel the ship to; the worse side counts.

Between the computed heels, GZ is a natural cubic spline. A file can hold a user set (ST-05).

When the largest GZ of ``gz_max_from`` or ``angle_of_max_gz`` is at the last computed heel, the
true maximum can be at a larger heel. The check then has the flag ``edge``: its value is a lower
limit (the true value is the same or more), and the curve must go to a larger heel to find it.

The spline, the checks and the criteria engine are in marinekit (``marinekit.criteria``,
Shipshape 0.8.0). The IS Code sets and the weather criterion kinds stay here.
"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence


from marinekit import criteria as _engine
from marinekit.criteria import Assessment, Check, Spline, _at_edge  # noqa: F401 (moved names, kept here for old imports)

#: IMO Resolution MSC.267(85), Part A, 2.2 (checked against the text on 12 Dec 2026; see
#: docs/is-code-check.md). Part A, 2.3 (the weather criterion) is also mandatory and is not in
#: this set, so the set is "Part A, 2.2", not the general criteria (Q-08).
IS_CODE_2_2 = {
    "name": "IMO 2008 IS Code, Part A, 2.2",
    "note": "Part A, 2.3 (severe wind and rolling, the weather criterion) is also mandatory and is not checked here.",
    "criteria": [
        {"id": "2.2.1.1", "text": "Area 0° to 30°", "kind": "area", "from": 0, "to": 30, "min": 0.055, "unit": "m·rad"},
        {"id": "2.2.1.2", "text": "Area 0° to 40° or φf", "kind": "area", "from": 0, "to": 40, "to_flooding": True,
         "min": 0.090, "unit": "m·rad"},
        {"id": "2.2.1.3", "text": "Area 30° to 40° or φf", "kind": "area", "from": 30, "to": 40, "to_flooding": True,
         "min": 0.030, "unit": "m·rad"},
        {"id": "2.2.2", "text": "GZ at 30° or more", "kind": "gz_max_from", "from": 30, "min": 0.20, "unit": "m"},
        {"id": "2.2.3", "text": "Angle of maximum GZ", "kind": "angle_of_max_gz", "min": 25, "unit": "°"},
        {"id": "2.2.4", "text": "Initial GM0", "kind": "gm0", "min": 0.15, "unit": "m"},
    ],
}

#: Part A, 2.2 and 2.3 together: the general criteria of Part A, chapter 2.
IS_CODE_GENERAL = {
    "name": "IMO 2008 IS Code, Part A, chapter 2 (general criteria: 2.2 and 2.3)",
    "note": "2.3 uses the tables of 2.3.4. Check its windage inputs: the hull's profile comes from the design; "
            "add deckhouses, masts and deck cargo as windage items.",
    "criteria": IS_CODE_2_2["criteria"] + [
        {"id": "2.3.1.1", "text": "Steady wind heel θ0", "kind": "weather_heel", "max": 16, "unit": "°"},
        {"id": "2.3.1.2", "text": "Area b ≥ area a", "kind": "weather_area", "unit": "m·rad"},
    ],
}

SETS = {"is2008-2.2": IS_CODE_2_2, "is2008-general": IS_CODE_GENERAL}


def needs_weather(spec: str | Path | dict) -> bool:
    return any(c["kind"].startswith("weather_") for c in load_set(spec)["criteria"])


def _weather_check(c: dict, results: Sequence | None) -> Check:
    """A weather criterion: the worse of the sides in ``results`` (weather.WeatherResult)."""
    if not results:
        raise ValueError(f"criterion {c['id']} needs the weather criterion inputs (a 'weather' entry in the loading file)")
    if c["kind"] == "weather_heel":
        worst = max(results, key=lambda w: w.theta0 - min(w.theta0_limit, float(c.get("max", 16))))
        limit = min(worst.theta0_limit, float(c.get("max", 16)))
        value, margin = worst.theta0, limit - worst.theta0
        detail = f"wind to {worst.direction}; lw1 = {worst.lw1:.4f} m"
    elif c["kind"] == "weather_area":
        worst = min(results, key=lambda w: w.area_b - w.area_a)
        value, limit, margin = worst.area_b, worst.area_a, worst.area_b - worst.area_a
        detail = (f"wind to {worst.direction}; θ1 = {worst.theta1:.1f}°, θ2 = {worst.theta2:.1f}°, "
                  f"lw2 = {worst.lw2:.4f} m")
    else:
        raise ValueError(f"unknown criterion kind {c['kind']!r}")
    if worst.warnings:
        detail += "; " + "; ".join(worst.warnings)
    return Check(id=c["id"], text=c.get("text", c["id"]), value=float(value), limit=float(limit),
                 unit=c.get("unit", ""), margin=float(margin), passed=bool(margin >= 0), detail=detail)


def load_set(spec: str | Path | dict) -> dict:
    """A criteria set: a built-in name (``is2008-2.2``), a JSON file, or a dict."""
    return _engine.load_set(spec, SETS)


def assess(heels: Sequence[float], gz: Sequence[float], gm0: float, criteria: str | Path | dict = "is2008-2.2",
           flooding_angle: float | None = None, condition: str = "", displacement: float = float("nan"),
           kg_fluid: float = float("nan"), weather: Sequence | None = None, gz_tol: float = 1e-6) -> Assessment:
    """Check a GZ curve (degrees, m) against a criteria set (ST-04, ST-05), with the weather
    criterion kinds of Part A, 2.3 (``marinekit.criteria.assess``).

    ``gz_tol`` (m): a largest GZ of this value or less is not positive (numerical noise of a
    curve that is zero, for example a circular section with G at its centre)."""
    cs = load_set(criteria)
    a = _engine.assess(heels, gz, gm0, cs, flooding_angle=flooding_angle, condition=condition,
                       displacement=displacement, kg_fluid=kg_fluid, gz_tol=gz_tol,
                       other=lambda c: _weather_check(c, weather) if c["kind"].startswith("weather_") else None)
    a.weather = list(weather) if weather and needs_weather(cs) else []
    return a
