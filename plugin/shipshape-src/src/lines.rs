//! The lines plan (spec EX-01 to EX-04): stations, waterlines and buttocks of the hull as
//! polylines, a DXF writer with layers, and the table of offsets.
//!
//! The curves come from triangle meshes (`model.mesh`). The plugin first cuts the hull at each
//! station, so that each part has its own triangle budget and each station section is the
//! outline of a cut face, exactly on the station plane.

use std::collections::HashMap;

use crate::PluginError;
use crate::frame::V3;
use crate::host;
use crate::hydro::Hull;
use crate::mesh::{self, Mesh};

/// A point is on a plane when it is nearer than this (mm).
const ON: f64 = 1e-4;

pub type Poly = Vec<V3>;

/// The parts of the hull between the station cuts, as meshes in the ship frame (mm).
pub struct Parts {
    pub meshes: Vec<Mesh>,
    /// x of each station cut (mm).
    pub cuts: Vec<f64>,
    /// The largest chord tolerance used (mm).
    pub chord: f64,
    pub triangles: usize,
    pub lo: V3,
    pub hi: V3,
}

/// Cuts the hull at each station x (mm, ship frame) that is inside it, and meshes each part.
/// The cuts are undone at the end.
pub fn parts(hull: &Hull, stations: &[f64], chord: f64, mut progress: impl FnMut(f64)) -> Result<Parts, PluginError> {
    let fr = hull.frame;
    let cp0 = host::checkpoint()?;
    let mut pieces = host::measure(&hull.bodies)?;
    let mut cuts = Vec::new();
    for (i, &x) in stations.iter().enumerate() {
        let mut next = Vec::new();
        let mut cut = false;
        for b in pieces {
            let e = fr.extent(b.lo, b.hi, 0);
            if e.0 + 1.0 < x && x < e.1 - 1.0 {
                let names = host::split(&b.name, fr.to_model([x, 0.0, 0.0]), fr.fwd)?;
                next.extend(host::measure(&names)?);
                cut = true;
            } else {
                next.push(b);
            }
        }
        pieces = next;
        if cut {
            cuts.push(x);
        }
        progress(0.4 * (i + 1) as f64 / stations.len() as f64);
    }
    let mut out = Parts { meshes: Vec::new(), cuts, chord: 0.0, triangles: 0, lo: [f64::INFINITY; 3], hi: [f64::NEG_INFINITY; 3] };
    let n = pieces.len();
    for (i, b) in pieces.iter().enumerate() {
        let d = [b.hi[0] - b.lo[0], b.hi[1] - b.lo[1], b.hi[2] - b.lo[2]];
        let size = (d[0] * d[0] + d[1] * d[1] + d[2] * d[2]).sqrt();
        let (m, t) = mesh::fit(&b.name, chord, size)?;
        let m = m.to_ship(&fr, 1.0);
        let (lo, hi) = m.bounds();
        for k in 0..3 {
            out.lo[k] = out.lo[k].min(lo[k]);
            out.hi[k] = out.hi[k].max(hi[k]);
        }
        out.chord = out.chord.max(t);
        out.triangles += m.t.len();
        out.meshes.push(m);
        progress(0.4 + 0.5 * (i + 1) as f64 / n as f64);
    }
    host::restore(&cp0, false)?;
    Ok(out)
}

