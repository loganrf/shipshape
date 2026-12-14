"""EX-10: `export-tables` writes the tables of the last run of each analysis entry as CSV and
JSON files in the approved export folder."""

from __future__ import annotations

import csv
import json

import pytest

from conftest import BOX
from shipshape.cad import Cad
from test_plugin import PKG  # noqa: F401 (skips the module when the plugin is not built)
from test_plugin_export import home, install, package  # noqa: F401 (fixtures)

pytestmark = pytest.mark.cad

BARGE = [{"type": "body", "name": "Barge"}]


def test_export_tables(home, package, tmp_path):  # noqa: F811
    out = tmp_path / "out"
    out.mkdir()
    with Cad.headless(allow_paths=[package.parent, out, home, PKG, tmp_path]) as cad:
        cad.box("Barge", BOX.L, BOX.B, BOX.D, BOX.corner())
        plug = install(cad, package, out)
        with pytest.raises(Exception, match="run an analysis first"):
            plug.run("export-tables")

        # A run with no note and no drawing does not change the design: it keeps no tables.
        plug.run("hydro-table", hull=BARGE, forward="+X", first_mm=500, last_mm=1500, count=3)
        with pytest.raises(Exception, match="run an analysis first"):
            plug.run("export-tables")
        hydro = plug.run("hydro-table", hull=BARGE, forward="+X", first_mm=500, last_mm=1500, count=3, note=True)
        kn = plug.run("kn-table", hull=BARGE, forward="+X", first_t=100.0, last_t=150.0, count=2, heel_max_deg=30,
                      heel_step_deg=15, note=True)
        res = plug.run("export-tables", name="barge")
        assert res["entries"] == ["hydro-table", "kn-table"] and res["written"] is True
        paths = [f["path"] for f in res["files"]]
        assert "barge-hydro-table.json" in paths and "barge-hydro-table-rows.csv" in paths

        # The CSV has the rows of the reply, with the same keys and values.
        with open(out / "barge-hydro-table-rows.csv", newline="") as f:
            rows = list(csv.DictReader(f))
        assert len(rows) == len(hydro["rows"]) == 3
        for got, want in zip(rows, hydro["rows"]):
            for k, v in want.items():
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    assert float(got[k]) == pytest.approx(v, rel=1e-12), k

        # The JSON has each table of the entry with its columns and rows.
        doc = json.loads((out / "barge-kn-table.json").read_text())
        assert doc["entry"] == "kn-table"
        tables = {t["name"]: t for t in doc["tables"]}
        assert set(tables) == {"values", "displacements", "heels", "kn"}
        # A matrix: a row for each displacement, a column for each heel.
        assert tables["kn"]["columns"] == ["displacements", "kn at heels 0.0", "kn at heels 15.0", "kn at heels 30.0"]
        for row, d, k in zip(tables["kn"]["rows"], kn["displacements"], kn["kn"]):
            assert row["displacements"] == pytest.approx(d) and [row[c] for c in tables["kn"]["columns"][1:]] == pytest.approx(k)
        assert (out / "barge-kn-table-kn.csv").exists()

        # One entry, one format; a wrong name is refused.
        one = plug.run("export-tables", entries="hydro-table", format="csv", name="only")
        assert all(f["path"].endswith(".csv") and f["entry"] == "hydro-table" for f in one["files"])
        with pytest.raises(Exception, match="not an analysis entry"):
            plug.run("export-tables", entries="hull-setup")
        with pytest.raises(Exception, match="has no tables"):
            plug.run("export-tables", entries="stab-gz")
        assert sorted(cad.measure()) == ["Barge"]
