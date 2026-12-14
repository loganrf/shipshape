//! Analysis of an assembly (phase 6, step A2): a port of `shipshape.assembly`.
//!
//! The role of a component is its property `shipshape.role` (or its parent's). The hull is the
//! `envelope` and `appendage` bodies. The lightship is a weight line for each body with mass
//! (`weight` and `appendage` bodies at their material's density, `mass-item` components at
//! `shipshape.mass_kg`), grouped by top-level sub-assembly. `make_envelope` makes a closed
//! envelope from plates and frames with two boolean cuts (AS-11).

use std::collections::BTreeMap;

use serde_json::{Map, Value, json};

use crate::PluginError;
use crate::frame::{Frame, V3};
use crate::host::{call, num, v3};
use crate::invalid;

pub const ROLE_KEY: &str = "shipshape.role";
pub const MASS_KEY: &str = "shipshape.mass_kg";
pub const CG_KEY: &str = "shipshape.cg_mm";
pub const ROLES: [&str; 8] = ["envelope", "weight", "mass-item", "appendage", "tank", "opening", "windage", "ignore"];
/// The names of the assembly's weight items in the loading data start with this.
pub const PREFIX: &str = "Assembly: ";
pub const CONDITION: &str = "Lightship (assembly)";
const DEFAULT_MATERIAL: &str = "Default";

pub struct Part {
    pub id: i64,
    pub name: String,
    pub parent: Option<i64>,
    pub bodies: Vec<String>,
    pub occurrences: Vec<Value>,
    pub role: Vec<String>,
    pub mass_kg: Option<f64>,
    pub cg_mm: Option<V3>,
}

pub struct BodyRef {
    pub name: String,
    pub component: i64,
    pub placement: String,
    pub group: String,
    pub roles: Vec<String>,
    pub closed: bool,
}

pub struct Assembly {
    pub parts: BTreeMap<i64, Part>,
    pub bodies: Vec<BodyRef>,
    /// name, group, source, material, mass (t), lcg, tcg, vcg (m)
    pub lines: Vec<Value>,
    pub warnings: Vec<String>,
}

fn roles(text: &str, at: &str) -> Result<Vec<String>, PluginError> {
    let out: Vec<String> = text.split(',').map(|r| r.trim().to_ascii_lowercase()).filter(|r| !r.is_empty()).collect();
    if let Some(bad) = out.iter().find(|r| !ROLES.contains(&r.as_str())) {
        return Err(PluginError::Trap(format!("{at}: unknown role {bad}; the roles are {}", ROLES.join(", "))));
    }
    Ok(out)
}

fn text_of(v: &Value) -> Option<String> {
    match v {
        Value::String(s) if !s.trim().is_empty() => Some(s.trim().to_string()),
        Value::Number(n) => Some(n.to_string()),
        _ => None,
    }
}

/// The components with their roles and mass properties (AS-01, AS-02).
pub fn read_parts() -> Result<BTreeMap<i64, Part>, PluginError> {
    let lst = call("component.list", json!({"compact": true, "bodies": true}))?;
    let mut parts = BTreeMap::new();
    for c in lst["components"].as_array().into_iter().flatten() {
        let id = c["id"].as_i64().unwrap_or(0);
        let md = call("component.metadata", json!({"component": id}))?;
        let props = &md["properties"];
        let name = c["name"].as_str().unwrap_or_default().to_string();
        let at = format!("component {name}");
        let role = match text_of(&props[ROLE_KEY]) { Some(t) => roles(&t, &at)?, None => vec![] };
        let mass_kg = match text_of(&props[MASS_KEY]) {
            Some(t) => Some(t.parse::<f64>().map_err(|_| PluginError::Trap(format!("{at}, {MASS_KEY}: {t:?} is not a number")))?),
            None => None,
        };
        let cg_mm = match text_of(&props[CG_KEY]) {
            Some(t) => {
                let v: Vec<f64> = t.split(',').filter_map(|s| s.trim().parse().ok()).collect();
                if v.len() != 3 {
                    return Err(PluginError::Trap(format!("{at}, {CG_KEY}: give x,y,z in mm, not {t:?}")));
                }
                Some([v[0], v[1], v[2]])
            }
            None => None,
        };
        parts.insert(id, Part {
            id, name, parent: c["parent"].as_i64(),
            bodies: c["bodies"].as_array().into_iter().flatten().filter_map(|b| b.as_str().map(str::to_string)).collect(),
            occurrences: c["occurrences"].as_array().cloned().unwrap_or_default(),
            role, mass_kg, cg_mm,
        });
    }
    Ok(parts)
}

