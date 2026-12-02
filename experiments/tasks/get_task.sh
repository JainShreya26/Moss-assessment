#!/usr/bin/env bash
# Fetch a Moss task once, save it, and print status, error and cost.
# Usage: experiments/tasks/get_task.sh <task-id> [save-name]
set -uo pipefail
ID="${1:?usage: get_task.sh <task-id> [save-name]}"
NAME="${2:-get_${ID}}"
: "${MOSS_PROJECT_ID:?export MOSS_PROJECT_ID first}"
: "${MOSS_PROJECT_KEY:?export MOSS_PROJECT_KEY first}"
OUT="$(cd "$(dirname "$0")" && pwd)/../logs/tasks"
mkdir -p "$OUT"
curl -s "https://inference.moss.dev/v1/tasks/$ID" \
  -H "Authorization: Bearer $MOSS_PROJECT_ID:$MOSS_PROJECT_KEY" > "$OUT/${NAME}.json"
python3 -I -c 'import sys,json
d=json.load(open(sys.argv[1])); c=((d.get("usage") or {}).get("cost") or {})
print("status:", d.get("status"), "| error:", (d.get("error") or {}).get("code"),
      "| cancel_requested:", d.get("cancel_requested"), "| total_usd:", c.get("total_usd"))' "$OUT/${NAME}.json"
echo "saved: experiments/logs/tasks/${NAME}.json"
