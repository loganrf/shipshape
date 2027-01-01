"""Makes ``compare-barge-0.8.sc``: a design that Shipshape 0.8.0 saved, for the test of saved
designs (tests/test_plugin_saved.py). Run it once with the 0.8.0 plugin built:

    git worktree add ../ss-080 v0.8.0 && (cd ../ss-080 && plugin/build.sh 0.66.0)
    python tests/data/saved-0.8/make.py ../ss-080/plugin/shipshape

It starts from plugin/shipshape/tests/compare-barge.sc (the V-10 barge assembly with the
baseline "Concept") and runs the 0.8.0 entries that v0.9.0 merged, with the dialogs that
remember the inputs: weight-item, tank, condition, windage-item, compartment, assembly-role,
assembly-weights (drawing: table) and baseline-compare (drawing: table).
"""

import sys
from pathlib import Path

from marinekit.cad import Cad

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
pkg = Path(sys.argv[1]).resolve()
out = HERE / "compare-barge-0.8.sc"

with Cad.headless(design=ROOT / "plugin" / "shipshape" / "tests" / "compare-barge.sc", allow_paths=[HERE, pkg]) as cad:
    approval = cad.call("plugin.inspect", path=str(pkg))["approval"]

    def run(entry, **params):
        r = cad.call("plugin.run", path=str(pkg), approval=approval, entry=entry, params=params)
        return r.get("result", r)

    assert run("drawing-units", design_units="keep", remember_inputs=True)
    run("weight-item", name="Crew", group="deadweight", mass_t=0.3, lcg_m=10.0, tcg_m=0.0, vcg_m=2.5, note=False)
    run("tank", name="Hold", box_x_from_m=2.0, box_x_to_m=4.0, box_z_from_m=0.0, box_z_to_m=1.0, note=False)
    run("condition", name="Crew on board", items="all", fills="Hold 50", note=False)
    run("windage-item", name="Mast", area_m2=1.5, z_m=6.0, note=False)
    run("compartment", name="Fore peak", box_x_from_m=17.0, box_x_to_m=20.0, cases="Bow", note=False)
    run("assembly-role", component="Electronics", role="mass-item", mass_kg=150.0, cg_mm="500,0,400")
    run("assembly-weights", forward="+X", draw_table=True, afloat=False, note=True)
    run("baseline-compare", baseline="Concept", forward="+X", draw_table=True, note=True)
    cad.save(out)
print("wrote", out)