fn root(parts: &BTreeMap<i64, Part>) -> i64 {
    parts.values().find(|p| p.parent.is_none()).map(|p| p.id).unwrap_or(0)
}

/// The role of a component (its own, else its parent's), and the component that sets it.
fn effective(parts: &BTreeMap<i64, Part>, mut cid: i64) -> (Vec<String>, Option<i64>) {
    for _ in 0..256 {
        let Some(p) = parts.get(&cid) else { break };
        if !p.role.is_empty() {
            return (p.role.clone(), Some(cid));
        }
        match p.parent { Some(q) => cid = q, None => break }
    }
    (vec![], None)
}

fn top(parts: &BTreeMap<i64, Part>, mut cid: i64) -> String {
    let r = root(parts);
    if cid == r {
        return parts[&r].name.clone();
    }
    for _ in 0..256 {
        match parts[&cid].parent {
            Some(q) if q != r => cid = q,
            _ => break,
        }
    }
    parts[&cid].name.clone()
}

type M4 = [[f64; 4]; 4];

fn eye() -> M4 {
    let mut m = [[0.0; 4]; 4];
    for (i, row) in m.iter_mut().enumerate() {
        row[i] = 1.0;
    }
    m
}

fn mul(a: &M4, b: &M4) -> M4 {
    let mut m = [[0.0; 4]; 4];
    for i in 0..4 {
        for j in 0..4 {
            m[i][j] = (0..4).map(|k| a[i][k] * b[k][j]).sum();
        }
    }
    m
}

/// An occurrence's transform: column-major in the reply.
fn transform(occ: &Value) -> M4 {
    let Some(t) = occ["transform"].as_array() else { return eye() };
    let mut m = eye();
    for (c, col) in t.iter().enumerate().take(4) {
        for r in 0..4 {
            m[r][c] = num(&col[r]);
        }
    }
    m
}

fn placement_matrix(parts: &BTreeMap<i64, Part>, cid: i64, path: &str) -> M4 {
    let mut m = eye();
    if !path.is_empty() {
        for seg in path.split('/') {
            if let Some(o) = parts.values().flat_map(|p| p.occurrences.iter()).find(|o| o["name"] == seg) {
                m = mul(&m, &transform(o));
            }
        }
        return m;
    }
    let r = root(parts);
    let mut chain = Vec::new();
    let mut c = cid;
    for _ in 0..256 {
        if c == r {
            break;
        }
        let Some(o) = parts[&c].occurrences.first() else { break };
        chain.push(o.clone());
        c = o["parent"].as_i64().unwrap_or(r);
    }
    for o in chain.iter().rev() {
        m = mul(&m, &transform(o));
    }
    m
}

fn apply(m: &M4, p: V3) -> V3 {
    let mut out = [0.0; 3];
    for (i, o) in out.iter_mut().enumerate() {
        *o = m[i][0] * p[0] + m[i][1] * p[1] + m[i][2] * p[2] + m[i][3];
    }
    out
}

/// "Battery (Electronics:2/Sensors:1)" → ("Electronics:2/Sensors:1"), when each part names an occurrence.
fn suffix(name: &str, occ: &BTreeMap<String, i64>) -> Option<String> {
    let name = name.strip_suffix(')')?;
    let i = name.rfind(" (")?;
    let path = &name[i + 2..];
    path.split('/').all(|s| occ.contains_key(s)).then(|| path.to_string())
}

