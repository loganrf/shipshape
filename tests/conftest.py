from __future__ import annotations

import os
from pathlib import Path

import pytest

from shipshape.cad import Cad
from shipshape.testbodies import Box, Wigley

# The validation bodies (mm). The box is a 20 m x 6 m x 3 m barge. The Wigley hull has the
# usual L/B = 10 and B/T = 1.6, at 30 m, with a wall-sided top to a 3 m depth.
BOX = Box(L=20000, B=6000, D=3000)
WIGLEY = Wigley(L=30000, B=3000, T=1875, D=3000)


@pytest.fixture(scope="session")
def workdir(tmp_path_factory) -> Path:
    return tmp_path_factory.mktemp("shipshape")


@pytest.fixture(scope="module")
def cad(workdir):
    """A headless SolidCraft for one test module."""
    if os.environ.get("SHIPSHAPE_SKIP_CAD"):
        pytest.skip("SHIPSHAPE_SKIP_CAD is set")
    with Cad.headless(allow_paths=[workdir]) as c:
        yield c


@pytest.fixture(scope="module")
def bodies(cad, workdir):
    """The box barge and the Wigley hull, side by side in one design."""
    cad.box("Barge", BOX.L, BOX.B, BOX.D, BOX.corner())
    (name,) = cad.insert_step(WIGLEY.write_step(workdir / "wigley.step"))
    assert name == "Wigley"
    return {"box": "Barge", "wigley": "Wigley"}
