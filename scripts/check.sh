#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
python3 -m unittest discover -s quoteproof/tests -v
node --test quoteproof/tests/ui.test.mjs
node --check quoteproof/static/app.mjs
node --check tests/browser-smoke.cjs
