# Multihulls (v0.9.0)

Shipshape analyses a catamaran or a trimaran as one hull of more than one part. Give all the
hull bodies (`--hull "Port hull" "Starboard hull"`, or all of them in the plugin's hull selection).
A single body with a cross deck above the waterline is also correct.

## What works

| Analysis | Multihull | Check |
| --- | --- | --- |
| Hydrostatics (`hydro`, `hydro-table`) | Yes. IT has the parallel-axis term of each hull | Closed forms of the test hull, to 1e-6 |
| Floating position, GM, GZ (`stab-gz`, conditions) | Yes, also when the windward hull comes out of the water | GMt to 1e-6; GZ at 1° = GMt sin 1° to 0.2 % |
| Resistance (`resistance`, `propulsion`) | Equal hulls: n × one demihull, with no interference | Equal to n × the CLI run of one demihull |
| Planing (Savitsky) | No: the method is for one planing surface | - |
| ISO 12217 | No: section 6.6 (habitable multihulls) is not checked | - |

## Resistance

When the hull below the waterline is in separate parts side by side, `resistance.demihulls`
(Python) and `resistance::demihulls` (plugin) use one demihull:

- The parts that overlap in y are one hull. With equal hulls (volumes within 2 %), B is the
  breadth of one hull, and the volume, S, Am, Awp, ABT, AT and SAPP are divided by the number
  of hulls. `used.hulls` gives that number. The forces and powers of each row are multiplied by it.
- iE comes from Holtrop's formula: the measured iE uses half-breadths from the centreplane,
  which are not those of a demihull.
- There is no interference term between the hulls. The hulls change each other's wave system,
  and the true resistance can be higher or lower. The note says so. Check with CFD or a tow test.
- With hulls of unequal volume (a trimaran with a large main hull), the run treats the hull as
  one hull, with a note that this is not correct for a multihull.
- In `propulsion`, the displacement of the thrust and ventilation checks is that of all hulls.
  The Holtrop w and t use the demihull values (for example one propeller in each hull).

## The test hull

`shipshape.testbodies.Catamaran`: two Wigley demihulls (L 2 m, B 0.2 m, T 0.1 m, D 0.3 m) with
their centre planes 0.8 m apart, and no cross deck. `Catamaran.exact(draft)` gives the closed
forms. Tests: `tests/test_catamaran.py` (Python) and `tests/test_plugin_catamaran.py` (plugin).

The plugin GZ needed a marinekit change (marinekit PR 12): the box of a body is conservative, and
the windward hull can be all above a heeled waterplane while its box crosses it. The exact extent
along the plane normal now decides. The plugin needs the command `solid.move` for this.
