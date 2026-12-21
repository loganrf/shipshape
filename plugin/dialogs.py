#!/usr/bin/env python3
"""The layout of the Shipshape entry dialogs: field order, section headings and units.

    dialogs.py apply    Write the layout into plugin/shipshape/plugin.json, and write the unit
                        table plugin/shipshape-src/src/dialog_units.json that the plugin reads.
    dialogs.py check    Exit 1 if plugin.json or the unit table is not as `apply` writes them.

The rules (docs/dialogs.md):

- Each dialog has sections with a heading (`x-solidcraft-section`), and the sections fold
  (`x-solidcraft-sections: collapsible`). The order is: the hull and the water, the inputs of
  the analysis, "Results" (note, drawings, files), "Hull axes and origin", "Units".
- A number in m, t, m², kW or kWh follows a unit choice of the same dialog (`x-solidcraft-unit-from`):
  `length_unit` (m, cm, ft), `mass_unit` (t, kg, LT), `area_unit` (m², cm², ft²), `power_unit`
  (kW, W) or `energy_unit` (kWh, Wh; it follows the power unit of Drawing units). The dialog hook gives these choices the units of the entry Drawing units. The plugin
  changes the numbers back to m, t, m² and kW before it uses them (src/dialog.rs). A text list of distances in m follows
  `length_unit` too.
- A number in mm is a SolidCraft length: the dialog shows it in the design's units.
- A field that LAYOUT does not name stays after the field that is before it in plugin.json.
- After a merge conflict in plugin.json: take the other branch's file, then run `apply`. It
  also makes the title and unit fixes (DEF_FIXES) and the Drawing units fields again.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "shipshape" / "plugin.json"
TABLE = HERE / "shipshape-src" / "src" / "dialog_units.json"

AXES = ("Hull axes and origin", ["forward", "up", "origin_from", "origin_x_mm", "origin_y_mm", "origin_z_mm"])
RESULT_KEYS = ["note", "draw_table", "draw_curves", "draw_side", "side", "dwl_t", "draw_gz", "draw_gz_table",
               "draw_criteria", "draw_kn", "draw_chart", "curves", "draw", "paper", "table", "offsets_table",
               "save_items", "write_files", "write_report"]
RESULTS = "Results"
UNITS = "Units (from Drawing units)"

# The unit choices. The base unit (the first) is the unit that the plugin uses.
UNIT_FIELDS = {
    "length_unit": {"base": "m", "title": "Lengths", "consts": [("m", "m"), ("cm", "cm"), ("ft", "ft")]},
    "mass_unit": {"base": "t", "title": "Masses", "consts": [("t", "t"), ("kg", "kg"), ("LT", "LT (long ton)")]},
    "area_unit": {"base": "m²", "title": "Areas", "consts": [("m²", "m²"), ("cm²", "cm²"), ("ft²", "ft²")]},
    "power_unit": {"base": "kW", "title": "Powers", "consts": [("kW", "kW"), ("W", "W")]},
    # Battery energy (EL1). Drawing units has no energy setting: it follows Forces and powers (kW: kWh, W: Wh).
    "energy_unit": {"base": "kWh", "title": "Energies", "consts": [("kWh", "kWh"), ("Wh", "Wh")]},
}
UNIT_OF = {spec["base"]: name for name, spec in UNIT_FIELDS.items()}
# Text fields with distances in m, separated by spaces.
LISTS = {"custom_stations", "waterlines", "buttocks", "bulkheads", "inner_decks", "sections"}

# Entries with a dialog hook but no unit choices: Drawing units shows the units that the design has.
HOOK_ONLY = {"drawing-units"}


def remembered_entries() -> set[str]:
    """The entries that remember their inputs (`remember` in src/dialog.rs). They need the dialog
    hook, which gives the kept inputs as defaults (before v0.9.0, nine of them had no hook)."""
    import re
    text = (HERE / "shipshape-src" / "src" / "dialog.rs").read_text()
    body = re.search(r"remember: &\[(.*?)\]", text, re.S).group(1)
    return set(re.findall(r'"([^"]+)"', body))

# `propulsion` (EL2): the propeller fields or the thruster fields, from the drive (a choice).
PROPELLER_KEYS = ["screws", "diameter_mm", "blades", "hub_mm", "ear", "pitch_ratio", "rpm", "keller_k", "scale",
                  "design_speed_kn", "eta_s", "eta_g", "max_power_kw", "wake_w", "wake_t"]
# `propulsion` (EL3): battery sizing, with the power source battery.
SIZING_KEYS = ["target_range_nm", "target_speed_kn", "specific_energy", "energy_density", "battery_lcg_m",
               "battery_tcg_m", "battery_vcg_m"]
# `propulsion` (EL3): the Savitsky inputs, with the method savitsky.
PLANING_KEYS = ["beam_mm", "deadrise_deg", "vcg_m", "simple", "f_m", "epsilon_deg"]
THRUSTER_KEYS = ["thruster_data", "thruster_file", "thruster_count", "thruster_vmax_kn", "thruster_volts",
                 "thruster_w", "thruster_t", "thruster_z_mm", "thruster_d_mm"]

# entry: [(heading, [field, ...]), ...]. RESULTS and AXES are added for the fields they name.
LAYOUT = {
    "hull-setup": [
        ("Main dimensions", ["loa_m", "lwl_m", "lbp_m", "beam_m", "bwl_m", "depth_m", "draft_m"]),
        ("Sheer, stem, keel and transom", ["sheer_ap_m", "sheer_fp_m", "stem_rake_deg", "keel_rise_m",
                                           "deadrise_deg", "transom_width_m", "transom_height_m"]),
        ("Stations, waterlines and buttocks", ["stations", "half_stations", "custom_stations", "waterline_spacing_m",
                                               "waterlines", "buttock_spacing_m", "buttocks"]),
        ("Starting sections", ["section", "bilge_radius_m", "chine_height_m"]),
        ("Targets (shown in the Hull loft note)", ["target_cb", "target_cp", "target_cm", "target_lcb_m"]),
    ],
    "hull-loft": [
        ("Sections and rails", ["prefix", "body_name", "mirror", "keel_rail", "rail_prefix"]),
        (RESULTS, ["curves", "draft_mm", "note"]),
    ],
    "hydro-table": [
        ("Hull", ["hull", "density"]),
        ("Drafts", ["draft_basis", "first_mm", "last_mm", "first_pct", "last_pct", "count"]),
        ("Reference lengths", ["midship_mm", "lpp_mm"]),
        (RESULTS, ["note", "draw_table", "draw_curves", "draw_side", "side", "dwl_t"]),
    ],
    "stab-gz": [
        ("Hull", ["hull", "density"]),
        ("Loading", ["condition", "displacement_t", "kg_m", "lcg_m", "tcg_m", "fsm_tm"]),
        ("Heel and criteria", ["heel_max_deg", "heel_step_deg", "free_trim", "criteria", "criteria_file", "flooding"]),
        ("Reference lengths", ["x_ref_mm", "lpp_mm"]),
    ],
    "kn-table": [
        ("Hull", ["hull", "density"]),
        ("Displacements and heels", ["first_t", "last_t", "count", "heel_max_deg", "heel_step_deg"]),
        ("Reference lengths", ["x_ref_mm", "lpp_mm"]),
    ],
    "resistance": [
        ("Hull and method", ["hull", "density", "method", "stern"]),
        ("Draft or loading", ["draft_mm", "condition"]),
        ("Speeds", ["speed_first_kn", "speed_last_kn", "speed_count", "hull_speed", "cruise_speed_kn", "top_speed_kn"]),
        ("Appendages", ["appendages", "sapp_m2", "k2"]),
        ("Holtrop formulas in place of measured values", ["ie_formula", "s_formula"]),
    ],
    "propulsion": [
        ("Hull and method", ["hull", "density", "method", "stern"]),
        ("Draft or loading", ["draft_mm", "condition"]),
        ("Speeds", ["speed_first_kn", "speed_last_kn", "speed_count", "hull_speed", "cruise_speed_kn", "top_speed_kn", "design_speed_kn"]),
        ("Planing (Savitsky)", PLANING_KEYS),
        ("Appendages", ["appendages", "sapp_m2", "k2"]),
        ("Holtrop formulas in place of measured values", ["ie_formula", "s_formula"]),
        ("Drive", ["drive"]),
        ("Propeller", ["screws", "diameter_mm", "blades", "hub_mm", "ear", "pitch_ratio", "rpm", "keller_k", "scale", "wake_w", "wake_t"]),
        ("Thrusters from a data sheet", THRUSTER_KEYS),
        ("Engines and drive train", ["max_power_kw", "eta_s", "eta_g", "power_source", "margin_pct"]),
        ("Fuel and range", ["fuel_t", "fuel_tanks", "sfc", "reserve_pct", "aux_kw"]),
        ("Battery and range", ["battery_kwh", "chemistry", "pack_v", "dod_pct", "soh_pct", "temp_factor",
                               "battery_reserve_pct", "c_rate", "peukert", "rated_hours", "eta_bus", "motor_rated_kw",
                               "motor_eta", "ctrl_eta", "hotel_kw"]),
        ("Battery sizing", SIZING_KEYS),
    ],
    "planing": [
        ("Hull", ["hull", "density"]),
        ("Weight and centre", ["condition", "displacement_t", "lcg_m", "vcg_m"]),
        ("Thrust line", ["simple", "f_m", "epsilon_deg"]),
        ("Planing surface", ["beam_mm", "deadrise_deg", "dcf"]),
        ("Dynamic porpoising check", ["r_g_m"]),
        ("Speeds", ["speed_first_kn", "speed_last_kn", "speed_count", "cruise_speed_kn", "top_speed_kn"]),
    ],
    # cfd-case and cfd-import became one entry, cfd, in v0.5.0 (PR 43).
    "cfd": [
        ("Step", ["step"]),
        ("Hull", ["hull", "density"]),
        ("Draft or loading", ["draft_mm", "condition"]),
        ("Runs", ["speeds", "name", "iterations", "processors"]),
        ("Mesh", ["cells_per_length", "hull_level", "layers", "full_width", "chord_mm", "mesh_study", "design_speed_kn"]),
        (RESULTS, ["note", "draw_chart", "draw_table", "write_files"]),
    ],
    "damage-stability": [
        ("Analysis", ["analysis"]),
        ("Hull", ["hull", "density"]),
        ("Loading", ["condition", "displacement_t", "lcg_m", "kg_m"]),
        ("Damage case", ["case", "heel_max_deg", "heel_step_deg", "flooding"]),
        ("Floodable length", ["permeability", "centres", "margin_mm"]),
        ("Reference lengths", ["x_ref_mm", "lpp_mm"]),
    ],
    "iso-12217": [
        ("Hull", ["hull", "density"]),
        ("Inputs", ["data", "heel_max_deg", "heel_step_deg"]),
        ("Reference lengths", ["x_ref_mm", "lpp_mm"]),
    ],
    # weight-item, tank, condition, windage-item and compartment became one entry, loading-item,
    # in v0.9.0 (docs/entries-0.9.md).
    "loading-item": [
        ("Item", ["kind", "name", "remove", "body"]),
        ("Weight item", ["group", "weight_group", "mass_t", "lcg_m", "tcg_m", "vcg_m"]),
        ("Tank", ["density_t_m3"]),
        ("Compartment", ["permeability", "cases"]),
        ("Box in the hull (when no body)", ["box_x_from_m", "box_x_to_m", "box_y_from_m", "box_y_to_m",
                                           "box_z_from_m", "box_z_to_m"]),
        ("Battery", ["battery", "chemistry", "energy_kwh"]),
        ("Loading condition", ["items", "fills"]),
        ("Windage item", ["area_m2", "z_m"]),
    ],
    "loading-data": [("Loading data", ["data", "mode", "flooding"])],
    "weather-inputs": [
        ("Windage", ["hull_windage", "windage_from_assembly"]),
        ("Deck edge and roll", ["deck_edge", "bilge_keel_area_m2", "sharp_bilge", "roll_period_s"]),
    ],
    "drawing-units": [("Units of the drawings and the input dialogs", ["length", "mass", "small_length", "power"]),
                      ("Design units", ["design_units"]),
                      ("Dialogs", ["remember_inputs"]),
                      ("Analysis extents", ["extents", "hull", "forward", "up", "origin_x_mm", "origin_y_mm", "origin_z_mm",
                                            "length_mm", "height_mm", "show_box"])],
    "lightship-estimate": [
        ("Hull and deckhouse", ["hull", "house"]),
        ("Plating", ["material_density_t_m3", "shell_mm", "deck_mm", "transom_mm", "bulkhead_mm", "bulkheads",
                     "inner_deck_mm", "inner_decks", "house_mm"]),
        ("Margins", ["framing_percent", "margin_percent", "kg_margin_mm"]),
        ("Floating position", ["afloat", "dwl_mm"]),
    ],
    "loading-report": [
        ("Hull", ["hull", "density"]),
        ("Conditions", ["condition"]),
        ("Stability booklet", ["booklet", "criteria", "criteria_file", "booklet_damage", "name", "standards"]),
    ],
    "export-cfd": [
        ("Hull", ["hull", "density"]),
        ("STL file", ["name", "units", "half", "ship_frame", "chord_mm"]),
        ("Sidecar data", ["draft_mm", "lcg_m", "lpp_mm", "openfoam"]),
    ],
    "export-lines": [
        ("Hull", ["hull"]),
        ("Lines", ["size_basis", "stations", "lpp_mm", "lpp_pct", "waterline_spacing_mm", "waterline_spacing_pct",
                   "buttock_spacing_mm", "buttock_spacing_pct", "dwl_mm", "dwl_pct", "diagonals", "diagonal_angle_deg"]),
        ("Files", ["name", "chord_mm"]),
    ],
    "export-tables": [("Tables", ["entries", "format", "name"])],
    "bonjean": [
        ("Hull", ["hull"]),
        ("Stations and drafts", ["size_basis", "stations", "lpp_mm", "lpp_pct", "count", "top_mm", "top_pct", "dwl_mm",
                                 "dwl_pct", "chord_mm"]),
        (RESULTS, ["note", "draw", "paper", "table"]),
    ],
    "lines-drawing": [
        ("Hull", ["hull"]),
        ("Lines", ["size_basis", "stations", "lpp_mm", "lpp_pct", "waterline_spacing_mm", "waterline_spacing_pct",
                   "buttock_spacing_mm", "buttock_spacing_pct", "dwl_mm", "dwl_pct", "diagonals", "diagonal_angle_deg"]),
    ],
    "arrangement-drawing": [
        ("Hull", ["hull"]),
        ("Views", ["sections", "draft_mm", "lpp_mm", "hidden_lines", "labels", "sub_assemblies"]),
    ],
    "tank-table": [
        ("Hull", ["hull"]),
        ("Tanks", ["tank", "steps"]),
    ],
    # assembly-role and assembly-weights became one entry, assembly, in v0.9.0.
    "assembly": [
        ("Action", ["action"]),
        ("Component", ["component", "role", "mass_kg", "cg_mm"]),
        ("Envelope", ["envelope_from", "cap_mm", "keep_envelope"]),
        ("Lightship", ["density", "afloat"]),
    ],
    # baseline-compare became the action compare of baseline in v0.9.0.
    "baseline": [
        ("Baseline", ["action", "name", "baseline", "density"]),
        ("Save", ["hull", "conditions", "criteria", "criteria_file", "heel_max_deg", "heel_step_deg"]),
        ("Import", ["data"]),
        ("Export", ["file"]),
        ("Envelope", ["envelope_from", "cap_mm"]),
        ("Flags", ["mass_pct", "draft_mm", "gmt_pct"]),
    ],
}

# Fields that show only when they apply (`x-solidcraft-visible-when`). A hidden field is not sent:
# the plugin uses its default. A condition names only a check box or a choice (oneOf), never a
# text field: the draft, displacement and centres were hidden when the loading condition text
# was not exactly empty (a space, or a condition kept from an earlier run), and the dialog then
# had no draft (v0.5.1). These fields now always show; a loading condition overrides them.
# A length field in mm and its field in % of the analysis extents (size_basis).
PCT_PAIRS = {"lpp_mm": "lpp_pct", "waterline_spacing_mm": "waterline_spacing_pct",
             "buttock_spacing_mm": "buttock_spacing_pct", "dwl_mm": "dwl_pct", "top_mm": "top_pct"}
EXTENTS_SET = {"field": "extents", "in": ["model", "given"]}
# `propulsion` (EL1): the fuel fields or the battery fields, from the power source (a choice).
FUEL_KEYS = ["fuel_t", "fuel_tanks", "sfc", "reserve_pct", "aux_kw"]
BATTERY_KEYS = ["battery_kwh", "chemistry", "pack_v", "dod_pct", "soh_pct", "temp_factor", "battery_reserve_pct",
                "c_rate", "peukert", "rated_hours", "eta_bus", "motor_rated_kw", "motor_eta", "ctrl_eta", "hotel_kw"]
# `loading-item` (v0.9.0): the fields of each kind.
BOX_KEYS = ["box_x_from_m", "box_x_to_m", "box_y_from_m", "box_y_to_m", "box_z_from_m", "box_z_to_m"]


def item_when(kind: str, keys: list[str]) -> dict:
    return {k: {"field": "kind", "eq": kind} for k in keys}


VISIBLE_WHEN = {
    "propulsion": {**{k: {"field": "drive", "eq": "propeller"} for k in PROPELLER_KEYS},
                   **{k: {"field": "drive", "eq": "thruster"} for k in THRUSTER_KEYS if k != "thruster_file"},
                   "thruster_file": {"field": "thruster_data", "eq": "file"},
                   **{k: {"field": "method", "eq": "savitsky"} for k in PLANING_KEYS},**{k: {"field": "power_source", "eq": "fuel"} for k in FUEL_KEYS},
                   **{k: {"field": "power_source", "eq": "battery"} for k in BATTERY_KEYS + SIZING_KEYS}},
    "drawing-units": {**{k: EXTENTS_SET for k in ["hull", "forward", "up", "length_mm", "height_mm", "show_box"]},
                      **{k: {"field": "extents", "eq": "given"} for k in ["origin_x_mm", "origin_y_mm", "origin_z_mm"]}},
    "hull-setup": {"bilge_radius_m": {"field": "section", "eq": "round-bilge"},
                   "chine_height_m": {"field": "section", "in": ["single-chine", "double-chine"]}},
    "hydro-table": {"side": {"field": "draw_side", "eq": True}, "dwl_t": {"field": "draw_side", "eq": True},
                    **{k: {"field": "draft_basis", "eq": "length"} for k in ["first_mm", "last_mm"]},
                    **{k: {"field": "draft_basis", "eq": "percent"} for k in ["first_pct", "last_pct"]}},
    "loading-item": {**item_when("weight", ["group", "mass_t", "lcg_m", "tcg_m", "vcg_m"]),
                     **item_when("tank", ["density_t_m3"]),
                     **item_when("compartment", ["permeability", "cases"]),
                     **item_when("condition", ["items", "fills"]),
                     **item_when("windage", ["area_m2", "z_m"]),
                     **{k: {"field": "kind", "in": ["tank", "compartment"]} for k in BOX_KEYS},
                     "body": {"field": "kind", "in": ["weight", "tank", "compartment"]},
                     "battery": {"field": "kind", "in": ["weight", "compartment"]},
                     "weight_group": {"all": [{"field": "kind", "eq": "weight"}, {"field": "battery", "eq": False}]},
                     **{k: {"all": [{"field": "kind", "eq": "weight"}, {"field": "battery", "eq": True}]}
                        for k in ["chemistry", "energy_kwh"]}},
    "loading-report": {**{k: {"field": "booklet", "eq": True} for k in ["criteria", "booklet_damage", "name", "standards", "write_files"]},
                       "criteria_file": {"all": [{"field": "booklet", "eq": True}, {"field": "criteria", "eq": "file"}]}},
    "stab-gz": {"criteria_file": {"field": "criteria", "eq": "file"}},
    "bonjean": {"paper": {"field": "draw", "eq": True}, "table": {"field": "draw", "eq": True}},
    "cfd": {**{k: {"field": "step", "eq": "case"} for k in ["speeds", "iterations", "processors", "cells_per_length",
                                                           "hull_level", "layers", "full_width", "chord_mm",
                                                           "mesh_study", "write_files"]},
            "design_speed_kn": {"all": [{"field": "step", "eq": "case"}, {"field": "mesh_study", "eq": True}]},
            "draw_chart": {"field": "step", "eq": "import"}, "draw_table": {"field": "step", "eq": "import"}},
    "damage-stability": {**{k: {"field": "analysis", "eq": "floodable"} for k in ["displacement_t", "lcg_m", "kg_m"]},
                         **{k: {"field": "analysis", "eq": "damage"} for k in ["case", "heel_max_deg", "heel_step_deg", "flooding"]},
                         **{k: {"field": "analysis", "eq": "floodable"} for k in ["permeability", "centres", "margin_mm"]}},
    "baseline": {**{k: {"field": "action", "eq": "save"} for k in ["hull", "conditions", "criteria", "heel_max_deg",
                                                                  "heel_step_deg"]},
                 "criteria_file": {"all": [{"field": "action", "eq": "save"}, {"field": "criteria", "eq": "file"}]},
                 "name": {"field": "action", "in": ["save", "import", "export", "remove"]},
                 "data": {"field": "action", "eq": "import"}, "file": {"field": "action", "eq": "export"},
                 **{k: {"field": "action", "eq": "compare"} for k in ["baseline", "envelope_from", "cap_mm", "mass_pct",
                                                                      "draft_mm", "gmt_pct", "draw_table", "write_report"]}},
    "assembly": {**{k: {"field": "action", "eq": "role"} for k in ["component", "role", "mass_kg", "cg_mm"]},
                 **{k: {"field": "action", "eq": "weights"} for k in ["envelope_from", "cap_mm", "keep_envelope", "density",
                                                                       "afloat", "note", "draw_table", "save_items",
                                                                       "forward", "up"]}},
}
# Fields that are grey when they do not apply (`x-solidcraft-enabled-when`). They are still sent.
ENABLED_WHEN = {
    "planing": {"f_m": {"field": "simple", "eq": False}, "epsilon_deg": {"field": "simple", "eq": False}},
    "hull-loft": {"rail_prefix": {"field": "keel_rail", "eq": True}},
}


# Titles and units of shared fields ($defs): a unit goes in `unit`, not in the title.
DEF_FIXES = {
    "hs_custom": ("Custom stations from AP, with spaces between (blank: equal spaces)", None),
    "hs_wl_more": ("More waterline heights, with spaces between", None),
    "hs_bl_more": ("More buttock distances, with spaces between", None),
    "pr_sfc": ("Fuel use at the brake power (SFC)", "g/kWh"),
    "pr_aux": ("Other loads on the same fuel", "kW"),
    "pr_reserve": ("Fuel reserve", "%"),
    "pr_margin": ("Sea margin on the brake power for the range", "%"),
    "pl_lcg": ("LCG from AP (no hull: from the transom; when no loading condition)", "m"),
    "pl_vcg": ("VCG above the keel (0: the KG of the condition, or the simple case)", "m"),
    "pl_f": ("Thrust line below G (general case)", "m"),
    "pl_eps": ("Thrust line angle to the keel (general case)", "°"),
    "pl_beta": ("Deadrise (0: measure at the LCG)", "°"),
    "pl_first": ("First speed", "kn"),
    "pl_last": ("Last speed", "kn"),
    "cf_design": ("Design speed for the mesh study (0: the middle speed)", "kn"),
    "ls_bulkheads": ("Bulkheads from AP, with spaces between (blank: none)", None),
    "ls_inner_decks": ("Inner decks above the baseline, with spaces between (blank: none)", None),
    "ga_sections": ("Sections from AP, with spaces between (blank: one at the middle; none: no sections)", None),
    "as_mass": ("Mass of a mass item (one placement)", "kg"),
    "as_cap": ("Top of an open deck above the baseline (empty: closed deck)", None),
    "lcg": ("LCG from AP (blank: upright LCB; when no loading condition)", None),
    "tcg": ("TCG, + to port (when no loading condition)", None),
    "fsm": ("Free surface moment (when no loading condition)", None),
    "cmp_draft": ("Flag: draft change above this (no reference)", None),
    "pr_max_power": ("Installed brake power of all engines or motors (blank: no check)", "kW"),
}

# The fields of Drawing units that set the design units and the remembered inputs.
DRAWING_UNITS_DESCRIPTION = (
    "The units of the numbers on the Shipshape drawings, the default units of the numbers in m, t, m² and kW in "
    "the entry dialogs, and (if you select it) the design units of SolidCraft. Also the analysis extents: where "
    "AP, the centreplane and the baseline are, with a construction box that shows them. The design keeps them. "
    "Notes stay in SI (lengths in m; forces and powers follow Forces and powers).")
# The unit fields of Drawing units ($defs).
UNITS_DEFS = {
    "units_length": {
        "type": "string", "title": "Lengths, heights and centres", "default": "m",
        "oneOf": [{"const": "m", "title": "m"}, {"const": "cm", "title": "cm (small craft: USV, ROV, models)"},
                  {"const": "ft", "title": "ft (TPI and MCT per inch)"}]},
    "units_power": {
        "type": "string", "title": "Forces and powers", "default": "auto",
        "description": "Resistance, propulsion, planing and CFD tables, charts and notes.",
        "oneOf": [{"const": "auto", "title": "kN and kW (N and W for a small craft)"},
                  {"const": "kW", "title": "kN and kW"}, {"const": "W", "title": "N and W"}]},
}
DRAWING_UNITS_FIELDS = {
    "power": {"$ref": "#/$defs/units_power"},
    "extents": {"$ref": "#/$defs/ext_origin_from"},
    "hull": {"$ref": "#/$defs/hull"},
    "forward": {"$ref": "#/$defs/forward"},
    "up": {"$ref": "#/$defs/up"},
    "origin_x_mm": {"$ref": "#/$defs/origin_x"},
    "origin_y_mm": {"$ref": "#/$defs/origin_y"},
    "origin_z_mm": {"$ref": "#/$defs/origin_z"},
    "length_mm": {"$ref": "#/$defs/ext_length"},
    "height_mm": {"$ref": "#/$defs/ext_height"},
    "show_box": {"$ref": "#/$defs/show_box"},
    "design_units": {
        "type": "string", "title": "Design units (SolidCraft lengths in the model and in dialogs)", "default": "lengths",
        "description": "Sets the design's length units too, so that the model, the SolidCraft dialogs and the mm "
                       "fields of the Shipshape dialogs use the same unit.",
        "oneOf": [{"const": "lengths", "title": "Same as Lengths (m, cm or ft)"}, {"const": "mm", "title": "mm"},
                  {"const": "cm", "title": "cm"}, {"const": "m", "title": "m"}, {"const": "in", "title": "in"},
                  {"const": "ft", "title": "ft"}, {"const": "keep", "title": "Do not change"}]},
    "remember_inputs": {
        "type": "boolean", "title": "Dialogs remember the inputs of the last run of each analysis (in this design)",
        "default": True,
        "description": "The next dialog of the analysis opens with the values of its last run. Scripts and agents "
                       "that leave out an input also get the value of the last run."},
}
# Commands that the dialog functions need (runtime.commands).
COMMANDS = ["document.units"]


def fix_content(m: dict) -> None:
    """The content changes of the dialog sweep, so that `apply` also works on a plugin.json that
    another branch changed (take that file in a merge, then run `apply`)."""
    for name, (title, unit) in DEF_FIXES.items():
        q = m["$defs"].get(name)
        if q is None:
            continue
        q["title"] = title
        if unit:
            items = [(k, v) for k, v in q.items() if k != "unit"]
            q.clear()
            for k, v in items:
                q[k] = v
                if k == "title":
                    q["unit"] = unit
    for name, q in UNITS_DEFS.items():
        m["$defs"][name] = json.loads(json.dumps(q))
    schemas = list(m["$defs"].values()) + [p for e in m["runtime"]["entries"] for p in e["input_schema"]["properties"].values()]
    for q in schemas:
        if q.get("unit") == "deg":
            q["unit"] = "°"
    for e in m["runtime"]["entries"]:
        if e["name"] == "drawing-units":
            e["input_schema"]["description"] = DRAWING_UNITS_DESCRIPTION
            for k, v in DRAWING_UNITS_FIELDS.items():
                e["input_schema"]["properties"][k] = json.loads(json.dumps(v))
    cmds = m["runtime"]["commands"]
    for c in COMMANDS:
        if c not in cmds:
            cmds.append(c)
    cmds.sort()


def resolved(manifest: dict, prop: dict) -> dict:
    """A property with its `$ref` filled in (the keys beside the `$ref` win)."""
    if "$ref" not in prop:
        return prop
    out = dict(manifest["$defs"][prop["$ref"].split("/")[-1]])
    out.update({k: v for k, v in prop.items() if k != "$ref"})
    return out


def unit_field_def(name: str) -> dict:
    spec = UNIT_FIELDS[name]
    return {"type": "string", "title": spec["title"], "default": spec["base"],
            "description": "The unit of the numbers that show it. The default comes from the entry Drawing units.",
            "oneOf": [{"const": c, "title": t} for c, t in spec["consts"]]}


def order(entry: str, props: dict) -> list[tuple[str, str]]:
    """The fields in their new order, each with the heading of its section."""
    sections = [(h, list(keys)) for h, keys in LAYOUT.get(entry, [])]
    named = {k for _, keys in sections for k in keys}
    # The standard tail sections, for the fields that LAYOUT does not put in a section.
    if not any(h == RESULTS for h, _ in sections):
        sections.append((RESULTS, [k for k in RESULT_KEYS if k in props and k not in named]))
    sections.append((AXES[0], [k for k in AXES[1] if k in props and k not in named]))
    sections.append((UNITS, [k for k in UNIT_FIELDS if k in props]))
    placed = [(h, k) for h, keys in sections for k in keys if k in props]
    keys = [k for _, k in placed]
    # A field that no section names goes after the field before it in the old order.
    previous = None
    for k in props:
        if k not in keys:
            at = keys.index(previous) + 1 if previous in keys else len(keys)
            heading = placed[at - 1][0] if at else (sections[0][0] if sections else "")
            keys.insert(at, k)
            placed.insert(at, (heading, k))
        previous = k
    return placed


def layout(manifest: dict) -> tuple[dict, dict]:
    """The manifest with the layout, and the unit table."""
    m = json.loads(json.dumps(manifest))
    fix_content(m)
    for name in UNIT_FIELDS:
        m["$defs"][name] = unit_field_def(name)
    if "dialog@0.1" not in m["capabilities"]:
        m["capabilities"].append("dialog@0.1")
    table = {}
    for e in m["runtime"]["entries"]:
        schema = e["input_schema"]
        props = schema["properties"]
        name = e["name"]
        # Remove what an earlier `apply` wrote, so that `apply` can run again.
        for k in list(props):
            if k in UNIT_FIELDS:
                del props[k]
        for p in props.values():
            for key in ("x-solidcraft-section", "x-solidcraft-unit-from", "x-solidcraft-visible-when",
                        "x-solidcraft-enabled-when"):
                p.pop(key, None)
        # Units: a number in m, t or m² follows the unit choice of its kind.
        uses: dict[str, list[str]] = {}
        for k, p in props.items():
            q = resolved(m, p)
            unit = UNIT_OF.get(q.get("unit"))
            if q.get("type") == "number" and unit:
                if q.get("default") not in (None, 0):
                    raise SystemExit(f"{name}.{k}: a field that follows a unit choice must have no default or 0")
                p["x-solidcraft-unit-from"] = unit
                uses.setdefault(unit, []).append(k)
            elif q.get("type") == "string" and k in LISTS:
                uses.setdefault("length_unit", []).append(k)
        lists = [k for k in uses.get("length_unit", []) if k in LISTS]
        numbers = {u: [k for k in ks if k not in LISTS] for u, ks in uses.items()}
        if any(numbers.values()) or lists:
            for u in UNIT_FIELDS:
                if u in uses:
                    props[u] = {"$ref": f"#/$defs/{u}"}
            table[name] = {}
            e["dialog_hook"] = True
        elif name in HOOK_ONLY or name in remembered_entries():
            e["dialog_hook"] = True
        else:
            e.pop("dialog_hook", None)
        # A length in mm or in % of the analysis extents (src/extents.rs).
        if "size_basis" in props:
            for k in PCT_PAIRS:
                if k in props:
                    props[k]["x-solidcraft-visible-when"] = {"field": "size_basis", "eq": "length"}
                    props[PCT_PAIRS[k]]["x-solidcraft-visible-when"] = {"field": "size_basis", "eq": "percent"}
        # The origin point shows only when it is given here (src/extents.rs). Hull setup has
        # no choice: its origin is always the one of the form.
        if "origin_from" in props:
            for k in ("origin_x_mm", "origin_y_mm", "origin_z_mm"):
                props[k]["x-solidcraft-visible-when"] = {"field": "origin_from", "eq": "given"}
        for k, cond in VISIBLE_WHEN.get(name, {}).items():
            props[k]["x-solidcraft-visible-when"] = cond
        for k, cond in ENABLED_WHEN.get(name, {}).items():
            props[k]["x-solidcraft-enabled-when"] = cond
        new = {}
        last = None
        for heading, k in order(name, props):
            p = props[k]
            if heading != last:
                p["x-solidcraft-section"] = heading
                last = heading
            new[k] = p
        schema["properties"] = new
        if name in table:
            table[name] = {
                "numbers": {u: [k for k in new if k in ks] for u in UNIT_FIELDS if (ks := numbers.get(u))},
                "lists": [k for k in new if k in lists]}
        schema["x-solidcraft-field-order"] = "declared"
        schema["x-solidcraft-sections"] = "collapsible"
    return m, table


def text(v) -> str:
    return json.dumps(v, indent=2, ensure_ascii=False) + "\n"


def manifest_text(m: dict) -> str:
    """plugin.json with one line for each shared field ($defs) and each dialog field, and for each
    list of strings. SolidCraft refuses a plugin.json larger than 128 KiB, and with 2 spaces for
    each level it was near that. One line for each field also keeps the diffs small."""

    def compact(v) -> str:
        return json.dumps(v, ensure_ascii=False, separators=(", ", ": "))

    def out(v, path: tuple, level: int) -> str:
        pad, inner = "  " * level, "  " * (level + 1)
        one_line = (len(path) >= 2 and path[-2] in ("$defs", "properties")) or (
            isinstance(v, list) and all(isinstance(x, str) for x in v))
        if one_line or not isinstance(v, (dict, list)) or not v:
            return compact(v)
        if isinstance(v, dict):
            items = [f"{inner}{json.dumps(k, ensure_ascii=False)}: {out(x, path + (k,), level + 1)}" for k, x in v.items()]
            return "{\n" + ",\n".join(items) + "\n" + pad + "}"
        items = [f"{inner}{out(x, path + (i,), level + 1)}" for i, x in enumerate(v)]
        return "[\n" + ",\n".join(items) + "\n" + pad + "]"

    return out(m, (), 0) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] not in ("apply", "check"):
        print(__doc__)
        return 2
    manifest = json.loads(MANIFEST.read_text())
    new, table = layout(manifest)
    want = {MANIFEST: manifest_text(new), TABLE: text(table)}
    if argv[1] == "apply":
        for path, t in want.items():
            path.write_text(t)
        print(f"wrote {MANIFEST.relative_to(HERE.parent)} ({len(want[MANIFEST]) // 1024} KiB) and {TABLE.relative_to(HERE.parent)}")
        return 0
    bad = [p for p, t in want.items() if not p.exists() or p.read_text() != t]
    for p in bad:
        print(f"{p.relative_to(HERE.parent)} is not as `python3 plugin/dialogs.py apply` writes it")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