/// Read the assembly (AS-01 to AS-06). `body_roles`: body name → role, in place of the
/// component's role.
pub fn read(frame: &Frame, body_roles: &BTreeMap<String, String>) -> Result<Assembly, PluginError> {
    let parts = read_parts()?;
    let r = root(&parts);
    let owner: BTreeMap<String, i64> = parts.values().flat_map(|p| p.bodies.iter().map(move |b| (b.clone(), p.id))).collect();
    let occ: BTreeMap<String, i64> = parts.values()
        .flat_map(|p| p.occurrences.iter().map(move |o| (o["name"].as_str().unwrap_or_default().to_string(), p.id))).collect();
    let measured = call("inspect.measure", json!({}))?;
    let mut warnings = Vec::new();
    let mut bodies = Vec::new();
    let mut info: BTreeMap<String, Value> = BTreeMap::new();
    for b in measured["bodies"].as_array().into_iter().flatten() {
        let name = b["name"].as_str().unwrap_or_default().to_string();
        let closed = b["closed"].as_bool().unwrap_or(false);
        let (cid, path, group) = match suffix(&name, &occ) {
            Some(path) => {
                let first = path.split('/').next().unwrap_or_default().to_string();
                let last = path.split('/').last().unwrap_or_default().to_string();
                (occ[&last], path.clone(), parts[&occ[&first]].name.clone())
            }
            None => {
                let cid = owner.get(&name).copied().unwrap_or(r);
                (cid, String::new(), top(&parts, cid))
            }
        };
        let mut role = effective(&parts, cid).0;
        if let Some(t) = body_roles.get(&name) {
            role = roles(t, &format!("body {name}"))?;
        }
        if role.is_empty() {
            if closed {
                role = vec!["weight".into()];
                warnings.push(format!("{name}: no role (in {}); taken as weight", parts[&cid].name));
            } else {
                role = vec!["ignore".into()];
                warnings.push(format!("{name}: an open body with no role; not used"));
            }
        }
        info.insert(name.clone(), b.clone());
        bodies.push(BodyRef { name, component: cid, placement: path, group, roles: role, closed });
    }

    let ship = |p: V3| { let s = frame.to_ship(p); [s[0] / 1e3, s[1] / 1e3, s[2] / 1e3] };
    let line = |name: &str, group: &str, source: &str, material: &str, mass: f64, c: V3| json!({
        "name": name, "group": group, "source": source, "material": material, "mass": mass,
        "lcg": c[0], "tcg": c[1], "vcg": c[2]});
    let mut lines = Vec::new();
    let mut items: BTreeMap<(i64, String), Vec<usize>> = BTreeMap::new();
    for (i, b) in bodies.iter().enumerate() {
        if b.roles.iter().any(|r| r == "mass-item") {
            let setter = effective(&parts, b.component).1.unwrap_or(b.component);
            items.entry((setter, b.placement.clone())).or_default().push(i);
            continue;
        }
        if !b.roles.iter().any(|r| r == "weight" || r == "appendage") {
            continue;
        }
        let d = &info[&b.name];
        if !b.closed {
            warnings.push(format!("{}: an open body has no mass; not in the lightship", b.name));
            continue;
        }
        let material = d["material"].as_str().unwrap_or(DEFAULT_MATERIAL);
        if material == DEFAULT_MATERIAL {
            warnings.push(format!("{}: no material (SolidCraft's Default, {} g/cm³)", b.name, num(&d["density_g_cm3"])));
        }
        let mass = d["mass_g"].as_f64().unwrap_or(0.0) * 1e-6;
        if !(mass > 0.0) || !(num(&d["volume_mm3"]) > 0.0) {
            warnings.push(format!("{}: no measured mass; not in the lightship", b.name));
            continue;
        }
        lines.push(line(&b.name, &b.group, "material", material, mass, ship(v3(&d["center_of_mass"]))));
    }
    for ((cid, path), members) in &items {
        let p = &parts[cid];
        let label = if path.is_empty() { p.name.clone() } else { format!("{} ({path})", p.name) };
        let group = bodies[members[0]].group.clone();
        let Some(kg) = p.mass_kg else {
            warnings.push(format!("{label}: mass-item with no {MASS_KEY}; the material mass is used"));
            for &i in members {
                let d = &info[&bodies[i].name];
                let mass = d["mass_g"].as_f64().unwrap_or(0.0) * 1e-6;
                if mass > 0.0 {
                    lines.push(line(&bodies[i].name, &group, "material", d["material"].as_str().unwrap_or(DEFAULT_MATERIAL), mass,
                                    ship(v3(&d["center_of_mass"]))));
                }
            }
            continue;
        };
        let world = match p.cg_mm {
            Some(cg) => apply(&placement_matrix(&parts, *cid, path), cg),
            None => {
                let mut v = 0.0;
                let mut s = [0.0; 3];
                for &i in members {
                    let d = &info[&bodies[i].name];
                    let w = num(&d["volume_mm3"]);
                    if w > 0.0 {
                        let c = v3(&d["center_of_mass"]);
                        v += w;
                        for k in 0..3 { s[k] += w * c[k]; }
                    }
                }
                if !(v > 0.0) {
                    warnings.push(format!("{label}: mass-item with no closed body and no {CG_KEY}; not in the lightship"));
                    continue;
                }
                [s[0] / v, s[1] / v, s[2] / v]
            }
        };
        lines.push(line(&label, &group, "mass-item", "", kg * 1e-3, ship(world)));
    }
    for p in parts.values() {
        if p.role.iter().any(|r| r == "mass-item") && p.mass_kg.is_some() && !items.keys().any(|k| k.0 == p.id) {
            let Some(cg) = p.cg_mm else {
                warnings.push(format!("{}: mass-item with no body and no {CG_KEY}; not in the lightship", p.name));
                continue;
            };
            let world = apply(&placement_matrix(&parts, p.id, ""), cg);
            lines.push(line(&p.name, &top(&parts, p.id), "mass-item", "", p.mass_kg.unwrap_or(0.0) * 1e-3, ship(world)));
        }
    }
    if lines.is_empty() {
        warnings.push("the assembly has no mass: give components the role weight or mass-item".into());
    }
    Ok(Assembly { parts, bodies, lines, warnings })
}

