//! The naive take-off: find the marks that stand for items in each plan's text layer and count
//! them. No vision, no scale, no room logic. It is the baseline the capability teams beat.
//!
//! Two kinds of mark are read:
//! - **designation codes** (`382-21`): Project 3's convention, keyed to a legend sheet and to the quote;
//! - **type marks** (`H1`, `KL3`): Project 4's convention, keyed to the contractor's request.

use std::collections::{BTreeMap, HashMap};
use std::path::Path;
use std::process::Command;

use anyhow::{bail, Context, Result};
use regex::Regex;
use serde::Serialize;

fn code_re() -> Regex {
    Regex::new(r"^3[5-9]\d-\d{1,3}$").unwrap()
}

fn type_mark_re() -> Regex {
    Regex::new(r"^(H|KL)\d{1,2}$").unwrap()
}

/// A Swedish drawing number: `A-46-4-0050502-201` (Project 3) or `A-40-1-1091` (Project 4).
fn drawing_number_re() -> Regex {
    Regex::new(r"A-\d{2}-\d-\d+(?:-\d+)?").unwrap()
}

#[derive(Debug, Clone, Copy, Serialize, PartialEq, Eq)]
#[serde(rename_all = "lowercase")]
pub enum Role {
    /// Plans, room-completion and setting-out drawings (disciplines 40 and 46): counted.
    Plan,
    /// The sheet that lists each code once with its specification (discipline 46, ending -001).
    Legend,
    /// Anything else, e.g. a room-description document: ignored.
    Other,
}

#[derive(Debug, Clone, Copy, Serialize, PartialEq, Eq, PartialOrd, Ord)]
#[serde(rename_all = "snake_case")]
pub enum Kind {
    DesignationCode,
    TypeMark,
}

#[derive(Debug, Serialize)]
pub struct Sheet {
    pub file: String,
    pub drawing_number: Option<String>,
    pub role: Role,
    pub marks_found: usize,
}

#[derive(Debug, Serialize)]
pub struct Item {
    pub designation: String,
    pub kind: Kind,
    pub specification: Option<String>,
    pub count: u32,
    pub by_sheet: BTreeMap<String, u32>,
}

#[derive(Debug, Serialize)]
pub struct CodeScore {
    pub designation: String,
    pub counted: u32,
    pub quoted: f64,
}

#[derive(Debug, Serialize)]
pub struct Score {
    pub quoted_codes: usize,
    pub quoted_units: f64,
    pub counted_units_for_quoted_codes: u32,
    pub absolute_error: f64,
    pub relative_error: f64,
    pub per_code: Vec<CodeScore>,
}

#[derive(Debug, Serialize)]
pub struct TakeOff {
    pub method: &'static str,
    pub sheets: Vec<Sheet>,
    pub items: Vec<Item>,
    pub notes: Vec<String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub score: Option<Score>,
}

pub const METHOD: &str = "Naive baseline: every designation code (e.g. 382-21) or type mark (e.g. \
H1, KL3) found as a word in a plan sheet's text layer counts as one item. Sheets are classified by \
drawing number: discipline 46 sheets ending -001 are the legend (specifications, not counted), \
discipline 40 and 46 sheets are plans (counted), the rest are ignored. No vision, scale, quantity \
callouts or room logic.";

/// One word on a page, in the page's displayed coordinates: points, origin top-left.
#[derive(Debug, Clone)]
pub struct Word {
    pub page: usize,
    pub text: String,
    pub x0: f64,
    pub y0: f64,
    pub x1: f64,
    pub y1: f64,
}

/// A counted mark on a sheet, kept for the annotated re-export.
#[derive(Debug, Clone)]
pub struct Hit {
    pub word: Word,
    pub kind: Kind,
}

fn pdftotext(args: &[&str], pdf: &Path) -> Result<String> {
    let out = Command::new("pdftotext")
        .args(args)
        .arg(pdf)
        .arg("-")
        .output()
        .context("running pdftotext (install poppler-utils)")?;
    if !out.status.success() {
        bail!("pdftotext failed on {}: {}", pdf.display(), String::from_utf8_lossy(&out.stderr));
    }
    Ok(String::from_utf8_lossy(&out.stdout).into_owned())
}

