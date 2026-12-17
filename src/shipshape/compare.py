"""Baseline and compare (phase 6, step A3; spec AS-08, AS-09).

A user starts with an abstract hull and an estimate of the lightship, then makes a detailed
assembly. The compare shows how far the assembly is from the abstract assumptions.

- :func:`save_baseline` runs each loading condition on the abstract design (equilibrium, GZ,
  criteria) and keeps the inputs and the results in one record (JSON).
- :func:`compare` runs the same conditions on the assembly. The lightship weight groups of the
  assembly replace the baseline groups of the same name. A baseline group that has no
  sub-assembly of its name is "not modelled": its baseline value stays in the conditions, so a
  compare is useful before the assembly is complete. The deadweight items and the tank fills
  are those of the baseline.

Weight groups of the baseline: a lightship item's ``weight_group``, else its name (without the
prefix ``Estimate: `` or ``Assembly: ``). Give the items of an estimate a ``weight_group`` with
the name of the sub-assembly that will replace them, for example ``Hull structure``.

Flags: a change larger than a limit. The limits are user settings. The defaults (5 % of the
lightship mass, 0.05 m of draft, 10 % of GMt) have no reference. A criterion that passed and now
fails is always a flag.

Units: t, m, degrees.

The records, the weight groups, the loading data of the assembly and the report are in marinekit
(``marinekit.compare``, Shipshape 0.8.0). The runs of the conditions stay here.
"""

from __future__ import annotations

import copy
import datetime as _dt
from typing import Sequence

import numpy as np

from .assembly import Assembly
from .cad import Cad
from .hydrostatics import Hull
from .loading import Loading

from marinekit.compare import (  # noqa: F401 (moved names, kept here for old imports)
    FORMAT,
    LIMITS,
    NO_REFERENCE,
    group_name,
    _groups,
    hull_signature,
    Baseline,
    _lightship_conditions,
    assembly_loading,
    Comparison,
    _change,
    _f,
    report,
)


def run_conditions(cad: Cad, hull: Hull, loading: Loading, names: Sequence[str], criteria="is2008-2.2",
                   heels: Sequence[float] = tuple(range(0, 85, 5))) -> list[dict]:
    """Equilibrium, GZ and criteria of each condition, as a short record."""
    from .stability import condition_stability

    out = []
    for name in names:
        cs = condition_stability(cad, hull, loading, name, criteria, heels)
        gz = cs.curve.gz
        i = int(np.argmax(gz))
        f = cs.floating
        out.append({
            "name": name, "displacement": cs.condition.displacement, "lcg": cs.condition.lcg,
            "kg": cs.condition.kg, "kg_fluid": cs.condition.kg_fluid,
            "draft": f.draft, "draft_ap": f.draft_ap, "draft_fp": f.draft_fp, "trim": f.trim, "heel": f.heel,
            "gmt": f.gmt, "gz_max": float(gz[i]), "heel_gz_max": float(cs.curve.heel[i]),
            "criteria": [{"id": c.id, "text": c.text, "value": c.value, "limit": c.limit, "unit": c.unit,
                          "passed": c.passed} for c in cs.assessment.checks],
            "passed": cs.assessment.passed,
        })
    return out


def _criteria(spec) -> str | dict:
    """A built-in set stays a name; a file is kept as its content, so the baseline is complete."""
    from .criteria import SETS, load_set

    return str(spec) if isinstance(spec, str) and spec in SETS else load_set(spec)


def save_baseline(cad: Cad, hull: Hull, data: dict, name: str, criteria: str = "is2008-2.2",
                  conditions: Sequence[str] | None = None, heels: Sequence[float] = tuple(range(0, 85, 5)),
                  date: str | None = None) -> Baseline:
    """A baseline (AS-08) of the design as it is: the inputs and the result of each condition."""
    if not str(name).strip():
        raise ValueError("give the baseline a name")
    loading = Loading.from_json(data)
    names = _lightship_conditions(data, conditions)
    if not names:
        raise ValueError("the loading data has no condition")
    used = {n for c in data.get("conditions", []) if c["name"] in names for n in c.get("items", [])}
    items = [i for i in data.get("items", []) if i["name"] in used]
    return Baseline(name=str(name).strip(), date=date or _dt.date.today().isoformat(), hull=hull_signature(cad, hull),
                    criteria=_criteria(criteria), heels=[float(h) for h in heels],
                    loading=copy.deepcopy(data), groups=_groups(items, cad, hull, loading),
                    conditions=run_conditions(cad, hull, loading, names, criteria, heels))


