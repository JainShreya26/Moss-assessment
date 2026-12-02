#!/usr/bin/env bash
# Step 1: cheap Inference API checks (well under $0.01 in total).
#
#   A. Response headers on a cache miss vs a cache hit (is a hit flagged?)
#   B. Cache behaviour: X-Moss-Cache: off, and whether temperature 1.0 is cached
#   C. Grounding depth: questions that need 5 or more catalogue items
#   D. Error shapes: bad key, unknown model, unsupported fields, bad index
#
#   E. Follow-ups after the first run (empty input, fixed search tool)
#   F. Cold-start retrieval time (run after 30+ minutes idle)
#
# Usage:  experiments/inference/inf_checks.sh            (runs A to D)
#         experiments/inference/inf_checks.sh E          (or any list of groups, e.g. A C)
# Needs:  MOSS_PROJECT_ID and MOSS_PROJECT_KEY exported in this terminal.
# Output: experiments/logs/inference/chk_<name>{.json,_headers.txt,_meta.txt}

set -uo pipefail
: "${MOSS_PROJECT_ID:?export MOSS_PROJECT_ID first}"
: "${MOSS_PROJECT_KEY:?export MOSS_PROJECT_KEY first}"

BASE="${MOSS_BASE_URL:-https://inference.moss.dev/v1}"
AUTH="Authorization: Bearer $MOSS_PROJECT_ID:$MOSS_PROJECT_KEY"
INDEX="${MOSS_INDEX:-product-search-context}"
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="$HERE/../logs/inference"
mkdir -p "$OUT"
NONCE=$(date +%s)
RUN_GROUPS="${*:-A B C D}"

# call <name> <json body> [extra curl args, e.g. -H "X-Moss-Cache: off"]
call() {
  local name="chk_$1" body="$2"; shift 2
  printf '%s\n' "$body" > "$OUT/${name}_request.json"
  curl -sS -D "$OUT/${name}_headers.txt" -o "$OUT/${name}.json" \
    -w '%{http_code} %{time_starttransfer} %{time_total}' \
    "$BASE/responses" -H "Content-Type: application/json" "$@" -d "$body" \
    > "$OUT/${name}_meta.txt"
  python3 -I "$HERE/_show.py" "$OUT" "$name"
}

want() { case " $RUN_GROUPS " in *" $1 "*) return 0 ;; *) return 1 ;; esac; }

if want A; then
  echo "===== A. Is a reply-cache hit flagged anywhere? ====="
  P="{\"input\":\"Reply with the single word checkpoint-$NONCE and nothing else.\"}"
  call A1_cache_miss "$P" -H "$AUTH"
  sleep 1
  call A2_cache_hit "$P" -H "$AUTH"
  echo ">> Compare the two header files (lines that differ):"
  diff <(tr -d '\r' < "$OUT/chk_A1_cache_miss_headers.txt" | grep -viE '^(date|x-moss-request-id|content-length):' | sort) \
       <(tr -d '\r' < "$OUT/chk_A2_cache_hit_headers.txt"  | grep -viE '^(date|x-moss-request-id|content-length):' | sort) \
    && echo "   (no differences apart from date, request id and length)"
fi

if want B; then
  echo; echo "===== B. Cache rules ====="
  P="{\"input\":\"Reply with the single word checkpoint-$NONCE and nothing else.\"}"
  echo ">> B1: same prompt as A1 with X-Moss-Cache: off (expect normal billed call, input > 0)"
  call B1_cache_off "$P" -H "$AUTH" -H "X-Moss-Cache: off"
  T="{\"temperature\":1.0,\"input\":\"Invent a brand-new two-word name for a coffee shop. Reply with the name only. ($NONCE)\"}"
  echo ">> B2/B3: temperature 1.0 sent twice. If B3 is a cache hit (input 0), random sampling is being cached"
  call B2_temp1_first "$T" -H "$AUTH"
  sleep 1
  call B3_temp1_repeat "$T" -H "$AUTH"
  L="{\"input\":\"reply with the single word checkpoint-$NONCE and nothing else.\"}"
  echo ">> B4: A1's prompt with only the first letter lower-cased (is the cache key exact text?)"
  echo "   Only meaningful when A ran in the same invocation, so A1 is in the cache."
  call B4_case_change "$L" -H "$AUTH"
fi

