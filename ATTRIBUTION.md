# Attribution

The non-code files of the plugin package and of the SolidCraft Workshop listing, with their
author, source and licence. All of them are original work of this repository. No file comes from
another CAD product, and no picture shows another product.

| File | Author | Source | Licence |
|---|---|---|---|
| plugin/shipshape/icons/*.svg | Shipshape contributors | Written for Shipshape (hand-written SVG paths) | MIT |
| plugin/shipshape/plugin.json, plugin/shipshape/tests/*.json | Shipshape contributors | Written for Shipshape | MIT |
| docs/img/sheet-*.png, docs/img/hull-*.png | Shipshape contributors | Captures of the Shipshape plugin running in a headless SolidCraft, made with docs/img/make_captures.py | MIT |
| docs/img/workshop-cover.png | Shipshape contributors | Made from the captures above with docs/img/make_workshop_cover.py; its text uses the DejaVu Sans font (DejaVu fonts licence, Bitstream Vera derived, free to use in pictures) | MIT |
| docs/img/*.svg | Shipshape contributors | Diagrams made with docs/img/make_diagrams.py | MIT |
| tests/data/hull-100ft.sc, examples/** | Shipshape contributors | Test and example designs made for Shipshape | MIT |

## Code from other projects

| Shipshape code | From | Licence |
|---|---|---|
| `planing.tau_crit` (the cubic fits of the Day and Haag porpoising limits), and `planing.eom`, `planing.forces` (the added mass, damping and restoring of the dynamic porpoising check, Faltinsen 2005, section 9.4.1), with their ports in `plugin/shipshape-src/src/planing.rs` | [OpenPlaning](https://github.com/elcf/python-openplaning) 0.4.9, E. L. Castro-Feliciano | MIT |
| tests/data/saved-0.8/compare-barge-0.8.sc | A design saved by Shipshape 0.8.0 (tests/data/saved-0.8/make.py) | MIT |