/// Joins segments into polylines. Each segment end has a key; ends with the same key are one point.
fn chain<K: std::hash::Hash + Eq + Copy>(segs: &[((K, V3), (K, V3))]) -> Vec<Poly> {
    let mut at: HashMap<K, Vec<usize>> = HashMap::new();
    for (i, s) in segs.iter().enumerate() {
        at.entry(s.0.0).or_default().push(i);
        at.entry(s.1.0).or_default().push(i);
    }
    let mut used = vec![false; segs.len()];
    let mut out = Vec::new();
    // Start at open ends first, so that an open curve is one polyline.
    let mut order: Vec<usize> = (0..segs.len()).collect();
    order.sort_by_key(|&i| (at[&segs[i].0.0].len() != 1 && at[&segs[i].1.0].len() != 1) as u8);
    for start in order {
        if used[start] {
            continue;
        }
        used[start] = true;
        let s = &segs[start];
        let (mut a, mut b) = (s.0, s.1);
        if at[&b.0].len() == 1 && at[&a.0].len() != 1 {
            std::mem::swap(&mut a, &mut b);
        }
        let mut poly = vec![a.1, b.1];
        let mut end = b.0;
        loop {
            let Some(&next) = at[&end].iter().find(|&&j| !used[j]) else { break };
            used[next] = true;
            let n = &segs[next];
            let far = if n.0.0 == end { n.1 } else { n.0 };
            poly.push(far.1);
            end = far.0;
        }
        out.push(poly);
    }
    out
}

impl Parts {
    /// True for a triangle that lies on a station cut: a face inside the hull.
    fn inside_face(&self, m: &Mesh, t: &[u32; 3]) -> bool {
        self.cuts.iter().any(|&c| t.iter().all(|&i| (m.p[i as usize][0] - c).abs() < ON))
    }

    /// The curves where the plane `axis = value` (ship frame, mm) cuts the hull surface.
    pub fn slice(&self, axis: usize, value: f64) -> Vec<Poly> {
        let mut out = Vec::new();
        for m in &self.meshes {
            let mut segs: Vec<(((u32, u32), V3), ((u32, u32), V3))> = Vec::new();
            for t in &m.t {
                if axis != 0 && self.inside_face(m, t) {
                    continue;
                }
                // A point on the plane counts as above it, so that each triangle has 0 or 2 crossings.
                let d: Vec<f64> = t.iter().map(|&i| m.p[i as usize][axis] - value).collect();
                let up: Vec<bool> = d.iter().map(|&v| v >= 0.0).collect();
                if up[0] == up[1] && up[1] == up[2] {
                    continue;
                }
                let mut ends = Vec::with_capacity(2);
                for k in 0..3 {
                    let (i, j) = (k, (k + 1) % 3);
                    if up[i] != up[j] {
                        let (a, b) = (m.p[t[i] as usize], m.p[t[j] as usize]);
                        let f = d[i] / (d[i] - d[j]);
                        let mut q = [a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1]), a[2] + f * (b[2] - a[2])];
                        q[axis] = value;
                        ends.push(((t[i].min(t[j]), t[i].max(t[j])), q));
                    }
                }
                if ends.len() == 2 {
                    segs.push((ends[0], ends[1]));
                }
            }
            out.extend(chain(&segs));
        }
        out
    }

    /// The outline of the hull's flat faces on the plane x = `value`: a station section at a
    /// cut, or a flat transom.
    pub fn section(&self, value: f64) -> Vec<Poly> {
        // Each cut face is in two parts: take the parts that end at the plane, else those that start there.
        for end in [true, false] {
            let mut out = Vec::new();
            for m in &self.meshes {
                let (lo, hi) = m.bounds();
                if ((if end { hi[0] } else { lo[0] }) - value).abs() > ON {
                    continue;
                }
                let mut count: HashMap<(u32, u32), i32> = HashMap::new();
                for t in &m.t {
                    if t.iter().all(|&i| (m.p[i as usize][0] - value).abs() < ON) {
                        for k in 0..3 {
                            let (a, b) = (t[k], t[(k + 1) % 3]);
                            *count.entry((a.min(b), a.max(b))).or_insert(0) += 1;
                        }
                    }
                }
                let segs: Vec<((u32, V3), (u32, V3))> = count.iter().filter(|(_, n)| **n == 1)
                    .map(|(&(a, b), _)| ((a, m.p[a as usize]), (b, m.p[b as usize]))).collect();
                out.extend(chain(&segs));
            }
            if !out.is_empty() {
                return out;
            }
        }
        // No flat face there: an end of the hull that is a point or an edge, or a station that
        // is not at a cut.
        if value <= self.lo[0] + 1.0 || value >= self.hi[0] - 1.0 {
            return Vec::new();
        }
        self.slice(0, value)
    }
}

