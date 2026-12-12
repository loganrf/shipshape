"""HS-06: a body open to the sea (a moon pool) is cut out of the hull for the analysis, and the
design is left as it was."""

from __future__ import annotations

import pytest

from shipshape.cad import Cad
from shipshape.cli import main
from shipshape.hydrostatics import Hull, upright
from shipshape.stability import equilibrium, gz_curve

pytestmark = pytest.mark.cad

L, B, D = 20.0, 6.0, 3.0      # the barge, m
M = 2.0                        # the moon pool: M x M through the whole depth, at the middle


@pytest.fixture(scope="module")
def moonpool_cad(tmp_path_factory):
    work = tmp_path_factory.mktemp("moonpool")
    with Cad.headless(allow_paths=[work]) as cad:
        cad.box("Barge", L * 1000, B * 1000, D * 1000, [0, -B * 500, 0])
        cad.box("MoonPool", M * 1000, M * 1000, D * 1000 + 200, [(L - M) * 500, -M * 500, -100])
        cad.save(work / "moonpool.sc")
        yield cad, work


HULL = Hull(bodies=["Barge"], openings=["MoonPool"])


def test_upright_with_a_moon_pool(moonpool_cad):
    cad, _ = moonpool_cad
    before = {n: b.volume for n, b in cad.measure().items()}
    (row,) = upright(cad, HULL, [1.5])
    assert row.volume == pytest.approx((L * B - M * M) * 1.5, rel=1e-9)
    assert row.awp == pytest.approx(L * B - M * M, rel=1e-9)
    assert row.it == pytest.approx((L * B**3 - M**4) / 12, rel=1e-6)
    assert row.il == pytest.approx((B * L**3 - M**4) / 12, rel=1e-6)
    assert row.kb == pytest.approx(0.75, abs=1e-9)
    # The design is as it was: the moon pool body is back, the barge is whole.
    assert {n: b.volume for n, b in cad.measure().items()} == pytest.approx(before)


def test_equilibrium_and_gz_with_a_moon_pool(moonpool_cad):
    cad, _ = moonpool_cad
    V = 150.0
    T = V / (L * B - M * M)
    kg = 1.8
    f = equilibrium(cad, HULL, V * 1.025, L / 2, 0.0, kg)
    assert f.draft == pytest.approx(T, abs=1e-6)
    bmt = (L * B**3 - M**4) / 12 / V
    assert f.gmt == pytest.approx(T / 2 + bmt - kg, abs=1e-6)
    # Wall-sided: GZ = sin φ (GM + ½ BM tan² φ), with BM from the waterplane with the hole.
    import math
    c = gz_curve(cad, HULL, V * 1.025, L / 2, 0.0, kg, [10.0])
    p = math.radians(10)
    assert c.points[0].gz == pytest.approx(math.sin(p) * (T / 2 + bmt - kg + 0.5 * bmt * math.tan(p) ** 2), abs=1e-5)


def test_cli_openings(moonpool_cad, monkeypatch):
    cad, work = moonpool_cad
    monkeypatch.chdir(work)
    assert main(["hydro", "moonpool.sc", "--hull", "Barge", "--openings", "MoonPool", "--drafts", "1.5",
                 "--out", "h.csv"]) == 0
    import csv
    (row,) = list(csv.DictReader(open(work / "h.csv")))
    assert float(row["volume"]) == pytest.approx((L * B - M * M) * 1.5)