/// The words of a sheet with their boxes, from `pdftotext -bbox`.
pub fn words(pdf: &Path) -> Result<Vec<Word>> {
    let xhtml = pdftotext(&["-bbox"], pdf)?;
    let page = Regex::new(r"<page ").unwrap();
    let word = Regex::new(
        r#"<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]*)</word>"#,
    )
    .unwrap();
    let mut out = Vec::new();
    let mut current = 0usize;
    // Walk the document in order so each word gets the page it is on.
    let mut events: Vec<(usize, Option<regex::Captures>)> =
        page.find_iter(&xhtml).map(|m| (m.start(), None)).collect();
    events.extend(word.captures_iter(&xhtml).map(|c| (c.get(0).unwrap().start(), Some(c))));
    events.sort_by_key(|e| e.0);
    for (_, c) in events {
        match c {
            None => current += 1,
            Some(c) => {
                let f = |i: usize| c[i].parse::<f64>().unwrap_or(0.0);
                out.push(Word {
                    page: current.max(1),
                    text: c[5].trim_matches(|ch: char| ",.:;()".contains(ch)).to_string(),
                    x0: f(1),
                    y0: f(2),
                    x1: f(3),
                    y1: f(4),
                });
            }
        }
    }
    Ok(out)
}

pub fn classify(name: &str, text: &str) -> (Option<String>, Role) {
    let re = drawing_number_re();
    let number = re
        .find(name)
        .or_else(|| re.find(text))
        .map(|m| m.as_str().to_string());
    let role = match number.as_deref() {
        Some(n) if n.starts_with("A-46") && n.matches('-').count() == 4 && n.ends_with("-001") => {
            Role::Legend
        }
        Some(n) if n.starts_with("A-46") || n.starts_with("A-40") => Role::Plan,
        _ => Role::Other,
    };
    (number, role)
}

/// Legend lines: a code at the start of a line, followed by its specification.
fn legend_entries(text: &str) -> HashMap<String, String> {
    let line = Regex::new(r"^\s*(3[5-9]\d-\d{1,3})\s+(\S.{10,})$").unwrap();
    let mut out = HashMap::new();
    for l in text.lines() {
        if let Some(c) = line.captures(l) {
            out.entry(c[1].to_string()).or_insert_with(|| c[2].trim().to_string());
        }
    }
    out
}

/// The result, and the marks counted per input file (by index) for the annotated re-export.
pub struct Run {
    pub take_off: TakeOff,
    pub hits: Vec<Vec<Hit>>,
}

