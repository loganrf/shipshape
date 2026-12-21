"""The entry dialogs (docs/dialogs.md): the layout that plugin/dialogs.py writes, and the unit
choices that follow Drawing units."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "plugin" / "shipshape" / "plugin.json"


def test_layout_is_applied():
    """plugin.json and the unit table are as `plugin/dialogs.py apply` writes them."""
    r = subprocess.run([sys.executable, str(ROOT / "plugin" / "dialogs.py"), "check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_every_dialog_has_sections():
    m = json.loads(MANIFEST.read_text())
    assert "dialog@0.1" in m["capabilities"]
    assert len(MANIFEST.read_bytes()) < 128 * 1024  # SolidCraft refuses a larger plugin.json
    for e in m["runtime"]["entries"]:
        s = e["input_schema"]
        props = list(s["properties"].values())
        assert s["x-solidcraft-field-order"] == "declared" and s["x-solidcraft-sections"] == "collapsible", e["name"]
        assert "x-solidcraft-section" in props[0], e["name"]
        for p in props:
            h = p.get("x-solidcraft-section")
            assert h is None or 0 < len(h) <= 80


def _cad_entry(cad, pkg, which, **params):
    approval = cad.call("plugin.inspect", path=str(pkg))["approval"]
    base = {} if which == "drawing-units" else {"note": False}  # drawing-units has no note
    r = cad.call("plugin.run", path=str(pkg), approval=approval, entry=which, params={**base, **params})
    return r.get("result", r)


@pytest.mark.cad
def test_numbers_follow_the_unit_choices(cad):
    from test_plugin import PKG  # skips when the plugin is not built

    def run(which, **params):
        return _cad_entry(cad, PKG, which, **params)

    stored = lambda: cad.call("storage.get", plugin="shipshape")["document"]  # noqa: E731
    run("loading-data", data=json.dumps({"items": [], "tanks": [], "conditions": []}), mode="replace")
    try:
        # Units given in the run.
        run("loading-item", kind="weight", name="A", group="deadweight", mass_t=2.0, lcg_m=10.0, tcg_m=0.0, vcg_m=1.0,
            mass_unit="LT", length_unit="ft")
        a = stored()["items"][0]
        assert a["mass"] == pytest.approx(2.0 * 1.0160469088)
        assert a["lcg"] == pytest.approx(3.048) and a["vcg"] == pytest.approx(0.3048)
        # No unit choices: the numbers are in m and t (SI drawing units).
        run("loading-item", kind="weight", name="B", group="deadweight", mass_t=2.0, lcg_m=10.0, tcg_m=0.0, vcg_m=1.0)
        assert stored()["items"][1]["mass"] == pytest.approx(2.0) and stored()["items"][1]["lcg"] == pytest.approx(10.0)
        # Drawing units in ft and kg: the hook gives the unit choices that a run leaves out.
        res = run("drawing-units", length="ft", mass="kg", small_length="in")
        # The design units follow the lengths (design_units "lengths", the default).
        assert res["design_units"] == "ft"
        assert cad.call("document.inspect")["units"] == "ft"
        run("loading-item", kind="weight", name="C", group="deadweight", mass_t=500.0, lcg_m=10.0, tcg_m=0.0, vcg_m=1.0)
        c = stored()["items"][2]
        assert c["mass"] == pytest.approx(0.5) and c["lcg"] == pytest.approx(3.048)
        # A run can still give its numbers in m and t.
        run("loading-item", kind="weight", name="D", group="deadweight", mass_t=2.0, lcg_m=10.0, tcg_m=0.0, vcg_m=1.0,
            mass_unit="t", length_unit="m")
        assert stored()["items"][3]["mass"] == pytest.approx(2.0) and stored()["items"][3]["lcg"] == pytest.approx(10.0)
        with pytest.raises(Exception):
            run("loading-item", kind="weight", name="E", mass_t=1.0, lcg_m=1.0, tcg_m=0.0, vcg_m=1.0, length_unit="furlong")
        # Small craft: Drawing units in cm; the design units follow.
        res = run("drawing-units", length="cm", mass="kg", small_length="mm", power="W")
        assert res["design_units"] == "cm" and cad.call("document.inspect")["units"] == "cm"
        run("loading-item", kind="weight", name="F", group="deadweight", mass_t=1.5, lcg_m=45.0, tcg_m=0.0, vcg_m=8.0)
        f = stored()["items"][4]
        assert f["mass"] == pytest.approx(0.0015) and f["lcg"] == pytest.approx(0.45) and f["vcg"] == pytest.approx(0.08)
    finally:
        back = run("drawing-units", length="m", mass="t", small_length="mm", power="auto", design_units="mm")
        assert back["design_units"] == "mm"
        assert run("drawing-units", length="m", design_units="keep")["design_units"] is None
        run("loading-data", data=json.dumps({"items": [], "tanks": [], "conditions": []}), mode="replace")


@pytest.mark.cad
def test_dialogs_remember_the_last_inputs(cad, bodies):
    """The next run of an analysis gets the inputs of its last run (in m, t and m², changed to the
    units of the run), and Drawing units can turn this off."""
    from test_plugin import PKG

    def run(which, **params):
        return _cad_entry(cad, PKG, which, **params)

    hull = [{"type": "body", "name": bodies["box"]}]
    run("drawing-units", design_units="keep", remember_inputs=True)
    try:
        # A run with no note and no drawing does not change the design, so it keeps nothing.
        run("kn-table", hull=hull, forward="+X", first_t=50.0, last_t=60.0, count=2, heel_max_deg=10, heel_step_deg=10)
        with pytest.raises(Exception, match="first displacement|is required"):
            run("kn-table", hull=hull, forward="+X")
        first = run("kn-table", hull=hull, forward="+X", first_t=50.0, last_t=60.0, count=2, heel_max_deg=10,
                    heel_step_deg=10, note=True)
        again = run("kn-table", hull=hull, forward="+X")
        assert again["displacements"] == first["displacements"] == pytest.approx([50.0, 60.0])
        # In LT, the kept 50 t is 49.21 LT: the run gets the same displacement.
        run("drawing-units", length="m", mass="LT", design_units="keep")
        lt = run("kn-table", hull=hull, forward="+X")
        assert lt["displacements"] == pytest.approx([50.0, 60.0])
        # Off: the defaults of plugin.json again.
        run("drawing-units", length="m", mass="t", design_units="keep", remember_inputs=False)
        with pytest.raises(Exception, match="first displacement|is required"):
            run("kn-table", hull=hull, forward="+X")
    finally:
        run("drawing-units", length="m", mass="t", small_length="mm", design_units="mm", remember_inputs=False)


@pytest.mark.cad
def test_power_and_area_follow_the_unit_choices(cad):
    """A number in kW follows `power_unit` (kW, W), and a number in m² follows `area_unit` (m², cm², ft²).
    The run fails at the check of the installed power: the message gives the power in kW."""
    from test_plugin import PKG

    m = json.loads((PKG / "plugin.json").read_text())
    props = next(e for e in m["runtime"]["entries"] if e["name"] == "propulsion")["input_schema"]["properties"]
    assert props["max_power_kw"]["x-solidcraft-unit-from"] == "power_unit"
    assert props["aux_kw"]["x-solidcraft-unit-from"] == "power_unit"
    assert [o["const"] for o in m["$defs"]["power_unit"]["oneOf"]] == ["kW", "W"]
    assert [o["const"] for o in m["$defs"]["area_unit"]["oneOf"]] == ["m²", "cm²", "ft²"]
    assert [o["const"] for o in m["$defs"]["length_unit"]["oneOf"]] == ["m", "cm", "ft"]
    # 0 W is not above 0: the same check as 0 kW.
    with pytest.raises(Exception, match="above 0|exclusiveMinimum|must be"):
        _cad_entry(cad, PKG, "propulsion", hull=[{"type": "body", "name": "none"}], forward="+X", draft_mm=100.0,
                   max_power_kw=0.0, power_unit="W")


def _resolved(m: dict, prop: dict) -> dict:
    if "$ref" not in prop:
        return prop
    out = dict(m["$defs"][prop["$ref"].split("/")[-1]])
    out.update({k: v for k, v in prop.items() if k != "$ref"})
    return out


def _conditions(c: dict):
    for key in ("all", "any"):
        if key in c:
            for x in c[key]:
                yield from _conditions(x)
            return
    yield c


def test_conditions_name_a_check_box_or_a_choice():
    """A field shows (or is grey) only on a check box or a choice of the same dialog, never on a
    text field. In v0.5.0 the draft of Resistance showed only when the loading condition text was
    exactly empty, and the dialog had no draft (v0.5.1)."""
    m = json.loads(MANIFEST.read_text())
    for e in m["runtime"]["entries"]:
        props = e["input_schema"]["properties"]
        for k, p in props.items():
            for key in ("x-solidcraft-visible-when", "x-solidcraft-enabled-when"):
                if key not in p:
                    continue
                for c in _conditions(p[key]):
                    where = f"{e['name']}.{k} {key}"
                    assert c["field"] in props, where
                    q = _resolved(m, props[c["field"]])
                    values = c["in"] if "in" in c else [c["eq"]]
                    if q.get("type") == "boolean":
                        assert all(isinstance(v, bool) for v in values), where
                    else:
                        consts = [o["const"] for o in q.get("oneOf", [])]
                        assert consts, f"{where}: names the text field {c['field']}"
                        assert all(v in consts for v in values), where


def test_draft_and_weight_always_show():
    """The draft, the displacement and the centres show whatever the loading condition holds,
    and a draft comes before its loading condition ("blank: the draft above")."""
    m = json.loads(MANIFEST.read_text())
    entries = {e["name"]: e["input_schema"]["properties"] for e in m["runtime"]["entries"]}
    for name, keys in {"resistance": ["draft_mm"], "propulsion": ["draft_mm"], "cfd": ["draft_mm"],
                       "stab-gz": ["displacement_t", "kg_m", "lcg_m", "tcg_m", "fsm_tm"],
                       "planing": ["displacement_t", "lcg_m"]}.items():
        props = entries[name]
        for k in keys:
            assert "x-solidcraft-visible-when" not in props[k], f"{name}.{k}"
        if "draft_mm" in keys:
            order = list(props)
            assert order.index("draft_mm") < order.index("condition"), name