/// The parts of the polylines where `sign * p[axis] >= 0`.
pub fn clip(polys: &[Poly], axis: usize, sign: f64) -> Vec<Poly> {
    let mut out = Vec::new();
    for poly in polys {
        let mut cur: Poly = Vec::new();
        for w in poly.windows(2) {
            let (a, b) = (w[0], w[1]);
            let (da, db) = (sign * a[axis], sign * b[axis]);
            let (ia, ib) = (da >= -ON, db >= -ON);
            let cross = || { let f = da / (da - db); [a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1]), a[2] + f * (b[2] - a[2])] };
            match (ia, ib) {
                (true, true) => {
                    if cur.is_empty() {
                        cur.push(a);
                    }
                    cur.push(b);
                }
                (true, false) => {
                    if cur.is_empty() {
                        cur.push(a);
                    }
                    cur.push(cross());
                    out.push(std::mem::take(&mut cur));
                }
                (false, true) => {
                    cur = vec![cross(), b];
                }
                (false, false) => {}
            }
        }
        if cur.len() > 1 {
            out.push(cur);
        }
    }
    out
}

/// Where the polylines cross `p[axis] = value`: the other coordinate `other` of each crossing.
pub fn crossings(polys: &[Poly], axis: usize, value: f64, other: usize) -> Vec<f64> {
    let mut out = Vec::new();
    for poly in polys {
        for w in poly.windows(2) {
            let (da, db) = (w[0][axis] - value, w[1][axis] - value);
            if (da >= 0.0) != (db >= 0.0) {
                let f = da / (da - db);
                out.push(w[0][other] + f * (w[1][other] - w[0][other]));
            }
        }
    }
    out
}

// -- plan ---------------------------------------------------------------------------------------

/// One piece of a plan, with its layer.
pub enum Prim {
    Line(String, [f64; 2], [f64; 2]),
    Poly(String, Vec<[f64; 2]>),
    /// At the lower left corner of the text, with the text height.
    Text(String, [f64; 2], f64, String),
}

/// A plan in mm at 1:1: the pieces of the lines plan, for a DXF file or for a drawing sheet.
#[derive(Default)]
pub struct Plan {
    pub prims: Vec<Prim>,
}

impl Plan {
    pub fn line(&mut self, layer: &str, a: [f64; 2], b: [f64; 2]) {
        self.prims.push(Prim::Line(layer.into(), a, b));
    }

    pub fn poly(&mut self, layer: &str, pts: &[[f64; 2]]) {
        if pts.len() >= 2 {
            self.prims.push(Prim::Poly(layer.into(), pts.to_vec()));
        }
    }

    pub fn text(&mut self, layer: &str, at: [f64; 2], height: f64, text: &str) {
        self.prims.push(Prim::Text(layer.into(), at, height, text.into()));
    }

    /// The DXF text and the number of entities.
    pub fn dxf(&self, layers: &[(&str, u8)]) -> (String, usize) {
        let mut d = Dxf::new(layers);
        for p in &self.prims {
            match p {
                Prim::Line(l, a, b) => d.line(l, *a, *b),
                Prim::Poly(l, pts) => d.poly(l, pts),
                Prim::Text(l, at, h, t) => d.text(l, *at, *h, t),
            }
        }
        let n = d.entities;
        (d.finish(), n)
    }