/// Take off a set of sheets. `files` pairs each PDF with the name to classify it by (the
/// uploaded file name, which usually carries the drawing number).
pub fn take_off(files: &[(String, &Path)]) -> Result<Run> {
    let (code, mark) = (code_re(), type_mark_re());
    let mut sheets = Vec::new();
    let mut hits = Vec::new();
    let mut specs: HashMap<String, String> = HashMap::new();
    let mut counts: BTreeMap<(Kind, String), BTreeMap<String, u32>> = BTreeMap::new();

    for (name, path) in files {
        let raw = pdftotext(&["-raw"], path)?;
        let (number, role) = classify(name, &raw);
        let label = number.clone().unwrap_or_else(|| name.clone());
        let mut sheet_hits = Vec::new();
        let mut found = 0;
        if role == Role::Legend {
            let entries = legend_entries(&raw);
            found = entries.len();
            specs.extend(entries);
        } else if role == Role::Plan {
            for w in words(path)? {
                let kind = if code.is_match(&w.text) {
                    Kind::DesignationCode
                } else if mark.is_match(&w.text) {
                    Kind::TypeMark
                } else {
                    continue;
                };
                found += 1;
                *counts.entry((kind, w.text.clone())).or_default().entry(label.clone()).or_default() +=
                    1;
                sheet_hits.push(Hit { word: w, kind });
            }
            // Plans also carry descriptions next to codes; use them where no legend exists.
            for (c, s) in legend_entries(&raw) {
                specs.entry(c).or_insert(s);
            }
        }
        sheets.push(Sheet { file: name.clone(), drawing_number: number, role, marks_found: found });
        hits.push(sheet_hits);
    }

    let items: Vec<Item> = counts
        .into_iter()
        .map(|((kind, designation), by_sheet)| Item {
            specification: specs.get(&designation).cloned(),
            count: by_sheet.values().sum(),
            designation,
            kind,
            by_sheet,
        })
        .collect();

    let mut notes = Vec::new();
    let plans = sheets.iter().filter(|s| s.role == Role::Plan).count();
    if plans == 0 {
        notes.push("No plan sheets recognised: name the files by drawing number (e.g. A-46-4-0050502-201.pdf).".into());
    }
    if !items.iter().any(|i| i.kind == Kind::DesignationCode) && plans > 0 {
        notes.push(
            "No designation codes (like 382-21) on any plan. Only type marks were counted; they \
             name a kind of item (e.g. shelving type H1), not a quote line, so a quote-based \
             reference will not match them."
                .into(),
        );
    }
    Ok(Run { take_off: TakeOff { method: METHOD, sheets, items, notes, score: None }, hits })
}

/// Score a take-off against a reference Bill of Materials (CSV with `designation` and
/// `quantity` columns, e.g. one derived from a quote). Only the reference's codes are scored.
pub fn score(take_off: &TakeOff, reference_csv: &str) -> Result<Score> {
    let mut rows = csv_rows(reference_csv);
    let header = rows.next().context("empty reference CSV")?;
    let col = |n: &str| header.iter().position(|h| h.trim() == n);
    let (Some(di), Some(qi)) = (col("designation"), col("quantity")) else {
        bail!("reference CSV needs 'designation' and 'quantity' columns");
    };
    let mut quoted: BTreeMap<String, f64> = BTreeMap::new();
    for f in rows {
        if let (Some(d), Some(q)) = (f.get(di), f.get(qi)) {
            if let Ok(q) = q.trim().parse::<f64>() {
                *quoted.entry(d.trim().to_string()).or_default() += q;
            }
        }
    }
    let counted: HashMap<&str, u32> =
        take_off.items.iter().map(|i| (i.designation.as_str(), i.count)).collect();
    // A quote line may name several codes at once ("381-3/381-2"): count each of them.
    let per_code: Vec<CodeScore> = quoted
        .iter()
        .map(|(d, q)| CodeScore {
            designation: d.clone(),
            counted: d.split('/').map(|c| counted.get(c.trim()).copied().unwrap_or(0)).sum(),
            quoted: *q,
        })
        .collect();
    let quoted_units: f64 = quoted.values().sum();
    let absolute_error: f64 = per_code.iter().map(|c| (c.counted as f64 - c.quoted).abs()).sum();
    Ok(Score {
        quoted_codes: quoted.len(),
        quoted_units,
        counted_units_for_quoted_codes: per_code.iter().map(|c| c.counted).sum(),
        absolute_error,
        relative_error: if quoted_units > 0.0 { absolute_error / quoted_units } else { 0.0 },
        per_code,
    })
}

/// Minimal CSV reading: commas, with double-quoted fields that may contain commas.
fn csv_rows(text: &str) -> impl Iterator<Item = Vec<String>> + '_ {
    text.lines().map(|line| {
        let mut fields = Vec::new();
        let (mut cur, mut quoted) = (String::new(), false);
        let mut chars = line.chars().peekable();
        while let Some(c) = chars.next() {
            match c {
                '"' if quoted && chars.peek() == Some(&'"') => {
                    cur.push('"');
                    chars.next();
                }
                '"' => quoted = !quoted,
                ',' if !quoted => fields.push(std::mem::take(&mut cur)),
                _ => cur.push(c),
            }
        }
        fields.push(cur);
        fields
    })
}