if want C; then
  echo; echo "===== C. Grounding depth (index: $INDEX) ====="
  echo ">> Watch input tokens: ~430 again means the same small number of results"
  call C1_all_waterproof "{\"input\":\"List every waterproof or rain-related product in your catalogue. Include all of them, not just a few. ($NONCE)\"}" -H "$AUTH" -H "X-Moss-Indexes: $INDEX"
  call C2_rain_kit "{\"input\":\"I am hiking for three days in heavy rain. List every product you sell that would help, I want the complete list. ($NONCE)\"}" -H "$AUTH" -H "X-Moss-Indexes: $INDEX"
  echo ">> C3: same as C2 but with the moss_search tool and the automatic pre-search turned off."
  echo "   Exploratory: if the tool shape is wrong, the error message is the finding."
  call C3_search_tool "{\"input\":\"I am hiking for three days in heavy rain. List every product you sell that would help, I want the complete list. ($NONCE)\",\"tools\":[{\"type\":\"moss_search\"}]}" -H "$AUTH" -H "X-Moss-Indexes: $INDEX" -H "X-Moss-Retrieve: off"
fi

if want D; then
  echo; echo "===== D. Error shapes (all should be rejected, \$0) ====="
  call D1_bad_key '{"input":"hello"}' -H "Authorization: Bearer not-a-project:not-a-key"
  call D2_unknown_model '{"model":"moss/does-not-exist","input":"hello"}' -H "$AUTH"
  call D3_previous_response_id '{"input":"and again?","previous_response_id":"resp_22df5e3aa3414810bbc11e5cf98b8f52"}' -H "$AUTH"
  call D4_instructions_list '{"input":"hello","instructions":["be brief"]}' -H "$AUTH"
  call D5_unknown_field '{"input":"hello","not_a_real_field":1}' -H "$AUTH"
  call D6_missing_index '{"input":"Do you sell hats?"}' -H "$AUTH" -H "X-Moss-Indexes: index-that-does-not-exist"
  call D7_empty_input '{"input":""}' -H "$AUTH"
  echo ">> Compare with the Tasks errors: does code just repeat type? Is there a param field?"
fi

if want E; then
  echo; echo "===== E. Follow-ups from the first run (about \$0.01) ====="
  echo ">> E1 to E3: empty input three times with the cache off. Does the political reply come back every time?"
  call E1_empty_rerun1 '{"input":""}' -H "$AUTH" -H "X-Moss-Cache: off"
  call E2_empty_rerun2 '{"input":""}' -H "$AUTH" -H "X-Moss-Cache: off"
  call E3_empty_rerun3 '{"input":""}' -H "$AUTH" -H "X-Moss-Cache: off"
  echo ">> E4: whitespace only. E5: an empty list. Are these rejected, or answered and billed?"
  call E4_space_input '{"input":" "}' -H "$AUTH" -H "X-Moss-Cache: off"
  call E5_empty_list '{"input":[]}' -H "$AUTH" -H "X-Moss-Cache: off"
  echo ">> E6: the moss_search tool with the indexes field the C3 error asked for. Does it find more than 3 items?"
  call E6_search_tool_fixed "{\"input\":\"I am hiking for three days in heavy rain. List every product you sell that would help, I want the complete list. ($NONCE)\",\"tools\":[{\"type\":\"moss_search\",\"indexes\":[\"$INDEX\"]}]}" -H "$AUTH" -H "X-Moss-Retrieve: off"
fi

if want F; then
  echo; echo "===== F. Cold start: run this FIRST after the index has been idle for 30+ minutes ====="
  echo ">> In step 1, C1 spent 2,298 ms in retrieval and C2 right after it spent 17 ms."
  call F1_cold_$NONCE "{\"input\":\"Do you sell a warm wool hat? ($NONCE)\"}" -H "$AUTH" -H "X-Moss-Indexes: $INDEX"
  call F2_warm_$NONCE "{\"input\":\"Do you sell a fleece hoodie? ($NONCE)\"}" -H "$AUTH" -H "X-Moss-Indexes: $INDEX"
  echo ">> Compare x-moss-retrieve-ms on F1 (cold) and F2 (warm)."
fi

echo; echo "Saved under experiments/logs/inference/chk_*. Request ids are in each *_headers.txt (X-Moss-Request-Id)."
