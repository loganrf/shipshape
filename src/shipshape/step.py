"""A small STEP (ISO 10303-21, AP214) writer for exact B-rep test bodies.

It writes one manifold solid made of B-spline and planar faces. The validation bodies use
it, so that a test body is exact and does not depend on a SolidCraft loft.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence


def _f(x: float) -> str:
    s = repr(float(x))
    if "e" in s or "E" in s:
        m, e = s.lower().split("e")
        if "." not in m:
            m += "."
        return f"{m}E{int(e)}"
    return s if "." in s else s + "."


def _clamped_knots(n: int, p: int) -> tuple[list[int], list[float]]:
    """Multiplicities and knot values of a clamped uniform B-spline with n control points."""
    if n < p + 1:
        raise ValueError("a B-spline needs at least degree + 1 control points")
    inner = n - p - 1
    values = [0.0] + [(i + 1) / (inner + 1) for i in range(inner)] + [1.0]
    mults = [p + 1] + [1] * inner + [p + 1]
    return mults, values


@dataclass
class Brep:
    """Collects the entities of one closed shell, then writes the file."""

    name: str = "body"
    _lines: list[str] = field(default_factory=list)
    _faces: list[int] = field(default_factory=list)

    def _add(self, text: str) -> int:
        self._lines.append(text)
        return len(self._lines) + 100  # ids from 101; 1..100 are the header entities

    # -- geometry ---------------------------------------------------------------------
    def point(self, p: Sequence[float]) -> int:
        return self._add(f"CARTESIAN_POINT('',({_f(p[0])},{_f(p[1])},{_f(p[2])}))")

    def direction(self, d: Sequence[float]) -> int:
        return self._add(f"DIRECTION('',({_f(d[0])},{_f(d[1])},{_f(d[2])}))")

    def vertex(self, p: Sequence[float]) -> int:
        return self._add(f"VERTEX_POINT('',#{self.point(p)})")

    def bspline_curve(self, degree: int, points: Sequence[Sequence[float]]) -> int:
        ids = [self.point(p) for p in points]
        mults, knots = _clamped_knots(len(ids), degree)
        return self._add(
            f"B_SPLINE_CURVE_WITH_KNOTS('',{degree},({','.join(f'#{i}' for i in ids)}),.UNSPECIFIED.,.F.,.F.,"
            f"({','.join(map(str, mults))}),({','.join(map(_f, knots))}),.UNSPECIFIED.)"
        )

    def bspline_surface(self, du: int, dv: int, net: Sequence[Sequence[Sequence[float]]]) -> int:
        """``net[i][j]``: control point i along u, j along v."""
        rows = ["(" + ",".join(f"#{self.point(p)}" for p in row) + ")" for row in net]
        mu, ku = _clamped_knots(len(net), du)
        mv, kv = _clamped_knots(len(net[0]), dv)
        return self._add(
            f"B_SPLINE_SURFACE_WITH_KNOTS('',{du},{dv},({','.join(rows)}),.UNSPECIFIED.,.F.,.F.,.F.,"
            f"({','.join(map(str, mu))}),({','.join(map(str, mv))}),"
            f"({','.join(map(_f, ku))}),({','.join(map(_f, kv))}),.UNSPECIFIED.)"
        )

    def plane(self, origin: Sequence[float], normal: Sequence[float], xdir: Sequence[float]) -> int:
        ax = self._add(f"AXIS2_PLACEMENT_3D('',#{self.point(origin)},#{self.direction(normal)},#{self.direction(xdir)})")
        return self._add(f"PLANE('',#{ax})")

    # -- topology ---------------------------------------------------------------------
    def edge(self, v0: int, v1: int, curve: int) -> int:
        """An edge from v0 to v1 along a curve parameterised from v0 to v1."""
        return self._add(f"EDGE_CURVE('',#{v0},#{v1},#{curve},.T.)")

    def face(self, loop: Sequence[tuple[int, bool]], surface: int, same_sense: bool) -> int:
        """A face bounded by one loop of (edge, forward) pairs, counter-clockwise seen from the
        side the face's outward normal points to. ``same_sense``: whether the outward normal
        is the surface's own normal."""
        oriented = [self._add(f"ORIENTED_EDGE('',*,*,#{e},{'.T.' if fwd else '.F.'})") for e, fwd in loop]
        el = self._add(f"EDGE_LOOP('',({','.join(f'#{o}' for o in oriented)}))")
        bound = self._add(f"FACE_OUTER_BOUND('',#{el},.T.)")
        fid = self._add(f"ADVANCED_FACE('',(#{bound}),#{surface},{'.T.' if same_sense else '.F.'})")
        self._faces.append(fid)
        return fid

    # -- file -------------------------------------------------------------------------
    def text(self) -> str:
        shell = self._add(f"CLOSED_SHELL('',({','.join(f'#{f}' for f in self._faces)}))")
        brep = self._add(f"MANIFOLD_SOLID_BREP('{self.name}',#{shell})")
        o = self.point((0, 0, 0))
        ax = self._add(f"AXIS2_PLACEMENT_3D('',#{o},#{self.direction((0, 0, 1))},#{self.direction((1, 0, 0))})")
        rep = self._add(f"ADVANCED_BREP_SHAPE_REPRESENTATION('{self.name}',(#{ax},#{brep}),#9)")
        head = [
            "APPLICATION_CONTEXT('automotive design')",
            "APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2000,#1)",
            "PRODUCT_CONTEXT('',#1,'mechanical')",
            f"PRODUCT('{self.name}','{self.name}','',(#3))",
            "PRODUCT_DEFINITION_CONTEXT('part definition',#1,'design')",
            "PRODUCT_DEFINITION_FORMATION('','',#4)",
            "PRODUCT_DEFINITION('design','',#6,#5)",
            "PRODUCT_DEFINITION_SHAPE('','',#7)",
            "(GEOMETRIC_REPRESENTATION_CONTEXT(3) GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT((#13)) "
            "GLOBAL_UNIT_ASSIGNED_CONTEXT((#10,#11,#12)) REPRESENTATION_CONTEXT('',''))",
            "(LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.))",
            "(NAMED_UNIT(*) PLANE_ANGLE_UNIT() SI_UNIT($,.RADIAN.))",
            "(NAMED_UNIT(*) SI_UNIT($,.STERADIAN.) SOLID_ANGLE_UNIT())",
            "UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-07),#10,'distance_accuracy_value','')",
            f"SHAPE_DEFINITION_REPRESENTATION(#8,#{rep})",
        ]
        out = [
            "ISO-10303-21;",
            "HEADER;",
            f"FILE_DESCRIPTION(('{self.name}'),'2;1');",
            f"FILE_NAME('{self.name}.step','2026-01-01T00:00:00',(''),(''),'shipshape','shipshape','');",
            "FILE_SCHEMA(('AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }'));",
            "ENDSEC;",
            "DATA;",
        ]
        out += [f"#{i + 1}={t};" for i, t in enumerate(head)]
        out += [f"#{i + 101}={t};" for i, t in enumerate(self._lines)]
        out += ["ENDSEC;", "END-ISO-10303-21;", ""]
        return "\n".join(out)

    def write(self, path: str | Path) -> Path:
        p = Path(path)
        p.write_text(self.text(), encoding="ascii")
        return p
