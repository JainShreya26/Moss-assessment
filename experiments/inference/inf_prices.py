"""Step 2: which price is actually billed, and do other models also add hidden tokens?

For each model below it sends:
  1. "hello" with no instructions  -> input tokens show any hidden overhead
                                      (fastlane-1 billed 88 for this).
  2. A large prompt (~70K tokens of numbered filler plus a short question)
     -> big enough that a 2x price difference shows up in the Logs charge.

Both calls send X-Moss-Cache: off, and the big prompt starts with a fresh
nonce, so neither the reply cache nor a prompt cache can make them free.

Then it prints the cost you SHOULD be charged under (a) the docs price,
(b) the docs price plus the 20% Moss fee the Pricing page mentions, and
(c) the portal Models page price (screenshot 05). Open Logs & Traces, find
each request id, and see which column the real charge matches.

Usage:  python3 -I experiments/inference/inf_prices.py [--lines 4000] [--models m1,m2]
Cost:   about $0.10 in total with the default size.
Output: experiments/logs/inference/prices_<timestamp>.json and models_list.json
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("MOSS_BASE_URL", "https://inference.moss.dev/v1")

# USD per 1M tokens: (input, cached input, output)
DOCS = {  # docs.moss.dev/docs/inference/models.md, "as of 2026-11-05"
    "moss/fastlane-1": (0.25, 0.03, 1.75),
    "deepseek/deepseek-v4.1-flash-1017": (0.18, 0.0036, 0.72),
    "deepseek/deepseek-v4.1-flash": (0.054, 0.0072, 0.60),
    "minimax/minimax-m3.1-flash": (0.09, 0.009, 0.36),
    "moonshotai/kimi-k3": (0.29, 0.25, 12.96),
}
PORTAL = {  # portal Models page, screenshot 05 (fastlane-1 not on that screenshot)
    "deepseek/deepseek-v4.1-flash-1017": (0.36, 0.0072, 1.44),
    "deepseek/deepseek-v4.1-flash": (0.0612, 0.0216, 0.6804),
    "minimax/minimax-m3.1-flash": (0.18, 0.018, 0.72),
    "moonshotai/kimi-k3": (0.2304, 0.2184, 19.20),
}


def auth():
    pid, key = os.environ.get("MOSS_PROJECT_ID"), os.environ.get("MOSS_PROJECT_KEY")
    if not pid or not key:
        sys.exit("export MOSS_PROJECT_ID and MOSS_PROJECT_KEY first")
    return f"Bearer {pid}:{key}"


def request(method, path, body=None, timeout=300):
    headers = {"Authorization": auth(), "X-Moss-Cache": "off"}
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode()
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.load(r), dict(r.headers), time.time() - t0
    except urllib.error.HTTPError as e:
        raw = e.read().decode(errors="replace")
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = {"raw": raw[:500]}
        return e.code, payload, dict(e.headers), time.time() - t0
    except Exception as e:  # timeouts, connection errors
        return None, {"exception": repr(e)}, {}, time.time() - t0


def cost(usage, price):
    if not usage or not price:
        return None
    cached = (usage.get("input_tokens_details") or {}).get("cached_tokens") or 0
    fresh = (usage.get("input_tokens") or 0) - cached
    out = usage.get("output_tokens") or 0
    return (fresh * price[0] + cached * price[1] + out * price[2]) / 1e6


def money(x):
    return "n/a" if x is None else f"${x:.6f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lines", type=int, default=4000, help="filler lines (~18 tokens each)")
    ap.add_argument("--models", default=",".join(DOCS))
    args = ap.parse_args()

    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "logs", "inference")
    os.makedirs(out_dir, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")

    code, models, _, _ = request("GET", "/models")
    json.dump(models, open(os.path.join(out_dir, "models_list.json"), "w"), indent=2)
    ids = [m.get("id") for m in (models.get("data") or [])] if isinstance(models, dict) else []
    print(f"GET /v1/models -> HTTP {code}, {len(ids)} models")
    sample = (models.get("data") or [{}])[0] if isinstance(models, dict) else {}
    print(f"  fields on one model entry: {sorted(sample)}")
    print("  (if there is a price field, compare it with the docs and portal too)\n")

    filler = "\n".join(
        f"Line {i:05d}: The quick brown fox jumps over the lazy dog near the river bank."
        for i in range(1, args.lines + 1))
    results = []
    for model in args.models.split(","):
        if ids and model not in ids:
            print(f"!! {model} is not in GET /v1/models; trying anyway")
        nonce = f"run-{stamp}-{model}"
        hello = request("POST", "/responses", {"model": model, "input": "hello"})
        big_prompt = (f"Nonce {nonce}. The numbered lines below are filler, ignore them.\n"
                      f"{filler}\n\nNow write about 200 words on why foxes are good jumpers.")
        big = request("POST", "/responses",
                      {"model": model, "input": big_prompt, "max_output_tokens": 2000})
        row = {"model": model}
        for tag, (c, body, hdrs, secs) in (("hello", hello), ("big", big)):
            row[tag] = {
                "http": c, "seconds": round(secs, 2), "id": body.get("id"),
                "usage": body.get("usage"), "error": body.get("error") or body.get("exception"),
                "request_id_header": hdrs.get("X-Moss-Request-Id") or hdrs.get("x-moss-request-id"),
            }
            if c == 200:
                row[tag]["expected_cost"] = {
                    "docs": cost(body.get("usage"), DOCS.get(model)),
                    "docs_plus_20pct": (cost(body.get("usage"), DOCS.get(model)) or 0) * 1.2 or None,
                    "portal": cost(body.get("usage"), PORTAL.get(model)),
                }
        results.append(row)
        h, b = row["hello"], row["big"]
        hu, bu = h.get("usage") or {}, b.get("usage") or {}
        print(f"== {model}")
        print(f"   hello: HTTP {h['http']}, input tokens {hu.get('input_tokens')}, "
              f"output {hu.get('output_tokens')}, id {h['id']}")
        if h.get("error"):
            print(f"   hello error: {h['error']}")
        print(f"   big:   HTTP {b['http']}, input {bu.get('input_tokens')} "
              f"(cached {(bu.get('input_tokens_details') or {}).get('cached_tokens')}), "
              f"output {bu.get('output_tokens')}, {b['seconds']}s, id {b['id']}")
        if b.get("error"):
            print(f"   big error: {b['error']}")
        ec = b.get("expected_cost") or {}
        print(f"   expected charge for big call: docs {money(ec.get('docs'))} | "
              f"docs+20% {money(ec.get('docs_plus_20pct'))} | portal {money(ec.get('portal'))}\n")

    path = os.path.join(out_dir, f"prices_{stamp}.json")
    json.dump(results, open(path, "w"), indent=2)
    print(f"Saved {path}")
    print("Next: open Logs & Traces, find each 'big' id above, and note its Charge.")
    print("Whichever column it matches is the price you are really billed.")


if __name__ == "__main__":
    main()