fn group_of(name: &str, lines: &[&Value]) -> Value {
    let mass: f64 = lines.iter().map(|l| num(&l["mass"])).sum();
    let c = |k: &str| if mass > 0.0 { lines.iter().map(|l| num(&l["mass"]) * num(&l[k])).sum::<f64>() / mass } else { 0.0 };
    json!({"name": name, "mass": mass, "lcg": c("lcg"), "tcg": c("tcg"), "vcg": c("vcg"), "lines": lines.len()})
}

impl Assembly {
    pub fn with_role(&self, role: &str) -> Vec<String> {
        self.bodies.iter().filter(|b| b.roles.iter().any(|r| r == role)).map(|b| b.name.clone()).collect()
    }

    /// The hull bodies: envelope and appendage (AS-03).
    pub fn hull_bodies(&self) -> Vec<String> {
        self.bodies.iter().filter(|b| b.roles.iter().any(|r| r == "envelope" || r == "appendage")).map(|b| b.name.clone()).collect()
    }

    /// The weight groups, in the order of the design.
    pub fn groups(&self) -> Vec<Value> {
        let mut order: Vec<String> = Vec::new();
        for l in &self.lines {
            let g = l["group"].as_str().unwrap_or_default().to_string();
            if !order.contains(&g) {
                order.push(g);
            }
        }
        order.iter().map(|g| {
            let ls: Vec<&Value> = self.lines.iter().filter(|l| l["group"] == g.as_str()).collect();
            group_of(g, &ls)
        }).collect()
    }

