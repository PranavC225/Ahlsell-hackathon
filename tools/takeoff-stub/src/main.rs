//! `takeoff-stub`: the deliberately naive take-off ("dum mängdning") for the Ahlsell AI
//! Blueprint Hackathon, as a command and as an HTTP API.
//!
//!     takeoff-stub run <pdf>... [--score reference.csv] [--out dir]
//!     takeoff-stub serve [--port 8080]
//!
//! The API takes `POST /takeoff` as multipart form data: one or more `file` parts (PDFs, named
//! by their drawing number) and an optional `score` part (a reference CSV). With
//! `?annotated=true` it answers with a zip: `takeoff.json` and `annotated/<sheet>.pdf`.

mod annotate;
mod takeoff;

use std::io::Write;
use std::net::SocketAddr;
use std::path::{Path, PathBuf};

use anyhow::{bail, Context, Result};
use axum::extract::{DefaultBodyLimit, Multipart, Query};
use axum::http::{header, StatusCode};
use axum::response::{IntoResponse, Response};
use axum::routing::{get, post};
use axum::{Json, Router};
use serde::Deserialize;

#[tokio::main]
async fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    match args.first().map(String::as_str) {
        Some("run") => run(&args[1..]),
        Some("serve") => {
            let port = flag(&args, "--port").map(|p| p.parse()).transpose()?.unwrap_or(8080);
            serve(port).await
        }
        _ => {
            eprintln!("usage: takeoff-stub run <pdf>... [--score reference.csv] [--out dir] | serve [--port N]");
            std::process::exit(2);
        }
    }
}

fn flag(args: &[String], name: &str) -> Option<String> {
    args.iter().position(|a| a == name).and_then(|i| args.get(i + 1)).cloned()
}

/// Take off, optionally score, and produce the annotated sheets as (file name, PDF bytes).
fn process(
    files: &[(String, &Path)],
    reference: Option<&str>,
    annotated: bool,
    workdir: &Path,
) -> Result<(takeoff::TakeOff, Vec<(String, Vec<u8>)>)> {
    let run = takeoff::take_off(files)?;
    let mut result = run.take_off;
    if let Some(csv) = reference {
        result.score = Some(takeoff::score(&result, csv)?);
    }
    let mut pdfs = Vec::new();
    if annotated {
        for ((name, path), hits) in files.iter().zip(&run.hits) {
            if hits.is_empty() {
                continue;
            }
            let base = Path::new(name).file_stem().unwrap_or_default().to_string_lossy().into_owned();
            let dest = workdir.join(format!("{}-annotated.pdf", sanitize(&base)));
            annotate::annotate(path, hits, &dest)?;
            pdfs.push((dest.file_name().unwrap().to_string_lossy().into_owned(), std::fs::read(&dest)?));
        }
    }
    Ok((result, pdfs))
}

fn run(args: &[String]) -> Result<()> {
    let score_path = flag(args, "--score");
    let out_dir = flag(args, "--out").map(PathBuf::from);
    let pdfs: Vec<PathBuf> = args
        .iter()
        .enumerate()
        .filter(|(i, a)| {
            !a.starts_with("--") && (*i == 0 || !["--score", "--out"].contains(&args[i - 1].as_str()))
        })
        .map(|(_, a)| PathBuf::from(a))
        .collect();
    if pdfs.is_empty() {
        bail!("no PDFs given");
    }
    let files: Vec<(String, &Path)> = pdfs
        .iter()
        .map(|p| (p.file_name().unwrap_or_default().to_string_lossy().into_owned(), p.as_path()))
        .collect();
    let reference = score_path.map(|s| std::fs::read_to_string(&s).with_context(|| format!("reading {s}"))).transpose()?;
    let work = tempfile::tempdir()?;
    let (result, annotated) = process(&files, reference.as_deref(), out_dir.is_some(), work.path())?;
    let json = serde_json::to_string_pretty(&result)?;
    match out_dir {
        Some(dir) => {
            std::fs::create_dir_all(dir.join("annotated"))?;
            std::fs::write(dir.join("takeoff.json"), &json)?;
            for (name, bytes) in &annotated {
                std::fs::write(dir.join("annotated").join(name), bytes)?;
            }
            eprintln!("wrote {} and {} annotated sheet(s)", dir.join("takeoff.json").display(), annotated.len());
        }
        None => println!("{json}"),
    }
    Ok(())
}

async fn serve(port: u16) -> Result<()> {
    let app = Router::new()
        .route("/health", get(|| async { "ok" }))
        .route("/takeoff", post(takeoff_handler))
        .layer(DefaultBodyLimit::max(200 * 1024 * 1024));
    let addr = SocketAddr::from(([0, 0, 0, 0], port));
    eprintln!("takeoff-stub listening on {addr}");
    let listener = tokio::net::TcpListener::bind(addr).await?;
    axum::serve(listener, app).await?;
    Ok(())
}

#[derive(Deserialize)]
struct Options {
    #[serde(default)]
    annotated: bool,
}

async fn takeoff_handler(Query(opts): Query<Options>, mut form: Multipart) -> Response {
    match handle(opts.annotated, &mut form).await {
        Ok(r) => r,
        Err(e) => (StatusCode::BAD_REQUEST, format!("{e:#}")).into_response(),
    }
}

async fn handle(annotated: bool, form: &mut Multipart) -> Result<Response> {
    let dir = tempfile::tempdir()?;
    let mut saved: Vec<(String, PathBuf)> = Vec::new();
    let mut reference: Option<String> = None;
    while let Some(field) = form.next_field().await? {
        let part = field.name().unwrap_or_default().to_string();
        let name = field.file_name().unwrap_or("upload.pdf").to_string();
        let bytes = field.bytes().await?;
        match part.as_str() {
            "file" => {
                let path = dir.path().join(format!("{}-{}", saved.len(), sanitize(&name)));
                tokio::fs::write(&path, &bytes).await?;
                saved.push((name, path));
            }
            "score" => reference = Some(String::from_utf8_lossy(&bytes).into_owned()),
            _ => {}
        }
    }
    if saved.is_empty() {
        bail!("send one or more 'file' parts");
    }
    let work = dir.path().join("out");
    std::fs::create_dir_all(&work)?;
    let (result, pdfs) = tokio::task::spawn_blocking(move || {
        let files: Vec<(String, &Path)> = saved.iter().map(|(n, p)| (n.clone(), p.as_path())).collect();
        process(&files, reference.as_deref(), annotated, &work)
    })
    .await??;
    if !annotated {
        return Ok(Json(result).into_response());
    }
    let mut buf = std::io::Cursor::new(Vec::new());
    {
        let mut zip = zip::ZipWriter::new(&mut buf);
        let opts = zip::write::SimpleFileOptions::default();
        zip.start_file("takeoff.json", opts)?;
        zip.write_all(serde_json::to_string_pretty(&result)?.as_bytes())?;
        for (name, bytes) in pdfs {
            zip.start_file(format!("annotated/{name}"), opts)?;
            zip.write_all(&bytes)?;
        }
        zip.finish()?;
    }
    Ok((
        [
            (header::CONTENT_TYPE, "application/zip"),
            (header::CONTENT_DISPOSITION, "attachment; filename=\"takeoff.zip\""),
        ],
        buf.into_inner(),
    )
        .into_response())
}

fn sanitize(name: &str) -> String {
    name.chars().map(|c| if c.is_ascii_alphanumeric() || ".-_".contains(c) { c } else { '_' }).collect()
}
