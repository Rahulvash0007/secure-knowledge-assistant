#!/bin/sh
# Walk the behaviours used in the screen recording. The stack must already be up.
set -eu
BASE="${BASE:-http://localhost:8000}"
HR="ska_demo_hr_4mQ8vL2nXc7p"
FINANCE="ska_demo_finance_6kR3wT9bHd1y"
GENERAL="ska_demo_general_8pN5cJ2sWf4a"
REVOKED="ska_demo_revoked_1qZ7eM6uBg3k"

echo "1. Health"
curl -sS "$BASE/healthz"
echo

echo "2. HR can answer annual leave, and the citation is Leave Policy v2"
curl -sS "$BASE/ask" -H "X-API-Key: $HR" -H "Content-Type: application/json" \
  -d '{"question":"How many days of annual leave do employees get?"}'
echo

echo "3. The same question with the general key is the standard refusal"
curl -sS "$BASE/ask" -H "X-API-Key: $GENERAL" -H "Content-Type: application/json" \
  -d '{"question":"How many days of annual leave do employees get?"}'
echo

echo "4. Finance search for salary bands returns no HR document"
curl -sS "$BASE/search" -H "X-API-Key: $FINANCE" -H "Content-Type: application/json" \
  -d '{"query":"salary bands","top_k":5}'
echo

echo "5. A hidden HR section and a made-up section look the same"
curl -sS -D - -o /tmp/ska-hidden.json "$BASE/documents/hr-salary-bands/sections/band-structure" -H "X-API-Key: $FINANCE"
echo
curl -sS -D - -o /tmp/ska-missing.json "$BASE/documents/no-such-doc/sections/no-such-section" -H "X-API-Key: $FINANCE"
echo
cmp /tmp/ska-hidden.json /tmp/ska-missing.json && echo "bodies match"

echo "6. A missing key and a revoked key are both 401"
curl -sS -o /dev/null -w "missing %{http_code}\n" "$BASE/sources"
curl -sS -o /dev/null -w "revoked %{http_code}\n" "$BASE/sources" -H "X-API-Key: $REVOKED"

echo "7. Source counts: general 5, finance 8, hr 8"
curl -sS "$BASE/sources" -H "X-API-Key: $GENERAL" | python3 -c 'import json,sys; print("general", len(json.load(sys.stdin)["documents"]))'
curl -sS "$BASE/sources" -H "X-API-Key: $FINANCE" | python3 -c 'import json,sys; print("finance", len(json.load(sys.stdin)["documents"]))'
curl -sS "$BASE/sources" -H "X-API-Key: $HR" | python3 -c 'import json,sys; print("hr", len(json.load(sys.stdin)["documents"]))'
