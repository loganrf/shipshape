"""Hull form setup (spec HF-01 to HF-06, HF-11): principal dimensions as model parameters,
station, waterline and buttock planes that follow them, and a construction box on each
station for the designer to draw the section in.

Every name shipshape writes starts with ``ss_`` (parameters) or is one of the fixed plane and
sketch names below, and every feature goes into the ``Shipshape`` timeline folder.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Sequence

import numpy as np

from .cad import Cad, CadError
from .frame import AxisMap

FOLDER = "Shipshape"

#: Principal dimension -> (parameter name, comment). Lengths in m.
_PARAMS = {
    "loa": ("ss_LOA", "length overall"),
    "lwl": ("ss_LWL", "length on the design waterline"),
    "lbp": ("ss_LBP", "length between perpendiculars"),
    "beam": ("ss_B", "maximum beam"),
    "bwl": ("ss_BWL", "beam on the design waterline"),
    "depth": ("ss_D", "depth to the sheer amidships"),
    "draft": ("ss_T", "design draft"),
    "sheer_ap": ("ss_sheer_AP", "sheer height above the baseline at AP"),
    "sheer_fp": ("ss_sheer_FP", "sheer height above the baseline at FP"),
    "transom_width": ("ss_transom_B", "transom width"),
    "transom_height": ("ss_transom_H", "transom height above the baseline"),
    "keel_rise": ("ss_keel_rise", "keel rise forward"),
}
_ANGLES = {
    "stem_rake": ("ss_stem_rake", "stem rake from the vertical"),
    "deadrise": ("ss_deadrise", "deadrise amidships"),
}


@dataclass
class Principal:
    """Principal dimensions (HF-01). Lengths in m, angles in degrees."""

    loa: float
    lwl: float
    lbp: float
    beam: float
    bwl: float
    depth: float
    draft: float
    sheer_ap: float | None = None   # default: depth
    sheer_fp: float | None = None   # default: depth
    stem_rake: float = 0.0
    transom_width: float = 0.0
    transom_height: float = 0.0
    deadrise: float = 0.0
    keel_rise: float = 0.0
    # Optional targets, kept for the designer and the reports; they drive no geometry.
    targets: dict[str, float] = field(default_factory=dict)  # cb, cp, cm, lcb (m from AP)

    def __post_init__(self) -> None:
        if self.sheer_ap is None:
            self.sheer_ap = self.depth
        if self.sheer_fp is None:
            self.sheer_fp = self.depth
        self.check()

    def check(self) -> None:
        problems = []
        for k in ("loa", "lwl", "lbp", "beam", "bwl", "depth", "draft"):
            if not getattr(self, k) > 0:
                problems.append(f"{k} must be more than 0")
        if self.lbp > self.loa or self.lwl > self.loa:
            problems.append("LBP and LWL must not be more than LOA")
        if self.bwl > self.beam:
            problems.append("BWL must not be more than the maximum beam")
        if self.draft >= self.depth:
            problems.append("the design draft must be less than the depth")
        if min(self.sheer_ap, self.sheer_fp) <= self.draft:
            problems.append("the sheer must be above the design draft at AP and FP")
        if not 0 <= self.stem_rake < 80 or not 0 <= self.deadrise < 60:
            problems.append("stem rake must be 0 to 80 degrees and deadrise 0 to 60 degrees")
        if self.transom_width > self.beam:
            problems.append("the transom width must not be more than the beam")
        unknown = set(self.targets) - {"cb", "cp", "cm", "lcb"}
        if unknown:
            problems.append(f"unknown targets: {', '.join(sorted(unknown))}")
        if problems:
            raise ValueError("; ".join(problems))

    def parameters(self) -> tuple[dict[str, str], dict[str, str]]:
        """Model parameters (HF-02): name -> expression, and name -> comment."""
        values, comments = {}, {}
        for key, (name, comment) in _PARAMS.items():
            values[name] = f"{getattr(self, key):.6g} m"
            comments[name] = comment
        for key, (name, comment) in _ANGLES.items():
            values[name] = f"{getattr(self, key):.6g} deg"
            comments[name] = comment
        return values, comments

    def to_json(self) -> dict:
        return asdict(self)


@dataclass
class PlaneSet:
    """The planes to make (HF-03, HF-05). Positions in m."""

    n: int = 10                                  # equal spaces between AP and FP
    half_ends: bool = False                      # stations 0.5, 1.5, N-1.5, N-0.5
    custom: list[float] | None = None            # station positions from AP instead of n
    waterlines: list[float] = field(default_factory=list)   # heights above the baseline
    buttocks: list[float] = field(default_factory=list)     # distances to port of the centreplane

    def stations(self) -> list[tuple[str, float]]:
        """(name, fraction of LBP) of each station, aft to forward."""
        if self.custom:
            return [(f"St{i:02d}", x) for i, x in enumerate(sorted(self.custom))]
        if self.n < 2 or self.n > 99:
            raise ValueError("the number of station spaces must be 2 to 99")
        out = [(f"St{i:02d}", i / self.n) for i in range(self.n + 1)]
        if self.half_ends:
            out += [(f"St{k:02d}_5", (k + 0.5) / self.n) for k in (0, 1, self.n - 2, self.n - 1)]
        return sorted(out, key=lambda s: s[1])


@dataclass
class SetupResult:
    parameters: dict[str, str]
    planes: dict[str, int]        # name -> feature id
    sketches: dict[str, int]      # name -> sketch id
    folder: int


def _model_plane(axis: np.ndarray) -> tuple[str, float]:
    """The model plane normal to an axis direction, and +1 or -1 for the direction of its normal."""
    for name, n in (("YZ", np.array([1.0, 0, 0])), ("XZ", np.array([0, 1.0, 0])), ("XY", np.array([0, 0, 1.0]))):
        d = float(axis @ n)
        if abs(abs(d) - 1) < 1e-12:
            return name, d
    raise ValueError("hull setup needs a frame whose axes are model axes")


def _signed(sign: float, expr: str) -> str:
    return f"({expr})" if sign > 0 else f"-({expr})"


def _lin(terms: Sequence[tuple[float, str]], constant: float = 0.0) -> str:
    """An expression a1*e1 + a2*e2 + c, leaving out zero terms."""
    parts = []
    for a, e in terms:
        if abs(a) < 1e-12:
            continue
        parts.append(f"({e})" if abs(a - 1) < 1e-12 else f"-({e})" if abs(a + 1) < 1e-12 else f"{a:.12g} * ({e})")
    if abs(constant) > 1e-9 or not parts:
        parts.append(f"{constant:.9g} mm")
    return " + ".join(parts).replace("+ -", "- ")


def sheer_expression(xi: float) -> str:
    """The sheer height at a fraction ξ of LBP: the parabola through the sheer at AP, the
    depth amidships and the sheer at FP."""
    a, b, c = (1 - xi) * (1 - 2 * xi), 4 * xi * (1 - xi), xi * (2 * xi - 1)
    return _lin([(a, "ss_sheer_AP"), (b, "ss_D"), (c, "ss_sheer_FP")])


def exists(cad: Cad, feature: str) -> bool:
    try:
        cad.call("timeline.inspect", feature=feature)
        return True
    except CadError:
        return False


def setup(cad: Cad, dims: Principal, planes: PlaneSet, frame: AxisMap | None = None) -> SetupResult:
    """Writes the parameters and makes the planes and construction boxes (first run)."""
    frame = frame or AxisMap()
    if exists(cad, "SS_AP"):
        raise CadError("the design already has the shipshape planes; use update() to change dimensions")
    values, comments = dims.parameters()
    cad.set_parameters(values, comments)

    o = np.asarray(frame.origin, dtype=float)
    feats: dict[str, int] = {}
    sketches: dict[str, int] = {}

    def ref_plane(name: str, axis: np.ndarray) -> float:
        base, sign = _model_plane(axis)
        feats[name] = cad.offset_plane(name, base, f"{float(o @ (sign * axis)):.9g} mm")
        return sign

    s_x = ref_plane("SS_AP", frame.fwd)       # x = 0: aft perpendicular
    s_z = ref_plane("SS_BL", frame.upv)       # z = 0: baseline
    s_y = ref_plane("SS_CL", frame.port)      # y = 0: centreplane
    feats["SS_FP"] = cad.offset_plane("SS_FP", "SS_AP", _signed(s_x, "ss_LBP"))
    feats["SS_DWL"] = cad.offset_plane("SS_DWL", "SS_BL", _signed(s_z, "ss_T"))

    st = planes.stations()
    for name, xi in st:
        expr = f"ss_LBP * {xi:.12g}" if not planes.custom else f"{xi:.6g} m"
        feats[name] = cad.offset_plane(name, "SS_AP", _signed(s_x, expr))
    for z in planes.waterlines:
        name = f"WL{round(z * 1000):05d}"
        feats[name] = cad.offset_plane(name, "SS_BL", _signed(s_z, f"{z:.6g} m"))
    for y in planes.buttocks:
        name = f"BL{round(y * 1000):05d}"
        feats[name] = cad.offset_plane(name, "SS_CL", _signed(s_y, f"{y:.6g} m"))

    # Construction boxes (HF-06): sketch x and y are the station plane's own axes; map the
    # ship's port (y) and up (z) onto them.
    lbp_mm = cad.evaluate("ss_LBP")
    for name, xi in st:
        sk = f"Box_{name}"
        sid = cad.sketch(name, sk)
        sketches[sk] = sid
        info = cad.call("sketch.inspect", sketch=sid)["plane"]
        so, sx, sy = (np.asarray(info[k], dtype=float) for k in ("origin", "x_dir", "y_dir"))
        x_here = (xi if not planes.custom else xi * 1000 / lbp_mm) * lbp_mm
        p0 = frame.to_model([x_here, 0.0, 0.0]) - so  # ship (x, 0, 0) from the sketch origin

        def uv(y_expr: str, z_expr: str) -> list[str]:
            return [
                _lin([(float(frame.port @ sx), y_expr), (float(frame.upv @ sx), z_expr)], float(p0 @ sx)),
                _lin([(float(frame.port @ sy), y_expr), (float(frame.upv @ sy), z_expr)], float(p0 @ sy)),
            ]

        xi_lbp = xi if not planes.custom else xi * 1000 / lbp_mm
        h = sheer_expression(xi_lbp)
        half = "ss_B / 2"
        zero = "0 * ss_B"  # an expression that names a parameter fixes the point
        corners = [uv(zero, "0 * ss_T"), uv(half, "0 * ss_T"), uv(half, h), uv(zero, h)]
        cad.call("sketch.line", points=corners, closed=True, construction=True, sketch=sid)
        cad.call("sketch.line", points=[uv(zero, "ss_T"), uv(half, "ss_T")], construction=True, sketch=sid)
        cad.call("sketch.point", point=uv(half, h), sketch=sid)
        cad.finish_sketch()
    folder = cad.folder(FOLDER, list(feats.values()) + list(sketches.values()))
    return SetupResult(parameters=values, planes=feats, sketches=sketches, folder=folder)


def update(cad: Cad, dims: Principal) -> dict:
    """Changes the dimensions (HF-02): the planes and boxes follow with no other change."""
    values, _ = dims.parameters()
    return cad.call("parameters.change", changes=values)
