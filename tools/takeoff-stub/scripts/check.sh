#!/usr/bin/env bash
set -euo pipefail

tool_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
repo_dir="$(cd -- "$tool_dir/../.." && pwd)"

for command in cargo pdftotext python3; do
    if ! command -v "$command" >/dev/null 2>&1; then
        printf 'Missing prerequisite: %s (see tools/takeoff-stub/README.md)\n' "$command" >&2
        exit 1
    fi
done

cargo build --locked --release --manifest-path "$tool_dir/Cargo.toml"
cargo test --locked --manifest-path "$tool_dir/Cargo.toml"
python3 -m unittest discover -s "$tool_dir/tests" -v

output="$tool_dir/target/baseline"
mkdir -p "$output"
for project in project-3-hospital project-4-health-centre; do
    python3 "$tool_dir/scripts/prepare_reference.py" \
        "$repo_dir/$project/reference-quote.csv" > "$output/$project-reference.csv"
    "$tool_dir/target/release/takeoff-stub" run "$repo_dir/$project/drawings/"*.pdf \
        --score "$output/$project-reference.csv" > "$output/$project.json"
done
printf 'Verified starter; scored baseline JSON and CSV: %s\n' "$output"
