#!/usr/bin/env bash
# Hello World for the Ahlsell & Microsoft AI Blueprint Hackathon: check that you can reach
# everything before the hack day. Run it, read the result, and ask in the channel if a line fails.
#
#   export OPENROUTER_API_KEY=sk-or-...      # your personal key
#   ./hello-world.sh
#
# Needs: the Azure CLI (az), curl. Sign in first with your 2Hero account:
#   az login --tenant 2029bfe1-6e65-4f30-a0bb-703d2772f496

set -u
TENANT=2029bfe1-6e65-4f30-a0bb-703d2772f496
DOCINTEL=https://ahl-docintel.cognitiveservices.azure.com
SEARCH=https://ahl-catalog.search.windows.net
HANDOUT=ahlhandout
pass=0; fail=0
ok()   { echo "  ✓ $1"; pass=$((pass+1)); }
bad()  { echo "  ✗ $1"; echo "      → $2"; fail=$((fail+1)); }

echo "Ahlsell AI Blueprint Hackathon: checking your access"
echo

echo "1. Azure sign-in"
if t=$(az account show --query tenantId -o tsv 2>/dev/null) && [ "$t" = "$TENANT" ]; then
  ok "signed in as $(az account show --query user.name -o tsv) in the hackathon tenant"
else
  bad "not signed in to the hackathon tenant" "run: az login --tenant $TENANT  (with your 2Hero account)"
fi

echo "2. The pack (handout storage)"
if n=$(az storage blob list --account-name "$HANDOUT" -c handout --auth-mode login --query "length(@)" -o tsv 2>/dev/null); then
  ok "can read the handout container ($n files)"
else
  bad "cannot read the handout container" "sign in as in step 1; if it still fails, your account may not be in the participants group yet"
fi

echo "3. AI models (OpenRouter)"
if [ -z "${OPENROUTER_API_KEY:-}" ]; then
  bad "OPENROUTER_API_KEY is not set" "export OPENROUTER_API_KEY=<your personal key>"
else
  r=$(curl -s https://openrouter.ai/api/v1/chat/completions -H "Authorization: Bearer $OPENROUTER_API_KEY" \
      -H 'Content-Type: application/json' \
      -d '{"model":"openai/gpt-5.4-mini","messages":[{"role":"user","content":"Reply with the single word: ok"}],"max_tokens":10}')
  if echo "$r" | grep -q '"choices"'; then ok "gpt-5.4-mini answered"
  else bad "the model call failed: $(echo "$r" | head -c 160)" "check the key; 402 means its remaining limit is too small for the request"; fi
fi

echo "4. Document Intelligence (shared)"
tok=$(az account get-access-token --resource https://cognitiveservices.azure.com --query accessToken -o tsv 2>/dev/null)
code=$(curl -s -o /dev/null -w '%{http_code}' "$DOCINTEL/documentintelligence/documentModels?api-version=2024-11-30" -H "Authorization: Bearer $tok")
if [ "$code" = 200 ]; then ok "can reach Document Intelligence with your sign-in"
else bad "Document Intelligence answered $code" "sign in as in step 1; 401/403 means your account lacks access yet"; fi

echo "5. AI Search: the article catalogue (shared)"
stok=$(az account get-access-token --resource https://search.azure.com --query accessToken -o tsv 2>/dev/null)
code=$(curl -s -o /dev/null -w '%{http_code}' "$SEARCH/indexes?api-version=2024-07-01&\$select=name" -H "Authorization: Bearer $stok")
case "$code" in
  200|403) ok "the catalogue service answers (index access is checked when you query)";;
  000) bad "the catalogue service is not reachable yet" "it opens before the kick-off; try again later";;
  *) bad "the catalogue service answered $code" "sign in as in step 1";;
esac

echo
echo "$pass passed, $fail failed."
[ "$fail" -eq 0 ] && echo "You're ready." || echo "Fix the failing lines above, or ask in the hackathon channel."
