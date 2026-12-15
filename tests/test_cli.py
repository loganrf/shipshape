from __future__ import annotations

import csv
import json

import pytest

from shipshape.cad import Cad
from shipshape.cli import _range, main


def test_range():
    assert _range("0.5:1.5:0.25") == [0.5, 0.75, 1.0, 1.25, 1.5]
    assert _range("1,2.5") == [1.0, 2.5]


@pytest.mark.cad
def test_setup_then_hydro(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    dims = {"loa": 22, "lwl": 20, "lbp": 20, "beam": 6, "bwl": 6, "depth": 3, "draft": 1.0}
    (tmp_path / "dims.json").write_text(json.dumps(dims))
    assert main(["setup", "new.sc", "--dims", "dims.json", "--n", "4", "--waterlines", "0.5,1", "--save", "hull.sc"]) == 0
    assert (tmp_path / "hull.sc").exists()
    # Add a barge to the saved design, then run the table from the command line.
    with Cad.headless(design=tmp_path / "hull.sc", allow_paths=[tmp_path]) as cad:
        assert "ss_LBP" in cad.parameters()
        cad.box("Barge", 20000, 6000, 3000, [0, -3000, 0])
        cad.save(tmp_path / "hull.sc")
    assert main(["hydro", "hull.sc", "--hull", "Barge", "--drafts", "0.5:1.5:0.5", "--out", "table.csv"]) == 0
    rows = list(csv.DictReader(open(tmp_path / "table.csv")))
    assert [float(r["draft"]) for r in rows] == [0.5, 1.0, 1.5]
    assert float(rows[1]["volume"]) == pytest.approx(120.0)
    assert float(rows[1]["bmt"]) == pytest.approx(3.0)
    # Drafts in percent of the hull height: the barge is 3 m high, keel on the baseline.
    assert main(["hydro", "hull.sc", "--hull", "Barge", "--drafts", "25%:50%:25%", "--out", "pct.csv"]) == 0
    rows = list(csv.DictReader(open(tmp_path / "pct.csv")))
    assert [float(r["draft"]) for r in rows] == pytest.approx([0.75, 1.5])
    with pytest.raises(ValueError, match="more than 0"):
        main(["hydro", "hull.sc", "--hull", "Barge", "--drafts", "0%,50%"])
    assert main(["bonjean", "hull.sc", "--hull", "Barge", "--stations", "0,10,20", "--drafts", "1", "--out", "b.json"]) == 0
    b = json.loads((tmp_path / "b.json").read_text())
    assert [r["T=1"] for r in b] == pytest.approx([6.0, 6.0, 6.0])


@pytest.mark.cad
def test_condition_from_the_command_line(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    with Cad.headless(allow_paths=[tmp_path]) as cad:
        cad.box("Barge", 20000, 6000, 3000, [0, -3000, 0])
        cad.box("FW", 2000, 2000, 1000, [2000, -1000, 200])
        cad.save(tmp_path / "barge.sc")
    loading = {
        "items": [{"name": "Lightship", "mass": 120.0, "lcg": 10.0, "tcg": 0.0, "vcg": 1.5}],
        "tanks": [{"name": "FW", "body": "FW", "density": 1.0}],
        "conditions": [{"name": "Departure", "items": ["Lightship"], "fills": {"FW": 50}}],
        "downflooding": {"vent": [15.0, -2.0, 2.5]},
    }
    (tmp_path / "loading.json").write_text(json.dumps(loading))
    common = ["barge.sc", "--hull", "Barge"]
    assert main(["condition", *common, "--loading", "loading.json", "--condition", "Departure",
                 "--heels", "0:60:5", "--out", "r.json"]) == 0
    r = json.loads((tmp_path / "r.json").read_text())
    assert r["condition"]["displacement"] == pytest.approx(122.0)
    assert r["criteria"]["passed"] and r["criteria"]["set_name"].endswith("Part A, 2.2")
    assert "2.2.1.3" in capsys.readouterr().err
    assert main(["tanks", *common, "--loading", "loading.json", "--steps", "2", "--out", "t.csv"]) == 0
    rows = list(csv.DictReader(open(tmp_path / "t.csv")))
    assert [float(x["volume"]) for x in rows] == pytest.approx([0.0, 2.0, 4.0])
    assert main(["gz", *common, "--displacement", "123", "--g", "10,0,1.5", "--heels", "0:20:10",
                 "--point", "vent=15,-2,2.5", "--out", "gz.csv"]) == 0
    assert len(list(csv.DictReader(open(tmp_path / "gz.csv")))) == 3
    assert main(["equilibrium", *common, "--displacement", "123", "--g", "10.2,0,1.5", "--out", "f.json"]) == 0
    assert json.loads((tmp_path / "f.json").read_text())["trim"] < 0
    assert main(["kn", *common, "--displacements", "100,150", "--heels", "0,10", "--out", "kn.csv"]) == 0