    pub fn total(&self) -> Value {
        group_of(CONDITION, &self.lines.iter().collect::<Vec<_>>())
    }

    pub fn to_json(&self) -> Value {
        json!({"groups": self.groups(), "total": self.total(), "lines": self.lines, "warnings": self.warnings,
               "bodies": self.bodies.iter().map(|b| json!({"name": b.name, "group": b.group, "roles": b.roles,
                   "placement": b.placement, "closed": b.closed})).collect::<Vec<_>>()})
    }
}

/// The loading data with the weight groups as lightship items. Items of an earlier assembly go
/// out; the items of the lightship estimate go out of the conditions (they stay in the list).
pub fn with_assembly(doc: &mut Value, groups: &[Value]) {
    let ours = |n: &Value| n.as_str().unwrap_or_default().starts_with(PREFIX);
    let gone = |n: &Value| ours(n) || n.as_str().unwrap_or_default().starts_with(crate::lightship::PREFIX);
    let mut items: Vec<Value> = doc["items"].as_array().into_iter().flatten().filter(|i| !ours(&i["name"])).cloned().collect();
    let mut new = Vec::new();
    for g in groups.iter().filter(|g| num(&g["mass"]) > 0.0) {
        let r = |k: &str| (num(&g[k]) * 1e6).round() / 1e6;
        let name = json!(format!("{PREFIX}{}", g["name"].as_str().unwrap_or_default()));
        items.push(json!({"name": name, "group": "lightship", "mass": r("mass"), "lcg": r("lcg"), "tcg": r("tcg"), "vcg": r("vcg"),
                          "weight_group": g["name"]}));
        new.push(name);
    }
    let mut conds = Vec::new();
    for c in doc["conditions"].as_array().into_iter().flatten().filter(|c| c["name"] != CONDITION) {
        let mut c = c.clone();
        let mut on: Vec<Value> = c["items"].as_array().into_iter().flatten().filter(|n| !gone(n)).cloned().collect();
        on.extend(new.iter().cloned());
        c["items"] = json!(on);
        conds.push(c);
    }
    conds.push(json!({"name": CONDITION, "items": new, "fills": {}}));
    doc["items"] = json!(items);
    doc["conditions"] = json!(conds);
}

/// Sets the role (and the mass and centre of a mass item) of a component (AS-02).
pub fn set_role(component: &str, role: &str, mass_kg: Option<f64>, cg_mm: Option<&str>) -> Result<Value, PluginError> {
    let role = roles(role, "role").map_err(|e| invalid("role", match e { PluginError::Trap(t) => t, _ => "bad role".into() }))?;
    let md = call("component.metadata", json!({"component": component}))?;
    let mut props: Map<String, Value> = md["properties"].as_object().cloned().unwrap_or_default();
    if role.is_empty() {
        props.remove(ROLE_KEY);
    } else {
        props.insert(ROLE_KEY.into(), json!(role.join(",")));
    }
    if let Some(m) = mass_kg {
        props.insert(MASS_KEY.into(), json!(m.to_string()));
    }
    if let Some(cg) = cg_mm.map(str::trim).filter(|s| !s.is_empty()) {
        let v: Vec<f64> = cg.split(',').filter_map(|s| s.trim().parse().ok()).collect();
        if v.len() != 3 {
            return Err(invalid("cg_mm", "give x,y,z in mm"));
        }
        props.insert(CG_KEY.into(), json!(cg));
    }
    call("component.metadata.set", json!({"component": md["component"], "properties": props}))?;
    Ok(json!({"component": md["name"], "properties": props}))
}

// -- envelope from plates (AS-11) ------------------------------------------------------------

