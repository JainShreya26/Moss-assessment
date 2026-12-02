"""Print a one-line summary of a saved Moss Inference response.

Usage: python3 -I experiments/inference/_show.py <dir> <name>
Reads <dir>/<name>.json, <dir>/<name>_headers.txt and <dir>/<name>_meta.txt
(the files inf_checks.sh writes) and prints status, tokens, error and the
interesting response headers.
"""
import json
import sys

d, name = sys.argv[1], sys.argv[2]
base = f"{d}/{name}"

meta = open(f"{base}_meta.txt").read().split()
code, first_byte, total = (meta + ["?", "?", "?"])[:3]

try:
    body = json.load(open(f"{base}.json"))
except Exception:
    body = {}

headers = {}
try:
    for line in open(f"{base}_headers.txt", encoding="utf-8", errors="replace"):
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()
except FileNotFoundError:
    pass

keep = {k: v for k, v in headers.items()
        if k.startswith("x-moss") or k.startswith("x-ratelimit") or k in
        ("retry-after", "x-should-retry", "age", "x-cache", "cf-cache-status")}

u = body.get("usage") or {}
err = body.get("error") or {}
text = ""
for item in body.get("output") or []:
    for c in item.get("content") or []:
        text += c.get("text") or ""
types = [i.get("type") for i in body.get("output") or []]

print(f"--- {name}: HTTP {code}  first byte {first_byte}s  total {total}s")
if err:
    print(f"    error: type={err.get('type')} code={err.get('code')} "
          f"param={err.get('param', '(no param field)')}")
    print(f"    message: {err.get('message')}")
if u:
    print(f"    tokens in={u.get('input_tokens')} "
          f"cached={(u.get('input_tokens_details') or {}).get('cached_tokens')} "
          f"out={u.get('output_tokens')}  output items={types}")
if text:
    print(f"    text: {text[:300]!r}")
print(f"    headers: {keep if keep else '(no x-moss / rate-limit headers)'}")
