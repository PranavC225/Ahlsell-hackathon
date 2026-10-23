//! The annotated re-export: each counted mark boxed on its sheet.
//!
//! Every mark gets a red box drawn into the page content (visible in any viewer, printed too)
//! and a Square annotation carrying the designation, which review tools such as Bluebeam list as
//! markups. Boxes come from `pdftotext -bbox`, in displayed coordinates (origin top-left); they
//! are mapped to PDF user space through the page's CropBox (or MediaBox) and /Rotate.

use std::path::Path;

use anyhow::{Context, Result};
use lopdf::{dictionary, Document, Object, ObjectId, Stream};

use crate::takeoff::{Hit, Kind};

/// Look a page attribute up, following /Parent for inherited ones (MediaBox, CropBox, Rotate).
fn inherited(doc: &Document, mut id: ObjectId, key: &[u8]) -> Option<Object> {
    for _ in 0..32 {
        let dict = doc.get_dictionary(id).ok()?;
        if let Ok(v) = dict.get(key) {
            return Some(match v {
                Object::Reference(r) => doc.get_object(*r).ok()?.clone(),
                other => other.clone(),
            });
        }
        id = dict.get(b"Parent").ok()?.as_reference().ok()?;
    }
    None
}

fn number(o: &Object) -> f64 {
    match o {
        Object::Integer(i) => *i as f64,
        Object::Real(r) => *r as f64,
        _ => 0.0,
    }
}

fn page_box(doc: &Document, page: ObjectId) -> [f64; 4] {
    let b = inherited(doc, page, b"CropBox").or_else(|| inherited(doc, page, b"MediaBox"));
    match b {
        Some(Object::Array(a)) if a.len() == 4 => {
            let v: Vec<f64> = a.iter().map(number).collect();
            [v[0].min(v[2]), v[1].min(v[3]), v[0].max(v[2]), v[1].max(v[3])]
        }
        _ => [0.0, 0.0, 612.0, 792.0],
    }
}

/// Displayed (origin top-left) to PDF user space, for /Rotate 0, 90, 180, 270.
fn to_user(bx: [f64; 4], rotate: i64, x: f64, y: f64) -> (f64, f64) {
    let [x0, y0, x1, y1] = bx;
    match rotate.rem_euclid(360) {
        90 => (x0 + y, y0 + x),
        180 => (x1 - x, y0 + y),
        270 => (x1 - y, y1 - x),
        _ => (x0 + x, y1 - y),
    }
}

fn colour(kind: Kind) -> [f32; 3] {
    match kind {
        Kind::DesignationCode => [0.9, 0.0, 0.0],
        Kind::TypeMark => [0.0, 0.35, 0.9],
    }
}

/// Write `src` with the given marks boxed to `dest`. Returns how many boxes were drawn.
pub fn annotate(src: &Path, hits: &[Hit], dest: &Path) -> Result<usize> {
    let mut doc = Document::load(src).with_context(|| format!("reading {}", src.display()))?;
    let pages = doc.get_pages();
    let mut drawn = 0;
    for (number_1, page_id) in pages {
        let on_page: Vec<&Hit> = hits.iter().filter(|h| h.word.page == number_1 as usize).collect();
        if on_page.is_empty() {
            continue;
        }
        let bx = page_box(&doc, page_id);
        let rotate = inherited(&doc, page_id, b"Rotate").map(|o| number(&o) as i64).unwrap_or(0);
        let pad = 2.0;
        let mut ops = String::from("Q q 2.5 w\n");
        let mut annots = Vec::new();
        for h in &on_page {
            let w = &h.word;
            let (ax, ay) = to_user(bx, rotate, w.x0 - pad, w.y0 - pad);
            let (bx2, by2) = to_user(bx, rotate, w.x1 + pad, w.y1 + pad);
            let (lx, ly, ux, uy) = (ax.min(bx2), ay.min(by2), ax.max(bx2), ay.max(by2));
            let [r, g, b] = colour(h.kind);
            ops.push_str(&format!(
                "{r} {g} {b} RG {:.2} {:.2} {:.2} {:.2} re S\n",
                lx,
                ly,
                ux - lx,
                uy - ly
            ));
            let annot = dictionary! {
                "Type" => "Annot",
                "Subtype" => "Square",
                "Rect" => vec![(lx as f32).into(), (ly as f32).into(), (ux as f32).into(), (uy as f32).into()],
                "C" => vec![r.into(), g.into(), b.into()],
                "Border" => vec![0.into(), 0.into(), 2.into()],
                "F" => 4,
                "T" => Object::string_literal("takeoff-stub"),
                "Contents" => Object::string_literal(w.text.clone()),
            };
            annots.push(Object::Reference(doc.add_object(annot)));
            drawn += 1;
        }
        ops.push_str("Q\n");

        // Wrap the existing content in q ... Q, so whatever state it leaves cannot shift the boxes.
        let open = doc.add_object(Stream::new(dictionary! {}, b"q\n".to_vec()));
        let close = doc.add_object(Stream::new(dictionary! {}, ops.into_bytes()));
        let page = doc.get_dictionary(page_id)?.clone();
        let mut contents = vec![Object::Reference(open)];
        match page.get(b"Contents") {
            Ok(Object::Array(a)) => contents.extend(a.iter().cloned()),
            Ok(Object::Reference(r)) => match doc.get_object(*r) {
                Ok(Object::Array(a)) => contents.extend(a.iter().cloned()),
                _ => contents.push(Object::Reference(*r)),
            },
            _ => {}
        }
        contents.push(Object::Reference(close));
        let mut existing = match page.get(b"Annots") {
            Ok(Object::Array(a)) => a.clone(),
            Ok(Object::Reference(r)) => match doc.get_object(*r) {
                Ok(Object::Array(a)) => a.clone(),
                _ => vec![],
            },
            _ => vec![],
        };
        existing.extend(annots);
        let dict = doc.get_dictionary_mut(page_id)?;
        dict.set("Contents", Object::Array(contents));
        dict.set("Annots", Object::Array(existing));
    }
    doc.save(dest).with_context(|| format!("writing {}", dest.display()))?;
    Ok(drawn)
}
