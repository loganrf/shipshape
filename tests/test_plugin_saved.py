"""Designs that an earlier Shipshape saved still work (Shipshape 1.0 goal "stable saved data").

``tests/data/saved-0.8/compare-barge-0.8.sc`` was saved by Shipshape 0.8.0 after runs of the
entries that v0.9.0 merged (``tests/data/saved-0.8/make.py``): weight-item, tank, condition,
windage-item, compartment, assembly-role, assembly-weights and baseline-compare. The merged
entries (loading-item, assembly, baseline) read the same data, and their dialogs open with the
inputs that the former entries kept (docs/entries-0.9.md)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from shipshape.cad import Cad
from test_plugin import PKG  # noqa: F401 (skips the module when the plugin is not built)

pytestmark = pytest.mark.cad

SAVED = Path(__file__).resolve().parent / "data" / "saved-0.8" / "compare-barge-0.8.sc"


@pytest.fixture(scope="module")
def saved(tmp_path_factory):
    work = tmp_path_factory.mktemp("saved")
    design = work / SAVED.name
    shutil.copy(SAVED, design)
    # No plugin run before the test: the design keeps the settings and inputs of 0.8.0.
    with Cad.headless(design=design, allow_paths=[work, PKG], plugin_defaults=False) as cad:
        yield cad


def run(cad, entry, **params):
    approval = cad.call("plugin.inspect", path=str(PKG))["approval"]
    r = cad.call("plugin.run", path=str(PKG), approval=approval, entry=entry, params=params)
    return r.get("result", r)


def test_loading_data_of_0_8_is_read(saved):
    doc = saved.call("storage.get", plugin="shipshape")["document"]
    assert doc["format"] == 1
    assert "Crew" in [i["name"] for i in doc["items"]]
    assert "Crew on board" in [c["name"] for c in doc["conditions"]]
    assert "Fore peak" in [c["name"] for c in doc["compartments"]]
    assert [w["name"] for w in doc["weather"]["windage"]] == ["Mast"]
    # The merged entry changes and removes the items that 0.8.0 added.
    run(saved, "loading-item", kind="weight", name="Crew", group="deadweight", mass_t=0.4, lcg_m=10.0, tcg_m=0.0,
        vcg_m=2.5, note=False)
    run(saved, "loading-item", kind="windage", name="Mast", remove=True, note=False)
    doc = saved.call("storage.get", plugin="shipshape")["document"]
    assert next(i for i in doc["items"] if i["name"] == "Crew")["mass"] == pytest.approx(0.4)
    assert doc["weather"]["windage"] == []


def test_role_of_0_8_is_read(saved):
    md = saved.call("component.metadata", component="Electronics")["properties"]
    assert md["shipshape.role"] == "mass-item" and float(md["shipshape.mass_kg"]) == 150.0


def test_kept_inputs_of_the_former_entries_are_the_defaults(saved):
    """assembly-weights kept forward +X, no floating position and the table drawing; baseline-compare
    kept the baseline Concept, forward +X and the table drawing. A run that leaves them out gets them."""
    res = run(saved, "assembly", note=False)
    assert res["drawing"] is not None
    assert res.get("afloat") in (None, False) and res.get("floating") is None
    res = run(saved, "baseline", action="compare", note=False)
    assert res["compare"]["baseline"] == "Concept" and res["drawing"] is not None
    # After a run of the new entry, its own kept inputs win.
    run(saved, "assembly", note=True, draw_table=False)
    assert run(saved, "assembly", note=False)["drawing"] is None
