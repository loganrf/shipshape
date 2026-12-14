"""Validity checks of the resistance and propulsion inputs (docs/validity.md).

The small hull is the case of a 0.58 m drone hull with two small thrusters: a Holtrop-Mennen
run at 2 to 12 kn gave a smooth curve with no note on the form factor, the hull proportions,
the laminar flow, the missing appendage drag or the installed power.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from shipshape.propulsion import EXAMPLE_1982_PROPELLER, Propeller, propulsion
from shipshape.resistance import (EXAMPLE_1982, FN_MAX, K1_MAX, Particulars, dsyhs, holtrop_mennen, oortmerssen,
                                  speed_at_fn)

#: A 0.58 m drone hull: T/L 0.17, L/B 2.9, B/T 2.0, Cp 0.78, about 7.9 kg.
SMALL = Particulars(L=0.58, B=0.20, TF=0.10, TA=0.10, volume=0.0077, lcb=0.0, cm=0.85, cwp=0.80, S=0.20)


def all_notes(rows) -> str:
    return " | ".join(n for r in rows for n in r.notes)


def test_ship_has_no_notes():
    (r,) = holtrop_mennen(EXAMPLE_1982, [25.0])
    assert r.notes == []


def test_small_hull_form_notes():
    assert SMALL.k1 > K1_MAX
    rows = holtrop_mennen(SMALL, [1.0, 2.0, 12.0])
    assert not any("Cp" in n for n in rows[0].notes)
    for r in rows:
        assert any(n.startswith("L/B = 2.900 is outside the Holtrop-Mennen data (3.9 to 9.5)") for n in r.notes)
        assert any(n.startswith("1+k1 = ") and "T/L = 0.172" in n for n in r.notes)
        assert any(n.startswith("B/T = 2.000 is outside the Holtrop-Mennen data (2.1 to 4)") for n in r.notes)


def test_small_hull_speed_notes():
    slow, mid, fast = holtrop_mennen(SMALL, [1.0, 2.2, 12.0])
    assert slow.fn < FN_MAX and not any("Fn" in n for n in slow.notes)
    assert any("laminar" in n for n in slow.notes)
    vmax = speed_at_fn(SMALL.L, FN_MAX)
    assert vmax == pytest.approx(2.08, abs=0.01)
    assert f"Fn 0.45 is {vmax:.2f} kn at this LWL" in all_notes([mid])
    assert not any("hump" in n for n in mid.notes)          # Fn 0.47
    assert any("hump" in n for n in fast.notes)             # Fn 2.6
    assert not any("laminar" in n for n in fast.notes)      # Rn 3·10⁶


@pytest.mark.parametrize("method", [dsyhs, oortmerssen])
def test_laminar_note_other_methods(method):
    (r,) = method(SMALL, [0.5])
    assert any("laminar" in n for n in r.notes)


@pytest.mark.parametrize("change, match", [
    (dict(volume=0.0), "volume is 0"),
    (dict(TF=0.0, TA=0.0), "T is 0"),
    (dict(cm=0.0), "Cm"),
    (dict(cwp=1.2), "Cwp"),
    (dict(S=0.0), "S is 0"),
    (dict(volume=0.02), "Cb is 1.72"),
])
@pytest.mark.parametrize("method", [holtrop_mennen, dsyhs, oortmerssen])
def test_bad_inputs_stop(method, change, match):
    with pytest.raises(ValueError, match=match):
        method(replace(SMALL, **change), [1.0])


def test_propulsion_notes():
    rows = holtrop_mennen(EXAMPLE_1982, [15.0, 25.0])
    r = propulsion(EXAMPLE_1982, rows, EXAMPLE_1982_PROPELLER, max_power_kw=20000.0)
    assert r.notes == []                                    # SAPP 50 m²
    assert not any("installed" in n for n in r.points[0].notes)
    assert "the ship cannot make 25.00 kn" in r.points[1].notes[-1]
    bare = replace(EXAMPLE_1982, sapp=0.0)
    r = propulsion(bare, holtrop_mennen(bare, [25.0]), EXAMPLE_1982_PROPELLER)
    assert r.notes and r.notes[-1].startswith("SAPP is 0")
    with pytest.raises(ValueError, match="installed power"):
        propulsion(EXAMPLE_1982, rows, Propeller(D=8.0, hub=4.2), max_power_kw=0.0)
