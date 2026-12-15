from __future__ import annotations

import os
from pathlib import Path

import pytest

from shipshape.cad import Cad, CadError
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


def _plugin_defaults(c: Cad) -> None:
    """The plugin dialogs remember the inputs of the last run in the design (docs/dialogs.md),
    and a run that leaves out an input gets them. The tests give their inputs against the
    plugin's own defaults, so this design does not remember them. The analysis extents are
    the model origin."""
    pkg = Path(__file__).resolve().parents[1] / "plugin" / "shipshape"
    if not (pkg / "shipshape.wasm").exists():
        return
    try:
        approval = c.call("plugin.inspect", path=str(pkg))["approval"]
    except CadError:
        return  # a session that may not read the plugin folder cannot run the plugin either
    # The tests check the analyses against the Python code and closed forms with AP, the
    # centreplane and the baseline at the model origin (the default before v0.5.2). The new
    # default, the model's extents, has its own tests (test_plugin_extents.py).
    c.call("plugin.run", path=str(pkg), approval=approval, entry="drawing-units",
           params={"design_units": "keep", "remember_inputs": False, "extents": "given", "origin_x_mm": 0.0,
                   "origin_y_mm": 0.0, "origin_z_mm": 0.0, "show_box": False})


@pytest.fixture(scope="module")
def bodies(cad, workdir):
    """The box barge and the Wigley hull, side by side in one design."""
    cad.box("Barge", BOX.L, BOX.B, BOX.D, BOX.corner())
    (name,) = cad.insert_step(WIGLEY.write_step(workdir / "wigley.step"))
    assert name == "Wigley"
    return {"box": "Barge", "wigley": "Wigley"}


_headless = Cad.headless.__func__


def _headless_without_kept_inputs(cls, *args, plugin_defaults: bool = True, **kwargs) -> Cad:
    """`plugin_defaults=False`: run no plugin before the test (the test checks a design without it)."""
    c = _headless(cls, *args, **kwargs)
    if plugin_defaults:
        _plugin_defaults(c)
    return c


# Every headless SolidCraft of the tests, also the ones that a test opens itself.
Cad.headless = classmethod(_headless_without_kept_inputs)
