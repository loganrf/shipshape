//! The analysis extents: where AP, the centreplane and the baseline are, and the box that
//! percent inputs refer to (v0.5.2).
//!
//! Each entry takes the origin of the ship frame from `origin_from`:
//!
//! - `design` (the default): the extents that the entry `analysis-extents` saved in the design;
//!   else the frame that `hull-setup` saved; else the model's extents.
//! - `model`: the model's extents. AP is the aft end of the hull's bounding box, the baseline
//!   is its lowest point (the keel) and the centreplane is the middle of its beam.
//! - `given`: the point `origin_x_mm`, `origin_y_mm`, `origin_z_mm` of the form. A run that
//!   gives an origin and no `origin_from` (a script, an older baseline) is `given`.
//!
//! The box goes from AP to FP (the saved length, else the bow end of the hull), from the
//! baseline to the top (the saved height, else the top of the hull), and across the full beam.
//! A percent of the height, length or half-breadth is a percent of this box: with the model's
//! extents, 0 % of the height is the keel and 100 % is the top of the hull.
//!
//! The code is in marinekit (`marinekit_host::extents`, Shipshape 0.8.0). This module keeps the
//! Shipshape names of the box and the Shipshape sources of a saved origin.

use serde_json::Value;

use crate::frame::{Frame, V3};
use crate::host::Body;
use crate::{PluginError, loading};

pub use marinekit_host::extents::{Box3, BoxNames, Saved, box_of, extent, lengths, model_origin, origin_from, saved};

/// The name start of the construction sketches of the extents box, and their timeline folder.
pub const SKETCH_PREFIX: &str = "SS_Extents_";
pub const FOLDER: &str = "Shipshape extents";
const NAMES: BoxNames = BoxNames { sketch_prefix: SKETCH_PREFIX, folder: FOLDER };

/// The ship frame and the analysis box for the axes `fwd` and `up` and the hull `whole`. With
/// `origin_from` `design`: the extents of `analysis-extents`, else the frame of `hull-setup`.
pub fn resolve(p: &Value, fwd: V3, up: V3, whole: &[Body]) -> Result<(Frame, Box3), PluginError> {
    marinekit_host::extents::resolve(p, fwd, up, whole, || {
        let doc = loading::load()?;
        Ok((saved(&doc), crate::hull::stored_frame(&doc).map(|f| f.origin)))
    })
}

/// Takes out the construction sketches of an earlier extents box.
pub fn remove_box() -> Result<usize, PluginError> {
    marinekit_host::extents::remove_box(NAMES)
}

/// Draws the box as construction lines in the timeline folder `FOLDER`.
pub fn draw_box(fr: &Frame, b: &Box3) -> Result<Vec<String>, PluginError> {
    marinekit_host::extents::draw_box(fr, b, NAMES)
}
