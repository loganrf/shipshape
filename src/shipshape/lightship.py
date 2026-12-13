"""An early estimate of the lightship weight and its centre of gravity (KG).

The structure comes from the hull itself. The area and the centre of each part of the plating
are read from the exact B-rep; the plate thickness and the material give its mass::

    mass = area x thickness x density

- Shell, deck and transom: the faces of the hull bodies. A flat face that looks up is deck. A
  flat face that looks aft, at the aft end, is transom. All other faces are shell.
- Bulkheads: the section of the hull at each bulkhead position.
- Inner decks: the section of the hull at each inner deck height.
- Deckhouse: all the faces of the deckhouse bodies, but not a flat face that looks down.
- Framing: stiffeners, frames, floors and girders, as a fraction of the plating mass, at the
  centre of the plating.
- Margin: a fraction of the structure mass, at the centre of the structure.

Machinery, outfit and all other weights are weight items in the loading data (WT-01), in the
group ``lightship``. :func:`lightship` adds them to the structure, and gives the lightship
mass, its centre, the floating position and the deadweight to the design waterline.

This is an estimate for early design. The thicknesses, the framing fraction and the margins
are inputs. The defaults are usual values for a small steel vessel, not data of your vessel.

Units: t, m, m², t/m³; thickness in mm. Positions are in the ship frame.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Sequence

import numpy as np

from .cad import Cad
from .hydrostatics import ON_PLANE, Hull, _faces_on_plane, _ship_extent, _split_at, upright
from .loading import Item, Loading
from .units import MM, MM2

#: The names of the estimate's weight items start with this. A new estimate replaces them.
PREFIX = "Estimate: "

#: A flat face is deck (or transom) when its normal is within about 30° of up (or aft).
FACING = 0.87

#: The transom is at the aft end: within this fraction of the hull length from it.
AFT_END = 0.1


@dataclass
class Scantlings:
    """The plating and the allowances of the estimate."""

    density: float = 7.85                 # t/m³: steel 7.85, aluminium 2.66
    shell_mm: float = 7.0
    deck_mm: float = 6.0
    transom_mm: float | None = None       # default: the shell thickness
    bulkhead_mm: float = 5.0
    bulkheads: Sequence[float] = ()       # m from AP
    inner_deck_mm: float | None = None    # default: the deck thickness
    inner_decks: Sequence[float] = ()     # m above the baseline
    house_bodies: Sequence[str] = ()
    house_mm: float = 4.0
    framing: float = 0.40                 # fraction of the plating mass
    margin: float = 0.05                  # fraction of the structure mass

    def __post_init__(self) -> None:
        for k in ("density", "shell_mm", "deck_mm", "bulkhead_mm", "house_mm"):
            if not getattr(self, k) > 0:
                raise ValueError(f"{k} must be more than 0")
        for k in ("transom_mm", "inner_deck_mm"):
            if getattr(self, k) is not None and not getattr(self, k) > 0:
                raise ValueError(f"{k} must be more than 0")
        if not 0 <= self.framing <= 3:
            raise ValueError("framing is a fraction of the plating mass, from 0 to 3")
        if not 0 <= self.margin <= 1:
            raise ValueError("margin is a fraction of the structure mass, from 0 to 1")


@dataclass
class Group:
    """One part of the estimate. Plating has an area and a thickness."""

    name: str
    mass: float
    lcg: float
    tcg: float
    vcg: float
    area: float | None = None
    thickness: float | None = None

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class Estimate:
    """The structure estimate: its groups and their sum."""

    groups: list[Group]
    plating: float                # t, all plating
    mass: float                   # t, plating, framing and margin
    lcg: float
    tcg: float
    vcg: float
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)

    def items(self) -> list[Item]:
        """The groups as weight items of the group ``lightship``."""
        return [Item(PREFIX + g.name, "lightship", g.mass, g.lcg, g.tcg, g.vcg) for g in self.groups]


def _centre(parts: Sequence[tuple[float, np.ndarray]]) -> tuple[float, np.ndarray]:
    total = sum(m for m, _ in parts)
    if total <= 0:
        return 0.0, np.zeros(3)
    return total, sum(m * c for m, c in parts) / total


class _Plating:
    """Collects area and first moment (mm², mm) of one kind of plating."""

    def __init__(self, name: str, thickness: float):
        self.name, self.thickness = name, thickness
        self.area, self.moment = 0.0, np.zeros(3)

    def add(self, area: float, centroid: np.ndarray) -> None:
        self.area += area
        self.moment = self.moment + area * np.asarray(centroid, dtype=float)

    def group(self, density: float) -> Group | None:
        if self.area <= 0:
            return None
        c = self.moment / self.area * MM
        area = self.area * MM2
        return Group(self.name, area * self.thickness / 1000.0 * density, float(c[0]), float(c[1]), float(c[2]),
                     area, self.thickness)


def estimate(cad: Cad, hull: Hull, sc: Scantlings | None = None) -> Estimate:
    """The structure estimate of the hull (see the module text)."""
    sc = sc or Scantlings()
    frame = hull.frame
    up, fwd = frame.upv, frame.fwd
    whole = cad.measure(hull.bodies)
    x0, x1 = _ship_extent(frame, list(whole.values()), 0)
    z0, z1 = _ship_extent(frame, list(whole.values()), 2)
    notes: list[str] = []

    shell = _Plating("shell plating", sc.shell_mm)
    deck = _Plating("deck plating", sc.deck_mm)
    transom = _Plating("transom plating", sc.transom_mm or sc.shell_mm)
    for body in hull.bodies:
        for f in cad.faces(body):
            c = frame.to_ship(f.centroid)
            if f.normal is not None and float(f.normal @ up) > FACING:
                deck.add(f.area, c)
            elif f.normal is not None and float(f.normal @ fwd) < -FACING and c[0] - x0 < AFT_END * (x1 - x0):
                transom.add(f.area, c)
            else:
                shell.add(f.area, c)

    bulkheads = _Plating("bulkheads", sc.bulkhead_mm)
    inner = _Plating("inner decks", sc.inner_deck_mm or sc.deck_mm)
    cuts = [(0, x / MM, fwd, bulkheads, "bulkhead", (x0, x1)) for x in sc.bulkheads]
    cuts += [(2, z / MM, up, inner, "inner deck", (z0, z1)) for z in sc.inner_decks]
    if cuts:
        with cad.scratch() as s:
            for i, (axis, value, normal, plating, label, (lo, hi)) in enumerate(cuts):
                if not lo + ON_PLANE < value < hi - ON_PLANE:
                    raise ValueError(f"the {label} at {value * MM:.3f} m is not inside the hull "
                                     f"({lo * MM:.3f} m to {hi * MM:.3f} m)")
                if i:
                    s.restore()
                point = [0.0, 0.0, 0.0]
                point[axis] = value
                origin = frame.to_model(point)
                for body in hull.bodies:
                    b0, b1 = _ship_extent(frame, [whole[body]], axis)
                    if not b0 + ON_PLANE < value < b1 - ON_PLANE:
                        continue
                    for piece in _split_at(cad, frame, body, origin, normal, notes):
                        for f in _faces_on_plane(cad, frame, piece, axis, value, normal):
                            plating.add(f.area, frame.to_ship(f.centroid))

    house = _Plating("deckhouse plating", sc.house_mm)
    for body in sc.house_bodies:
        for f in cad.faces(body):
            if f.normal is not None and float(f.normal @ up) < -FACING:
                continue  # the bottom of the deckhouse is the deck
            house.add(f.area, frame.to_ship(f.centroid))

    groups = [g for g in (p.group(sc.density) for p in (shell, deck, transom, bulkheads, inner, house)) if g]
    plating, pc = _centre([(g.mass, np.array([g.lcg, g.tcg, g.vcg])) for g in groups])
    if sc.framing > 0:
        groups.append(Group(f"framing ({sc.framing * 100:g} % of the plating)", plating * sc.framing,
                            float(pc[0]), float(pc[1]), float(pc[2])))
    structure, c = _centre([(g.mass, np.array([g.lcg, g.tcg, g.vcg])) for g in groups])
    if sc.margin > 0:
        groups.append(Group(f"margin ({sc.margin * 100:g} % of the structure)", structure * sc.margin,
                            float(c[0]), float(c[1]), float(c[2])))
    total = structure * (1 + sc.margin)
    return Estimate(groups, plating, total, float(c[0]), float(c[1]), float(c[2]), notes)


def with_estimate(data: dict, est: Estimate, condition: str | None = "Lightship (estimate)") -> dict:
    """The loading data (JSON) with the estimate as weight items. Items of an earlier estimate
    go out. The structure is on board in each loading condition, so each condition gets the
    items of the estimate. With ``condition``, the data also gets a condition of that name with
    all the lightship items and no tank fills."""
    out = dict(data)
    kept = [i for i in data.get("items", []) if not str(i.get("name", "")).startswith(PREFIX)]
    new = [{"name": i.name, "group": "lightship", "mass": round(i.mass, 6), "lcg": round(i.lcg, 6),
            "tcg": round(i.tcg, 6), "vcg": round(i.vcg, 6)} for i in est.items()]
    out["items"] = kept + new
    names = [i["name"] for i in new]
    conds = [{**c, "items": [n for n in c.get("items", []) if not str(n).startswith(PREFIX)] + names}
             for c in data.get("conditions", []) if c.get("name") != condition]
    if condition:
        light = [i["name"] for i in out["items"] if i.get("group", "lightship") == "lightship"]
        conds.append({"name": condition, "items": light, "fills": {}})
    if conds or "conditions" in data:
        out["conditions"] = conds
    return out


@dataclass
class Lightship:
    """The lightship: the structure estimate and the lightship weight items."""

    lines: list[Group]            # the structure groups, then the other lightship items
    structure: float              # t
    other: float                  # t, the lightship items of the loading data
    mass: float                   # t
    lcg: float
    tcg: float
    vcg: float                    # m, before the KG margin
    kg: float                     # m, with the KG margin
    floating: dict | None = None  # the lightship afloat: draft, trim, heel, GMt
    dwl: dict | None = None       # at the design waterline: Δ, KMt and the deadweight

    def as_dict(self) -> dict:
        return asdict(self)


def lightship(cad: Cad, hull: Hull, est: Estimate, loading: Loading | None = None, kg_margin: float = 0.0,
              dwl: float | None = None, afloat: bool = True) -> Lightship:
    """The lightship from the structure estimate and the lightship items of the loading data
    (not the items of an earlier estimate). ``kg_margin`` (m) is added to the KG. With
    ``afloat``, the floating position of the lightship; with ``dwl`` (m), the displacement at
    that draft and the deadweight that is left."""
    from .stability import equilibrium

    lines = list(est.groups)
    other = 0.0
    for item in (loading.items if loading else []):
        if item.group != "lightship" or item.name.startswith(PREFIX):
            continue
        r = item.resolve(cad, hull.frame)
        lines.append(Group(r.name, float(r.mass), float(r.lcg), float(r.tcg), float(r.vcg)))
        other += float(r.mass)
    mass, c = _centre([(g.mass, np.array([g.lcg, g.tcg, g.vcg])) for g in lines])
    if mass <= 0:
        raise ValueError("the lightship has no mass")
    out = Lightship(lines, est.mass, other, mass, float(c[0]), float(c[1]), float(c[2]), float(c[2]) + kg_margin)
    if afloat:
        fl = equilibrium(cad, hull, mass, out.lcg, out.tcg, out.kg)
        out.floating = {k: float(getattr(fl, k)) for k in ("draft", "draft_ap", "draft_fp", "trim", "heel", "gmt")}
    if dwl is not None:
        row = upright(cad, hull, [dwl])[0]
        out.dwl = {"draft": float(dwl), "displacement": float(row.displacement), "kmt": float(row.kmt),
                   "lcb": float(row.lcb), "deadweight": float(row.displacement - mass)}
    return out
