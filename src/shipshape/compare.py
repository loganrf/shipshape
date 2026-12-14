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
"""

from __future__ import annotations

import copy
import datetime as _dt
import math
from dataclasses import asdict, dataclass, field
from typing import Sequence

import numpy as np

from .assembly import PREFIX as ASSEMBLY, Assembly
from .cad import Cad
from .hydrostatics import Hull
from .lightship import PREFIX as ESTIMATE
from .loading import Loading
from .units import MM, MM2, MM3

FORMAT = 1
LIMITS = {"mass_pct": 5.0, "draft_m": 0.05, "gmt_pct": 10.0}
NO_REFERENCE = "The default limits (5 % lightship mass, 0.05 m draft, 10 % GMt) have no reference."


def group_name(item: dict) -> str:
    """The weight group of a lightship item (dict form)."""
    if item.get("weight_group"):
        return str(item["weight_group"])
    name = str(item.get("name", ""))
    for p in (ASSEMBLY, ESTIMATE):
        if name.startswith(p):
            return name[len(p):]
    return name


def _groups(items: Sequence[dict], cad: Cad | None, hull: Hull, loading: Loading) -> list[dict]:
    """The lightship weight groups of loading data: mass and centre, and the items in each."""
    by_name = {i.name: i for i in loading.items}
    out: dict[str, list] = {}
    for d in items:
        if d.get("group", "lightship") != "lightship":
            continue
        it = by_name[d["name"]].resolve(cad, hull.frame)
        out.setdefault(group_name(d), []).append(it)
    rows = []
    for name, its in out.items():
        m = sum(float(i.mass) for i in its)
        c = sum(float(i.mass) * np.array([i.lcg, i.tcg, i.vcg]) for i in its) / m if m > 0 else np.zeros(3)
        rows.append({"name": name, "mass": m, "lcg": float(c[0]), "tcg": float(c[1]), "vcg": float(c[2]),
                     "items": [i.name for i in its]})
    return rows


def hull_signature(cad: Cad, hull: Hull) -> dict:
    """Volume (m³), area (m²) and ship-frame extents (m) of the hull bodies: a hull change shows."""
    from .hydrostatics import _ship_extent

    meas = cad.measure(hull.bodies)
    ext = [_ship_extent(hull.frame, list(meas.values()), a) for a in range(3)]
    return {"bodies": list(hull.bodies), "volume": sum(b.volume for b in meas.values()) * MM3,
            "area": sum(b.area for b in meas.values()) * MM2,
            "extent": [[lo * MM, hi * MM] for lo, hi in ext]}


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


@dataclass
class Baseline:
    name: str
    date: str
    hull: dict                  # hull_signature
    criteria: str | dict        # a built-in set name, or the set itself
    heels: list[float]
    loading: dict               # the loading data (JSON form)
    groups: list[dict]          # lightship weight groups
    conditions: list[dict]      # run_conditions
    format: int = FORMAT

    def as_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Baseline":
        if d.get("format", FORMAT) != FORMAT:
            raise ValueError(f"baseline format {d.get('format')} is not {FORMAT}")
        return cls(**{k: d[k] for k in ("name", "date", "hull", "criteria", "heels", "loading", "groups", "conditions")})


def _criteria(spec) -> str | dict:
    """A built-in set stays a name; a file is kept as its content, so the baseline is complete."""
    from .criteria import SETS, load_set

    return str(spec) if isinstance(spec, str) and spec in SETS else load_set(spec)


def _lightship_conditions(data: dict, names: Sequence[str] | None) -> list[str]:
    conds = [c["name"] for c in data.get("conditions", [])]
    if names:
        missing = [n for n in names if n not in conds]
        if missing:
            raise KeyError(f"no condition {', '.join(missing)}; there are {conds}")
        return list(names)
    return conds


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


def assembly_loading(base: Baseline, asm: Assembly) -> tuple[dict, list[str], list[str]]:
    """The baseline's loading data with the assembly's weight groups in place of the baseline
    groups of the same name. Returns the data, the modelled group names and the names of the
    groups that are not modelled yet."""
    data = copy.deepcopy(base.loading)
    asm_groups = {g.name: g for g in asm.groups() if g.mass > 0}
    modelled = [g["name"] for g in base.groups if g["name"] in asm_groups]
    not_modelled = [g["name"] for g in base.groups if g["name"] not in asm_groups]
    gone = {n for g in base.groups if g["name"] in asm_groups for n in g["items"]}
    gone |= {i["name"] for i in data.get("items", []) if str(i.get("name", "")).startswith(ASSEMBLY)}
    items = [i for i in data.get("items", []) if i["name"] not in gone]
    new = [{"name": ASSEMBLY + g.name, "group": "lightship", "weight_group": g.name, "mass": g.mass,
            "lcg": g.lcg, "tcg": g.tcg, "vcg": g.vcg} for g in asm_groups.values()]
    data["items"] = items + new
    light = {g_item for g in base.groups for g_item in g["items"]}
    for c in data.get("conditions", []):
        had = any(n in light for n in c.get("items", []))
        c["items"] = [n for n in c.get("items", []) if n not in gone]
        if had:
            c["items"] += [i["name"] for i in new]
    return data, modelled, not_modelled


@dataclass
class Comparison:
    baseline: str
    date: str
    limits: dict
    hull_changed: bool
    hull: dict
    groups: list[dict]          # name, status, baseline {mass..}, assembly {mass..}, change, change_pct, flag
    lightship: dict
    conditions: list[dict]      # name, rows [{quantity, baseline, assembly, change, flag}]
    criteria: list[dict]        # condition, id, text, baseline value/passed, assembly value/passed, flag
    flags: int
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


def _change(a: float | None, b: float | None) -> float | None:
    if a is None or b is None or (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
        return None
    return float(b) - float(a)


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


def _f(v, nd=3) -> str:
    if v is None:
        return "-"
    if isinstance(v, bool):
        return "pass" if v else "FAIL"
    return f"{v:.{nd}f}"


def report(c: Comparison) -> str:
    """The compare as Markdown: weight groups, conditions and criteria."""
    out = [f"# Compare with baseline \"{c.baseline}\" ({c.date})", "",
           f"Flags: {c.flags}. Limits: lightship mass {c.limits['mass_pct']:g} %, draft {c.limits['draft_m']:g} m, "
           f"GMt {c.limits['gmt_pct']:g} %.", ""]
    out += [f"- {n}" for n in c.notes] + ([""] if c.notes else [])
    out += ["## Weight groups (t, m)", "", "| Group | Status | Baseline t | Assembly t | Change t | Change % | VCG baseline | VCG assembly | Flag |",
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for g in c.groups + [{"name": "Lightship", "status": "", **c.lightship}]:
        b, a = g["baseline"], g["assembly"]
        out.append(f"| {g['name']} | {g['status']} | {_f(b['mass'] if b else None)} | {_f(a['mass'] if a else None)} | "
                   f"{_f(g['change'])} | {_f(g['change_pct'], 1)} | {_f(b['vcg'] if b else None)} | "
                   f"{_f(a['vcg'] if a else None)} | {'FLAG' if g['flag'] else ''} |")
    out += ["", "## Conditions", ""]
    for cond in c.conditions:
        out += [f"### {cond['name']}", "", "| Quantity | Baseline | Assembly | Change | Flag |", "| --- | --- | --- | --- | --- |"]
        for r in cond["rows"]:
            out.append(f"| {r['quantity']} | {_f(r['baseline'])} | {_f(r['assembly'])} | {_f(r['change'])} | {'FLAG' if r['flag'] else ''} |")
        out.append("")
    out += ["## Criteria", "", "| Condition | Criterion | Limit | Baseline | Result | Assembly | Result | Flag |",
            "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in c.criteria:
        out.append(f"| {r['condition']} | {r['id']} {r['text']} | {_f(r['limit'])} {r['unit']} | {_f(r['baseline'])} | "
                   f"{_f(r['baseline_passed'])} | {_f(r['assembly'])} | {_f(r['assembly_passed'])} | {'FLAG' if r['flag'] else ''} |")
    return "\n".join(out) + "\n"
