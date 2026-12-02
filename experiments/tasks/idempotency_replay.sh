#!/usr/bin/env bash
# Idempotency check for the Tasks API. Run it AFTER a task that was created with
#   IDEMPOTENCY_KEY=<key> experiments/tasks/run_task.sh <name> '<body>'
#
# It sends two more creates with the same Idempotency-Key:
#   1. the identical body      -> docs: same task id back, header Idempotent-Replayed: true, no new task
#   2. a slightly changed body -> docs: HTTP 422 idempotency_key_reused, no new task
# If either one creates a NEW task id, that is a bug (a retry would double-bill).
#
# Usage:  experiments/tasks/idempotency_replay.sh <name>
set -uo pipefail
NAME="${1:?usage: idempotency_replay.sh <name-used-with-run_task.sh>}"
: "${MOSS_PROJECT_ID:?export MOSS_PROJECT_ID first}"
: "${MOSS_PROJECT_KEY:?export MOSS_PROJECT_KEY first}"
HERE="$(cd "$(dirname "$0")" && pwd)"
DIR="$HERE/../logs/tasks"
KEY=$(cat "$DIR/${NAME}_idempotency_key.txt") || { echo "No idempotency key saved for $NAME"; exit 1; }
BODY=$(cat "$DIR/${NAME}_request.json")
ORIG=$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1])).get("id"))' "$DIR/${NAME}_create.json")
URL="${MOSS_BASE_URL:-https://inference.moss.dev/v1}/tasks"
AUTH="Authorization: Bearer $MOSS_PROJECT_ID:$MOSS_PROJECT_KEY"

# Changed body: same goal, budget lowered to 0.02 so that IF it wrongly starts a task, it stays cheap.
BODY2=$(printf '%s' "$BODY" | python3 -I -c 'import json,sys
b=json.load(sys.stdin); b.setdefault("limits",{})["max_cost_usd"]=0.02; print(json.dumps(b))')

for VARIANT in same changed; do
  if [ "$VARIANT" = same ]; then B="$BODY"; else B="$BODY2"; fi
  curl -s -D "$DIR/${NAME}_replay_${VARIANT}_headers.txt" -o "$DIR/${NAME}_replay_${VARIANT}.json" \
    -w '%{http_code}' "$URL" -H "$AUTH" -H "Content-Type: application/json" \
    -H "Idempotency-Key: $KEY" -d "$B" > "$DIR/${NAME}_replay_${VARIANT}_http_code.txt"
  python3 -I - "$DIR" "$NAME" "$VARIANT" "$ORIG" <<'PY'
import json, sys
d, name, variant, orig = sys.argv[1:]
code = open(f"{d}/{name}_replay_{variant}_http_code.txt").read().strip()
body = json.load(open(f"{d}/{name}_replay_{variant}.json"))
hdrs = {l.split(":", 1)[0].strip().lower(): l.split(":", 1)[1].strip()
        for l in open(f"{d}/{name}_replay_{variant}_headers.txt") if ":" in l}
rid = body.get("id")
print(f"--- {variant} body: HTTP {code}, task id {rid}, Idempotent-Replayed: {hdrs.get('idempotent-replayed')}")
if body.get("error"):
    print(f"    error: {body['error']}")
if variant == "same":
    print("    PASS: same task returned" if rid == orig else
          f"    BUG?: original was {orig}, got a different id. Cancel it: experiments/tasks/cancel_task.sh {rid}")
else:
    if rid and rid != orig:
        print(f"    BUG: a new task was started. Cancel it now: experiments/tasks/cancel_task.sh {rid}")
    elif code == "422":
        print("    PASS: rejected with 422 as documented")
    else:
        print("    UNEXPECTED: check the saved response")
PY
done
echo "Saved experiments/logs/tasks/${NAME}_replay_*"
