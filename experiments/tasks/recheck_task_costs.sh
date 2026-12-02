#!/usr/bin/env bash
# Re-fetch every saved task and compare its cost now with the cost saved when it finished.
#
# Why: the portal's Tasks list showed T1, P2 and P3 at $0.071, $0.090 and $0.210 at 7:12 PM
# (screenshot 22) and at $0.106, $0.149 and $0.383 at 11:36 PM (screenshot 26). This checks
# whether the API's own task record changed too, and by how much per cached input token.
#
# Usage:  experiments/tasks/recheck_task_costs.sh
# Needs:  MOSS_PROJECT_ID and MOSS_PROJECT_KEY exported in this terminal.
# Output: experiments/logs/tasks/recheck_<timestamp>/<test>.json and a comparison table.

set -uo pipefail
: "${MOSS_PROJECT_ID:?export MOSS_PROJECT_ID first}"
: "${MOSS_PROJECT_KEY:?export MOSS_PROJECT_KEY first}"

BASE="${MOSS_BASE_URL:-https://inference.moss.dev/v1}"
AUTH="Authorization: Bearer $MOSS_PROJECT_ID:$MOSS_PROJECT_KEY"
HERE="$(cd "$(dirname "$0")" && pwd)"
TASKS="$HERE/../logs/tasks"
OUT="$TASKS/recheck_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$OUT"

for f in "$TASKS"/*_final.json; do
  name=$(basename "$f" _final.json)
  id=$(python3 -I -c 'import json,sys
try: print(json.load(open(sys.argv[1])).get("id") or "")
except Exception: print("")' "$f")
  [ -n "$id" ] || continue
  curl -s "$BASE/tasks/$id" -H "$AUTH" > "$OUT/$name.json"
done

python3 -I - "$TASKS" "$OUT" <<'PY'
import glob, json, os, sys
tasks, out = sys.argv[1], sys.argv[2]

def cost(d):
    return ((d.get("usage") or {}).get("cost") or {})

rows = []
for path in sorted(glob.glob(os.path.join(out, "*.json"))):
    name = os.path.basename(path)[:-5]
    try:
        now = json.load(open(path))
        saved = json.load(open(os.path.join(tasks, name + "_final.json")))
    except Exception as e:
        print(f"{name}: could not read ({e})")
        continue
    if "error" in now and "id" not in now:
        print(f"{name}: API error {now.get('error')}")
        continue
    s, n = cost(saved), cost(now)
    st, nt = s.get("total_usd") or 0, n.get("total_usd") or 0
    u = now.get("usage") or {}
    cached = u.get("cached_input_tokens") or 0
    per_m = (nt - st) / cached * 1e6 if cached else None
    rows.append((name, st, nt, nt - st, cached, per_m, n))

print("| test | saved total_usd | total_usd now | change | cached input tokens | change per 1M cached | now: model / browser / traffic |")
print("|---|---|---|---|---|---|---|")
for name, st, nt, dlt, cached, per_m, n in rows:
    pm = f"{per_m:.3f}" if per_m is not None else "-"
    parts = " / ".join(str(n.get(k)) for k in ("model_usd", "browser_usd", "traffic_usd"))
    print(f"| {name} | {st:.4f} | {nt:.4f} | {dlt:+.4f} | {cached} | {pm} | {parts} |")
changed = [r for r in rows if abs(r[3]) >= 0.001]
print()
print(f"{len(changed)} of {len(rows)} tasks cost a different amount now than when they finished.")
print(f"Saved under {os.path.relpath(out)}")
PY