fn free_name(stem: &str) -> Result<String, PluginError> {
    let r = call("inspect.measure", json!({"names_only": true}))?;
    let names: Vec<String> = r["bodies"].as_array().into_iter().flatten().filter_map(|b| b["name"].as_str().map(str::to_string)).collect();
    Ok((1..).map(|n| format!("{stem}_{n}")).find(|n| !names.contains(n)).unwrap_or_default())
}

fn measure_raw(names: &[String]) -> Result<Vec<Value>, PluginError> {
    let r = call("inspect.measure", json!({"bodies": names}))?;
    Ok(r["bodies"].as_array().cloned().unwrap_or_default())
}

fn air_box(frame: &Frame, lo: V3, hi: V3, name: &str, cap_mm: Option<f64>) -> Result<String, PluginError> {
    call("solid.box", json!({"length": hi[0] - lo[0], "width": hi[1] - lo[1], "height": hi[2] - lo[2],
                             "corner": lo, "body_name": name}))?;
    let Some(cap) = cap_mm else { return Ok(name.to_string()) };
    let origin = frame.to_model([0.0, 0.0, cap]);
    let r = call("solid.split_body", json!({"body": name, "plane": {"origin": origin, "normal": frame.up}}))?;
    let mut pieces = vec![name.to_string()];
    pieces.extend(r["created_bodies"].as_array().into_iter().flatten().filter_map(|b| b.as_str().map(str::to_string)).filter(|b| b != name));
    let m = measure_raw(&pieces)?;
    let above: Vec<String> = m.iter().filter(|b| frame.to_ship(v3(&b["center_of_mass"]))[2] > cap)
        .filter_map(|b| b["name"].as_str().map(str::to_string)).collect();
    if !above.is_empty() {
        call("solid.remove", json!({"bodies": above}))?;
    }
    let keep: Vec<String> = pieces.into_iter().filter(|p| !above.contains(p)).collect();
    if keep.len() != 1 {
        return Err(PluginError::Trap(format!("the cap plane did not cut the air box in two ({keep:?})")));
    }
    if keep[0] != name {
        call("body.rename", json!({"body": keep[0], "name": name}))?;
    }
    Ok(name.to_string())
}

