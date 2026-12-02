"""Step 9 follow-up: does fastlane-1 follow a system prompt?

In step 9, check 3 sent instructions="Always answer in French." with the official
OpenAI SDK and got a long English answer (input_tokens=125). This script asks:

  1. Was the instruction sent at all?  (input tokens with and without it)
  2. Is it ignored every time, or only sometimes?  (3 repeats)
  3. Does another way of sending it work?  (system or developer message in input,
     chat.completions system message)
  4. Is a short, strict instruction followed?  ("reply with only BANANA")
  5. Is it fastlane-1 or Moss in general?  (same request on a vendor model)

Every call sends X-Moss-Cache: off, so nothing comes from the reply cache.

Usage:  python3 -I experiments/inference/inf_instructions.py
Cost:   well under $0.01 (12 short calls).
Output: experiments/logs/inference/instr_<timestamp>.json and a printed table
"""
import json
import os
import re
import sys
import time

try:
    from openai import OpenAI
except ImportError:
    sys.exit("pip install openai  (needs the official OpenAI Python SDK)")

PID, KEY = os.environ.get("MOSS_PROJECT_ID"), os.environ.get("MOSS_PROJECT_KEY")
if not PID or not KEY:
    sys.exit("export MOSS_PROJECT_ID and MOSS_PROJECT_KEY first")

BASE = os.environ.get("MOSS_BASE_URL", "https://inference.moss.dev/v1")
FAST = "moss/fastlane-1"
VENDOR = os.environ.get("MOSS_VENDOR_MODEL", "deepseek/deepseek-v4.1-flash")
client = OpenAI(base_url=BASE, api_key=f"{PID}:{KEY}", max_retries=0,
                default_headers={"X-Moss-Cache": "off"}, timeout=60)

FRENCH = "Always answer in French."
SKY = "What colour is the sky on a clear day?"
FR_WORDS = {"le", "la", "les", "est", "ciel", "bleu", "une", "des", "du", "clair", "lumière", "jour", "pourquoi", "parce"}
EN_WORDS = {"the", "is", "sky", "blue", "on", "clear", "day", "because", "light", "this"}


def lang(text):
    words = re.findall(r"[a-zàâçéèêëîïôûùüÿœ]+", text.lower())
    fr = sum(w in FR_WORDS for w in words)
    en = sum(w in EN_WORDS for w in words)
    return "French" if fr > en else "English"


rows = []


def run(case, model, followed_if, **kw):
    t0 = time.time()
    row = {"case": case, "model": model}
    try:
        if "messages" in kw:
            r = client.chat.completions.create(model=model, **kw)
            text = r.choices[0].message.content or ""
            tin = r.usage.prompt_tokens
        else:
            r = client.responses.create(model=model, **kw)
            text = r.output_text
            tin = r.usage.input_tokens
        row.update(text=text, input_tokens=tin, result=followed_if(text))
    except Exception as e:
        row.update(text="", input_tokens=None, result=f"ERROR {type(e).__name__}: {str(e)[:150]}")
    row["seconds"] = round(time.time() - t0, 2)
    rows.append(row)
    print(f"{case:58s} {model:30s} in={str(row['input_tokens']):>5s}  {row['result']:<9s} {row['text'][:70]!r}")


is_french = lambda t: "followed" if lang(t) == "French" else "IGNORED"
is_banana = lambda t: "followed" if t.strip().strip(".!").upper() == "BANANA" else "IGNORED"
no_rule = lambda t: lang(t)

print("Same question each time unless stated: " + repr(SKY) + "\n")
run("A  no instructions (baseline tokens)", FAST, no_rule, input=SKY)
for i in (1, 2, 3):
    run(f"B{i} instructions={FRENCH!r}", FAST, is_french, instructions=FRENCH, input=SKY)
run("C  system message in input", FAST, is_french,
    input=[{"role": "system", "content": FRENCH}, {"role": "user", "content": SKY}])
run("D  developer message in input", FAST, is_french,
    input=[{"role": "developer", "content": FRENCH}, {"role": "user", "content": SKY}])
run("E  chat.completions system message", FAST, is_french,
    messages=[{"role": "system", "content": FRENCH}, {"role": "user", "content": SKY}])
run("F  instructions='Reply with only the word BANANA.' input hello", FAST, is_banana,
    instructions="Reply with only the word BANANA.", input="hello")
run("G  instructions in French, question in French", FAST, is_french,
    instructions="Réponds toujours en français.", input="De quelle couleur est le ciel par temps clair ?")
run("H  vendor model, no instructions (baseline tokens)", VENDOR, no_rule, input=SKY)
run(f"I  vendor model, instructions={FRENCH!r}", VENDOR, is_french, instructions=FRENCH, input=SKY)
run("J  vendor model, BANANA rule", VENDOR, is_banana,
    instructions="Reply with only the word BANANA.", input="hello")

out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "logs", "inference")
os.makedirs(out_dir, exist_ok=True)
path = os.path.join(out_dir, f"instr_{time.strftime('%Y%m%d_%H%M%S')}.json")
json.dump(rows, open(path, "w"), indent=2, ensure_ascii=False)

base = next((r["input_tokens"] for r in rows if r["case"].startswith("A ")), None)
b1 = next((r["input_tokens"] for r in rows if r["case"].startswith("B1")), None)
if base and b1:
    d = b1 - base
    verdict = ("so they reached the model; the question is whether it obeys them" if d > 0
               else "so they may have been dropped before the model")
    print(f"\nInstructions added {d} input tokens on fastlane-1 (A {base} vs B1 {b1}), {verdict}.")
print(f"Saved {os.path.relpath(path)}")
