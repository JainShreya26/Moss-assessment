#!/usr/bin/env bash
# Create a Moss task, poll it until it ends, and save every response.
#
# Usage:  experiments/tasks/run_task.sh <test-name> '<json request body>'
# Needs:  MOSS_PROJECT_ID and MOSS_PROJECT_KEY exported in this terminal.
# Output: experiments/logs/tasks/<test-name>_{request,create,final}.json and a short summary.

set -uo pipefail

NAME="${1:?usage: run_task.sh <test-name> '<json body>'}"
BODY="${2:?usage: run_task.sh <test-name> '<json body>'}"
: "${MOSS_PROJECT_ID:?export MOSS_PROJECT_ID first}"
: "${MOSS_PROJECT_KEY:?export MOSS_PROJECT_KEY first}"

BASE="${MOSS_BASE_URL:-https://inference.moss.dev/v1}"
AUTH="Authorization: Bearer $MOSS_PROJECT_ID:$MOSS_PROJECT_KEY"
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$HERE/../logs/tasks"
mkdir -p "$OUT"

printf '%s\n' "$BODY" > "$OUT/${NAME}_request.json"
START=$(date +%s)

# 1. Create the task (set IDEMPOTENCY_KEY=... before the command to send an Idempotency-Key header)
EXTRA=()
if [ -n "${IDEMPOTENCY_KEY:-}" ]; then
  EXTRA=(-H "Idempotency-Key: $IDEMPOTENCY_KEY")
  printf '%s\n' "$IDEMPOTENCY_KEY" > "$OUT/${NAME}_idempotency_key.txt"
fi
RAW=$(curl -s -D "$OUT/${NAME}_create_headers.txt" -w '\n%{http_code}' "$BASE/tasks" -H "$AUTH" \
  -H "Content-Type: application/json" ${EXTRA[@]+"${EXTRA[@]}"} -d "$BODY")
CODE=$(printf '%s\n' "$RAW" | tail -n 1)
JSON=$(printf '%s\n' "$RAW" | sed '$d')
printf '%s\n' "$JSON" > "$OUT/${NAME}_create.json"
printf '%s\n' "$CODE" > "$OUT/${NAME}_create_http_code.txt"
echo "Create: HTTP $CODE"

ID=$(printf '%s' "$JSON" | python3 -I -c 'import sys,json
try: print(json.load(sys.stdin).get("id") or "")
except Exception: print("")')

if [ -z "$ID" ]; then
  echo "No task was created. Response body:"
  printf '%s\n' "$JSON"
  exit 0
fi
echo "Task id: $ID"
echo "(Ctrl+C stops watching; the task keeps running. Cancel it with experiments/tasks/cancel_task.sh $ID)"

# 2. Poll every 10 s until completed, failed or cancelled
while true; do
  sleep 10
  FINAL=$(curl -s "$BASE/tasks/$ID" -H "$AUTH")
  LINE=$(printf '%s' "$FINAL" | python3 -I -c 'import sys,json
try:
    d=json.load(sys.stdin); c=((d.get("usage") or {}).get("cost") or {})
    print(d.get("status"), c.get("total_usd"))
except Exception: print("unreadable None")')
  STATUS=${LINE%% *}
  echo "$(( $(date +%s) - START ))s  status=$STATUS  cost_so_far=\$${LINE#* }"
  case "$STATUS" in completed|failed|cancelled) break ;; esac
done

printf '%s\n' "$FINAL" > "$OUT/${NAME}_final.json"
ELAPSED=$(( $(date +%s) - START ))

# 3. Summary
printf '%s' "$FINAL" | python3 -I -c 'import sys,json
d=json.load(sys.stdin)
r=d.get("result") or {}; e=d.get("error") or {}; v=d.get("verification") or {}
c=((d.get("usage") or {}).get("cost") or {})
print("---- SUMMARY ----")
print("status:      ", d.get("status"))
print("model:       ", d.get("model"))
print("error code:  ", e.get("code"))
print("cost (USD):  ", {k: c.get(k) for k in ("model_usd","browser_usd","traffic_usd","total_usd")})
print("limits:      ", d.get("limits"), "| effort:", d.get("effort"))
print("schema pass: ", v.get("passed"), "| method:", v.get("method"), "| problems:", v.get("problems"))
if r.get("output") is not None: print("output json: ", json.dumps(r.get("output"))[:800])
print("answer:      ", (r.get("output_text") or "")[:800])'
echo "wall time:    ${ELAPSED}s (includes up to 10 s polling delay)"
echo "saved:        experiments/logs/tasks/${NAME}_final.json"
