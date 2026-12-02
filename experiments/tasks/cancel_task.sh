#!/usr/bin/env bash
# Cancel a Moss task and save the response.
# Usage: experiments/tasks/cancel_task.sh <task-id>
set -uo pipefail
ID="${1:?usage: cancel_task.sh <task-id>}"
: "${MOSS_PROJECT_ID:?export MOSS_PROJECT_ID first}"
: "${MOSS_PROJECT_KEY:?export MOSS_PROJECT_KEY first}"
OUT="$(cd "$(dirname "$0")" && pwd)/../logs/tasks"
mkdir -p "$OUT"
curl -s -w '\nHTTP %{http_code}\n' -X POST "https://inference.moss.dev/v1/tasks/$ID/cancel" \
  -H "Authorization: Bearer $MOSS_PROJECT_ID:$MOSS_PROJECT_KEY" | tee "$OUT/cancel_${ID}.txt"
