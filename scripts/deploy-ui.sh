#!/usr/bin/env bash
# Deploy the Glass review desk (ui/) to the hosted static site.
#
#   bash scripts/deploy-ui.sh            # upload ui/ to the ROOT of the $web container
#
# The site is served at the base URL only:
#   https://ahlglasswebc9a419.z1.web.core.windows.net/
# Never upload with a "ui/" destination path: that creates a second, stale copy at /ui/.
# Any such copy is removed here; /ui/ then holds only deploy/ui-redirect.html, which sends the
# browser to / (keeping the #tab), and deploy/404.html does the same for any other /ui/... path.
#
# Needs: az login (2Hero tenant) and either a Storage Blob Data Contributor role on the account
# or permission to read the account key (the default below, --auth-mode key).
set -euo pipefail
cd "$(dirname "$0")/.."

ACCOUNT="${GLASS_WEB_ACCOUNT:-ahlglasswebc9a419}"
AUTH="${GLASS_WEB_AUTH:-key}"          # key | login
BASE="https://${ACCOUNT}.z1.web.core.windows.net"

[ -f ui/index.html ] || { echo "ui/index.html missing: run from the repo root" >&2; exit 1; }
if ! git diff --quiet -- ui; then
  echo "ui/ has uncommitted changes; commit (or stash) first so the release matches a commit" >&2; exit 1
fi
rev=$(git rev-parse --short HEAD)

echo "Uploading ui/ -> ${ACCOUNT}/\$web (root) from commit ${rev}"
az storage blob upload-batch --account-name "$ACCOUNT" -d '$web' -s ui --auth-mode "$AUTH" --overwrite true -o none

# catalog.js is ~10 MB of article rows (1.4 MB gzipped). Static hosting does not compress on the fly, so store it
# gzipped with Content-Encoding: gzip; browsers decode it transparently. (app_server serves the plain file locally.)
tmp=$(mktemp -t catalog.XXXXXX.js.gz)
gzip -9 -c ui/catalog.js > "$tmp"
az storage blob upload --account-name "$ACCOUNT" -c '$web' -f "$tmp" -n catalog.js --auth-mode "$AUTH" --overwrite -o none \
  --content-type "application/javascript; charset=utf-8" --content-encoding gzip --content-cache-control "no-cache"
rm -f "$tmp"

echo "Removing any stale copy under /ui/, then placing the /ui/ -> / redirect and the 404 page"
az storage blob delete-batch --account-name "$ACCOUNT" -s '$web' --pattern 'ui/*' --auth-mode "$AUTH" -o none
az storage blob upload --account-name "$ACCOUNT" -c '$web' -f deploy/ui-redirect.html -n ui/index.html \
  --content-type "text/html; charset=utf-8" --content-cache-control "no-cache" --auth-mode "$AUTH" --overwrite -o none
az storage blob upload --account-name "$ACCOUNT" -c '$web' -f deploy/404.html -n 404.html \
  --content-type "text/html; charset=utf-8" --content-cache-control "no-cache" --auth-mode "$AUTH" --overwrite -o none
az storage blob service-properties update --account-name "$ACCOUNT" --static-website --index-document index.html \
  --404-document 404.html --auth-mode "$AUTH" -o none

echo "Checking ${BASE}/"
for p in "" app.js data.js catalog.js styles.css; do
  code=$(curl -s -o /dev/null -w '%{http_code}' "${BASE}/${p}")
  [ "$code" = 200 ] || { echo "  /${p} -> ${code} (expected 200)" >&2; exit 1; }
done
curl -s --compressed "${BASE}/catalog.js" | head -c 40 | grep -q "GLASS_CATALOG" || { echo "  /catalog.js does not decode to the bundle (check Content-Encoding)" >&2; exit 1; }
curl -s "${BASE}/ui/" | grep -q "location.replace" || { echo "  /ui/ is not the redirect stub" >&2; exit 1; }
curl -s "${BASE}/ui/app.js" | grep -q "location.replace" || echo "  warning: /ui/app.js did not return the redirecting 404 page" >&2
echo "Deployed commit ${rev} to ${BASE}/  (/ui/ redirects there)"
