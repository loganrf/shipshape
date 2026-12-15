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
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Sequence

import numpy as np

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


class Spline:
    """A natural cubic spline through (x, y)."""

    def __init__(self, x: Sequence[float], y: Sequence[float]) -> None:
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        if len(x) < 2 or np.any(np.diff(x) <= 0):
            raise ValueError("the heels must rise")
        n = len(x)
        h = np.diff(x)
        A = np.zeros((n, n))
        r = np.zeros(n)
        A[0, 0] = A[-1, -1] = 1.0
        for i in range(1, n - 1):
            A[i, i - 1], A[i, i], A[i, i + 1] = h[i - 1], 2 * (h[i - 1] + h[i]), h[i]
            r[i] = 6 * ((y[i + 1] - y[i]) / h[i] - (y[i] - y[i - 1]) / h[i - 1])
        self.m = np.linalg.solve(A, r) if n > 2 else np.zeros(n)
        self.x, self.y, self.h = x, y, h

    def _seg(self, t: float) -> int:
        return int(min(max(np.searchsorted(self.x, t) - 1, 0), len(self.x) - 2))

    def __call__(self, t: float) -> float:
        i = self._seg(t)
        x, y, m, h = self.x, self.y, self.m, self.h[i]
        a, b = x[i + 1] - t, t - x[i]
        return float(m[i] * a**3 / (6 * h) + m[i + 1] * b**3 / (6 * h)
                     + (y[i] / h - m[i] * h / 6) * a + (y[i + 1] / h - m[i + 1] * h / 6) * b)

    def integral(self, lo: float, hi: float) -> float:
        """∫ from lo to hi, exact for the spline (Simpson's rule on each cubic piece)."""
        if hi <= lo:
            return 0.0
        cuts = [lo] + [v for v in self.x if lo < v < hi] + [hi]
        return sum((b - a) / 6 * (self(a) + 4 * self((a + b) / 2) + self(b)) for a, b in zip(cuts, cuts[1:]))

    def maximum(self, lo: float, hi: float) -> tuple[float, float]:
        """The largest value on [lo, hi] and where it is (dense search, then golden section)."""
        ts = np.linspace(lo, hi, 2001)
        vs = [self(t) for t in ts]
        k = int(np.argmax(vs))
        a, b = ts[max(k - 1, 0)], ts[min(k + 1, len(ts) - 1)]
        g = (math.sqrt(5) - 1) / 2
        for _ in range(60):
            c, d = b - g * (b - a), a + g * (b - a)
            if self(c) > self(d):
                b = d
            else:
                a = c
        t = (a + b) / 2
        return self(t), t


@dataclass
class Check:
    """One criterion's result (ST-06)."""

    id: str
    text: str
    value: float
    limit: float
    unit: str
    margin: float         # value − limit
    passed: bool
    detail: str = ""
    #: "" for a normal result; "edge" when the largest GZ is at the last computed heel (the value
    #: is a lower limit); "undefined" when the value has no meaning (no positive GZ).
    flag: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class Assessment:
    set_name: str
    note: str
    condition: str
    displacement: float
    kg_fluid: float
    gm0: float
    flooding_angle: float | None
    checks: list[Check]
    weather: list = field(default_factory=list)   # weather.WeatherResult, one for each side

    @property
    def passed(self) -> bool:
        return all(c.passed for c in self.checks)

    def as_dict(self) -> dict:
        d = asdict(self)
        d["passed"] = self.passed
        return d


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


def _at_edge(at: float, stop: float, end: float) -> bool:
    """True when a maximum at ``at`` is at the last computed heel ``end`` (not at a stop before
    it, such as the downflooding angle)."""
    return math.isfinite(at) and stop >= end and at >= end - 1e-3


def load_set(spec: str | Path | dict) -> dict:
    """A criteria set: a built-in name (``is2008-2.2``), a JSON file, or a dict."""
    if isinstance(spec, dict):
        return spec
    if str(spec) in SETS:
        return SETS[str(spec)]
    return json.loads(Path(spec).read_text())


def assess(heels: Sequence[float], gz: Sequence[float], gm0: float, criteria: str | Path | dict = "is2008-2.2",
           flooding_angle: float | None = None, condition: str = "", displacement: float = float("nan"),
           kg_fluid: float = float("nan"), weather: Sequence | None = None, gz_tol: float = 1e-6) -> Assessment:
    """Check a GZ curve (degrees, m) against a criteria set (ST-04, ST-05).

    ``gz_tol`` (m): a largest GZ of this value or less is not positive (numerical noise of a
    curve that is zero, for example a circular section with G at its centre)."""
    cs = load_set(criteria)
    sp = Spline(heels, gz)
    end = float(heels[-1])
    rad = math.pi / 180
    out = []
    for c in cs["criteria"]:
        kind = c["kind"]
        if kind.startswith("weather_"):
            out.append(_weather_check(c, weather))
            continue
        limit = float(c["min"])
        detail = ""
        flag = ""
        stop = min(end, flooding_angle) if (c.get("to_flooding") and flooding_angle is not None) else end
        if kind == "area":
            hi = float(c["to"])
            if c.get("to_flooding") and flooding_angle is not None and flooding_angle < hi:
                hi = flooding_angle
                detail = f"to φf = {flooding_angle:.2f}°"
            if hi > end:
                raise ValueError(f"criterion {c['id']} needs the GZ curve to {hi}°; it ends at {end}°")
            value = sp.integral(float(c["from"]), hi) * rad
        elif kind == "gz_max_from":
            lo = float(c["from"])
            value, at = sp.maximum(lo, stop) if stop > lo else (float("nan"), float("nan"))
            detail = f"at {at:.1f}°"
            if _at_edge(at, stop, end):
                flag = "edge"
                detail += " (the last heel: GZ can be larger at a larger heel)"
        elif kind == "angle_of_max_gz":
            top, value = sp.maximum(float(heels[0]), stop)
            if not top > gz_tol:
                value, flag = float("nan"), "undefined"
                detail = "GZ is not positive at any heel: the angle of maximum GZ is not defined"
            elif _at_edge(value, stop, end):
                flag = "edge"
                detail = f"the last heel: the true angle is {end:.1f}° or more"
        elif kind == "gm0":
            value = gm0
        elif kind == "gz_at":
            value = sp(float(c["at"]))
        else:
            raise ValueError(f"unknown criterion kind {kind!r}")
        passed = bool(value >= limit) if not math.isnan(value) else False
        out.append(Check(id=c["id"], text=c.get("text", c["id"]), value=float(value), limit=limit,
                         unit=c.get("unit", ""), margin=float(value - limit), passed=passed, detail=detail,
                         flag=flag))
    return Assessment(set_name=cs["name"], note=cs.get("note", ""), condition=condition, displacement=displacement,
                      kg_fluid=kg_fluid, gm0=gm0, flooding_angle=flooding_angle, checks=out,
                      weather=list(weather) if weather and needs_weather(cs) else [])