def compare(cad: Cad, base: Baseline, asm: Assembly, hull: Hull, limits: dict | None = None) -> Comparison:
    """Compare the assembly with a baseline (AS-09)."""
    lim = {**LIMITS, **(limits or {})}
    data, modelled, not_modelled = assembly_loading(base, asm)
    loading = Loading.from_json(data)
    names = [c["name"] for c in base.conditions]
    now = run_conditions(cad, hull, loading, names, base.criteria, base.heels)
    light0 = sum(g["mass"] for g in base.groups)
    notes = [NO_REFERENCE] if limits is None or lim == LIMITS else []

    groups = []
    asm_groups = {g.name: g for g in asm.groups() if g.mass > 0}
    for g in base.groups:
        a = asm_groups.get(g["name"])
        row = {"name": g["name"], "status": "modelled" if a else "not modelled",
               "baseline": {k: g[k] for k in ("mass", "lcg", "tcg", "vcg")},
               "assembly": ({"mass": a.mass, "lcg": a.lcg, "tcg": a.tcg, "vcg": a.vcg} if a else None)}
        groups.append(row)
    for name, a in asm_groups.items():
        if name not in {g["name"] for g in base.groups}:
            groups.append({"name": name, "status": "new", "baseline": None,
                           "assembly": {"mass": a.mass, "lcg": a.lcg, "tcg": a.tcg, "vcg": a.vcg}})
    for row in groups:
        m0 = row["baseline"]["mass"] if row["baseline"] else 0.0
        m1 = row["assembly"]["mass"] if row["assembly"] else m0
        row["change"] = m1 - m0
        row["change_pct"] = 100.0 * (m1 - m0) / m0 if m0 > 0 else None
        row["flag"] = light0 > 0 and abs(m1 - m0) > lim["mass_pct"] / 100.0 * light0
    used = [{"mass": r["assembly"]["mass"] if r["assembly"] else r["baseline"]["mass"],
             "c": r["assembly"] if r["assembly"] else r["baseline"]} for r in groups]
    m1 = sum(u["mass"] for u in used)
    c1 = (sum(u["mass"] * np.array([u["c"]["lcg"], u["c"]["tcg"], u["c"]["vcg"]]) for u in used) / m1) if m1 > 0 else np.zeros(3)
    c0 = (sum(g["mass"] * np.array([g["lcg"], g["tcg"], g["vcg"]]) for g in base.groups) / light0) if light0 > 0 else np.zeros(3)
    lightship = {"baseline": {"mass": light0, "lcg": float(c0[0]), "tcg": float(c0[1]), "vcg": float(c0[2])},
                 "assembly": {"mass": m1, "lcg": float(c1[0]), "tcg": float(c1[1]), "vcg": float(c1[2])},
                 "change": m1 - light0, "change_pct": 100.0 * (m1 - light0) / light0 if light0 > 0 else None,
                 "flag": light0 > 0 and abs(m1 - light0) > lim["mass_pct"] / 100.0 * light0,
                 "modelled": modelled, "not_modelled": not_modelled}

    conds, crit = [], []
    for b, a in zip(base.conditions, now):
        rows = []
        for q in ("displacement", "kg_fluid", "draft", "trim", "heel", "gmt", "gz_max", "heel_gz_max"):
            ch = _change(b[q], a[q])
            flag = False
            if ch is not None:
                if q == "draft":
                    flag = abs(ch) > lim["draft_m"]
                elif q == "gmt" and b[q]:
                    flag = abs(ch) > lim["gmt_pct"] / 100.0 * abs(b[q])
            rows.append({"quantity": q, "baseline": b[q], "assembly": a[q], "change": ch, "flag": flag})
        conds.append({"name": b["name"], "rows": rows, "passed": {"baseline": b["passed"], "assembly": a["passed"]}})
        after = {c["id"]: c for c in a["criteria"]}
        for c in b["criteria"]:
            n = after.get(c["id"])
            crit.append({"condition": b["name"], "id": c["id"], "text": c["text"], "unit": c["unit"], "limit": c["limit"],
                         "baseline": c["value"], "baseline_passed": c["passed"],
                         "assembly": n["value"] if n else None, "assembly_passed": n["passed"] if n else None,
                         "flag": bool(c["passed"] and n is not None and not n["passed"])})
    sig = hull_signature(cad, hull)
    changed = (abs(sig["volume"] - base.hull["volume"]) > 1e-6 * max(1.0, base.hull["volume"])
               or abs(sig["area"] - base.hull["area"]) > 1e-6 * max(1.0, base.hull["area"]))
    if changed:
        notes.append(f"The hull changed: volume {base.hull['volume']:.3f} → {sig['volume']:.3f} m³, "
                     f"area {base.hull['area']:.3f} → {sig['area']:.3f} m².")
    if not_modelled:
        notes.append("Not modelled yet (the baseline value is used): " + ", ".join(not_modelled) + ".")
    flags = (sum(1 for g in groups if g["flag"]) + int(lightship["flag"])
             + sum(1 for c in conds for r in c["rows"] if r["flag"]) + sum(1 for c in crit if c["flag"]))
    return Comparison(base.name, base.date, lim, changed, sig, groups, lightship, conds, crit, flags, notes)