/// A closed envelope from plates and frames (AS-11). `cap_mm`: the top of an open deck, mm above
/// the baseline. The envelope stays in the design; the work bodies are removed.
pub fn make_envelope(plates: &[String], frame: &Frame, cap_mm: Option<f64>, name: &str) -> Result<Value, PluginError> {
    let margin = 200.0;
    let m = measure_raw(plates)?;
    let mut lo = [f64::INFINITY; 3];
    let mut hi = [f64::NEG_INFINITY; 3];
    let mut plate_vol = 0.0;
    for b in &m {
        let (a, z) = (v3(&b["bbox"]["min"]), v3(&b["bbox"]["max"]));
        for k in 0..3 {
            lo[k] = lo[k].min(a[k] - margin);
            hi[k] = hi[k].max(z[k] + margin);
        }
        plate_vol += num(&b["volume_mm3"]);
    }
    let air = air_box(frame, lo, hi, &free_name("__ss_air")?, cap_mm)?;
    let bm = measure_raw(&[air.clone()])?;
    let ext: Vec<(f64, f64)> = (0..3).map(|k| frame.extent(v3(&bm[0]["bbox"]["min"]), v3(&bm[0]["bbox"]["max"]), k)).collect();
    let r = call("solid.combine", json!({"target": air, "tools": plates, "operation": "cut", "keep_tools": true}))?;
    let mut lumps = vec![air.clone()];
    lumps.extend(r["created_bodies"].as_array().into_iter().flatten().filter_map(|b| b.as_str().map(str::to_string)).filter(|b| *b != air));
    let lm = measure_raw(&lumps)?;
    let tol = 1.0;
    let outside = |b: &Value| (0..3).any(|k| {
        let e = frame.extent(v3(&b["bbox"]["min"]), v3(&b["bbox"]["max"]), k);
        e.0 < ext[k].0 + tol || ((k < 2 || cap_mm.is_none()) && e.1 > ext[k].1 - tol)
    });
    let out: Vec<String> = lm.iter().filter(|b| outside(b)).filter_map(|b| b["name"].as_str().map(str::to_string)).collect();
    let mut inner: Vec<&Value> = lm.iter().filter(|b| !outside(b)).collect();
    if out.is_empty() {
        return Err(PluginError::Trap("no outside air: the box round the plates is not larger than the plates".into()));
    }
    let env = air_box(frame, lo, hi, name, cap_mm)?;
    call("solid.combine", json!({"target": env, "tools": out, "operation": "cut"}))?;
    let e = measure_raw(&[env.clone()])?;
    inner.sort_by(|a, b| frame.to_ship(v3(&a["center_of_mass"]))[0].total_cmp(&frame.to_ship(v3(&b["center_of_mass"]))[0]));
    let comps: Vec<Value> = inner.iter().enumerate().map(|(i, b)| {
        let c = frame.to_ship(v3(&b["center_of_mass"]));
        json!({"name": format!("Compartment {}", i + 1), "volume": num(&b["volume_mm3"]) * 1e-9,
               "lcg": c[0] / 1e3, "tcg": c[1] / 1e3, "vcg": c[2] / 1e3})
    }).collect();
    let inner_names: Vec<String> = inner.iter().filter_map(|b| b["name"].as_str().map(str::to_string)).collect();
    if !inner_names.is_empty() {
        call("solid.remove", json!({"bodies": inner_names}))?;
    }
    let mut notes = Vec::new();
    if comps.is_empty() {
        notes.push("no closed compartment: the plates do not close a volume. Look for gaps at the joints, or give a cap height for an open deck");
    }
    Ok(json!({"body": env, "volume": num(&e[0]["volume_mm3"]) * 1e-9, "plates": plate_vol * 1e-9,
              "compartments": comps, "notes": notes}))
}

/// The note: weight groups, total, floating position, compartments and warnings.
pub fn text(title: &str, asm: &Value, floating: Option<&Value>, envelope: Option<&Value>, saved: bool) -> String {
    let mut t = format!("{title}\n");
    t.push_str("Group: mass t, LCG, TCG, VCG m\n");
    for g in asm["groups"].as_array().into_iter().flatten().chain(std::iter::once(&asm["total"])) {
        t.push_str(&format!("{}: {:.3}, {:.3}, {:.3}, {:.3}\n", g["name"].as_str().unwrap_or_default(),
                            num(&g["mass"]), num(&g["lcg"]), num(&g["tcg"]), num(&g["vcg"])));
    }
    if let Some(f) = floating {
        t.push_str(&format!("Afloat: draft {:.3} m, trim {:.3} m, heel {:.2}°, GMt {:.3} m\n",
                            num(&f["draft"]), num(&f["trim"]), num(&f["heel"]), num(&f["gmt"])));
    }
    if let Some(e) = envelope {
        t.push_str(&format!("Envelope from plates: {:.3} m³ ({} compartments)\n", num(&e["volume"]),
                            e["compartments"].as_array().map(|a| a.len()).unwrap_or(0)));
        for c in e["compartments"].as_array().into_iter().flatten() {
            t.push_str(&format!("  {}: {:.3} m³ at LCG {:.3} m\n", c["name"].as_str().unwrap_or_default(), num(&c["volume"]), num(&c["lcg"])));
        }
        for n in e["notes"].as_array().into_iter().flatten() {
            t.push_str(&format!("Warning: {}\n", n.as_str().unwrap_or_default()));
        }
    }
    for w in asm["warnings"].as_array().into_iter().flatten() {
        t.push_str(&format!("Warning: {}\n", w.as_str().unwrap_or_default()));
    }
    if saved {
        t.push_str(&format!("The groups are lightship items ({PREFIX}...) and the condition \"{CONDITION}\" in the loading data.\n"));
    }
    t
}