    /// The corners of the box of all pieces. A text is 0.7 of its height wide for each character.
    pub fn bounds(&self) -> ([f64; 2], [f64; 2]) {
        let (mut lo, mut hi) = ([f64::INFINITY; 2], [f64::NEG_INFINITY; 2]);
        let mut add = |q: [f64; 2]| {
            for k in 0..2 {
                lo[k] = lo[k].min(q[k]);
                hi[k] = hi[k].max(q[k]);
            }
        };
        for p in &self.prims {
            match p {
                Prim::Line(_, a, b) => { add(*a); add(*b); }
                Prim::Poly(_, pts) => pts.iter().for_each(|q| add(*q)),
                Prim::Text(_, at, h, t) => { add(*at); add([at[0] + 0.7 * h * t.chars().count() as f64, at[1] + h]); }
            }
        }
        (lo, hi)
    }
}

// -- DXF ---------------------------------------------------------------------------------------

/// A DXF file (R12, ASCII) in mm, with named layers.
pub struct Dxf {
    layers: Vec<(String, u8)>,
    body: String,
    pub entities: usize,
}

impl Dxf {
    /// `layers`: (name, AutoCAD colour index).
    pub fn new(layers: &[(&str, u8)]) -> Dxf {
        Dxf { layers: layers.iter().map(|(n, c)| (n.to_string(), *c)).collect(), body: String::new(), entities: 0 }
    }

    pub fn line(&mut self, layer: &str, a: [f64; 2], b: [f64; 2]) {
        self.body.push_str(&format!("0\nLINE\n8\n{layer}\n10\n{:.4}\n20\n{:.4}\n30\n0.0\n11\n{:.4}\n21\n{:.4}\n31\n0.0\n", a[0], a[1], b[0], b[1]));
        self.entities += 1;
    }

    pub fn poly(&mut self, layer: &str, pts: &[[f64; 2]]) {
        if pts.len() < 2 {
            return;
        }
        let closed = pts.len() > 2 && (pts[0][0] - pts[pts.len() - 1][0]).abs() < ON && (pts[0][1] - pts[pts.len() - 1][1]).abs() < ON;
        let n = if closed { pts.len() - 1 } else { pts.len() };
        self.body.push_str(&format!("0\nPOLYLINE\n8\n{layer}\n66\n1\n70\n{}\n", closed as u8));
        for p in &pts[..n] {
            self.body.push_str(&format!("0\nVERTEX\n8\n{layer}\n10\n{:.4}\n20\n{:.4}\n30\n0.0\n", p[0], p[1]));
        }
        self.body.push_str(&format!("0\nSEQEND\n8\n{layer}\n"));
        self.entities += 1;
    }

    pub fn text(&mut self, layer: &str, at: [f64; 2], height: f64, text: &str) {
        self.body.push_str(&format!("0\nTEXT\n8\n{layer}\n10\n{:.4}\n20\n{:.4}\n30\n0.0\n40\n{:.4}\n1\n{text}\n", at[0], at[1], height));
        self.entities += 1;
    }

    pub fn finish(self) -> String {
        let mut s = String::from("999\nShipshape plugin. Units: mm, scale 1:1.\n0\nSECTION\n2\nHEADER\n9\n$ACADVER\n1\nAC1009\n0\nENDSEC\n");
        s.push_str("0\nSECTION\n2\nTABLES\n0\nTABLE\n2\nLTYPE\n70\n1\n0\nLTYPE\n2\nCONTINUOUS\n70\n0\n3\nSolid line\n72\n65\n73\n0\n40\n0.0\n0\nENDTAB\n");
        s.push_str(&format!("0\nTABLE\n2\nLAYER\n70\n{}\n", self.layers.len()));
        for (name, colour) in &self.layers {
            s.push_str(&format!("0\nLAYER\n2\n{name}\n70\n0\n62\n{colour}\n6\nCONTINUOUS\n"));
        }
        s.push_str("0\nENDTAB\n0\nENDSEC\n0\nSECTION\n2\nENTITIES\n");
        s.push_str(&self.body);
        s.push_str("0\nENDSEC\n0\nEOF\n");
        s
    }
}
