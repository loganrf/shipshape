"""The reference values themselves, checked without SolidCraft: the closed forms in
testbodies.py against direct numerical integration of the hull shape."""

from __future__ import annotations

import numpy as np
import pytest
from scipy import integrate

from conftest import BOX, WIGLEY
from shipshape.units import MM


def test_wigley_spec_values():
    """The spec's V-02 values at the design draft."""
    ex = WIGLEY.exact(WIGLEY.T)
    L, B, T = WIGLEY.L * MM, WIGLEY.B * MM, WIGLEY.T * MM
    assert ex["cb"] == pytest.approx(4 / 9)
    assert ex["cwp"] == pytest.approx(2 / 3)
    assert ex["cm"] == pytest.approx(2 / 3)
    assert ex["cp"] == pytest.approx(2 / 3)
    assert ex["kb"] == pytest.approx(0.625 * T)
    assert ex["bmt"] == pytest.approx(3 * B**2 / (35 * T))
    assert ex["lcb"] == pytest.approx(L / 2)
    assert ex["volume"] == pytest.approx(4 / 9 * L * B * T)


@pytest.mark.parametrize("draft", [300.0, 1000.0, 1875.0, 2600.0])
def test_wigley_closed_forms_against_quadrature(draft):
    L, T = WIGLEY.L, WIGLEY.T

    def y(x, z):  # m
        return WIGLEY.half_breadth(x / MM, z / MM) * MM

    d = draft * MM
    vol = 2 * integrate.dblquad(lambda z, x: y(x, z), 0, L * MM, 0, d, epsabs=1e-12)[0]
    mz = 2 * integrate.dblquad(lambda z, x: z * y(x, z), 0, L * MM, 0, d, epsabs=1e-12)[0]
    awp = 2 * integrate.quad(lambda x: y(x, d), 0, L * MM)[0]
    it = 2 / 3 * integrate.quad(lambda x: y(x, d) ** 3, 0, L * MM)[0]
    il = 2 * integrate.quad(lambda x: y(x, d) * (x - L * MM / 2) ** 2, 0, L * MM)[0]
    ex = WIGLEY.exact(draft)
    assert ex["volume"] == pytest.approx(vol, rel=1e-9)
    assert ex["kb"] == pytest.approx(mz / vol, rel=1e-9)
    assert ex["awp"] == pytest.approx(awp, rel=1e-9)
    assert ex["it"] == pytest.approx(it, rel=1e-9)
    assert ex["il"] == pytest.approx(il, rel=1e-9)
    x = 0.3 * L
    sect = 2 * integrate.quad(lambda z: y(x * MM, z), 0, d)[0]
    assert WIGLEY.section_area(x, draft) == pytest.approx(sect, rel=1e-9)


def test_box_closed_forms():
    ex = BOX.exact(1000)
    assert ex["volume"] == pytest.approx(20 * 6 * 1)
    assert ex["bmt"] == pytest.approx(6**2 / 12)
    assert ex["wsa"] == pytest.approx(20 * 6 + 2 * (26) * 1)


def test_step_file_is_one_closed_shell(tmp_path):
    text = WIGLEY.write_step(tmp_path / "w.step").read_text()
    assert text.count("ADVANCED_FACE") == 5
    assert text.count("CLOSED_SHELL") == 1
    assert text.count("EDGE_CURVE") == 9
    # Each edge is used twice, once each way, in a closed shell.
    import re

    uses = re.findall(r"ORIENTED_EDGE\('',\*,\*,#(\d+),\.(T|F)\.\)", text)
    by_edge: dict[str, list[str]] = {}
    for e, sense in uses:
        by_edge.setdefault(e, []).append(sense)
    assert all(sorted(s) == ["F", "T"] for s in by_edge.values())
    assert np.isfinite(WIGLEY.wetted_surface(WIGLEY.T))
