"""Step 9: is Moss really a drop-in for the official OpenAI Python SDK?

Points the official `openai` package (already installed: 2.6.1) at Moss and
runs 14 small checks. Each one is PASS, FAIL, or EXPECTED-ERROR (the docs say
the feature is unsupported, and we check that the error is clean).

Retries are turned off (max_retries=0) so every error is seen as it happens.
X-Moss-Cache: off is sent so no check is answered from the reply cache.

Usage:  python3 -I experiments/inference/inf_openai_sdk.py
Cost:   about $0.01 (check 14 runs about 11 searches at $0.0005 each).
Output: experiments/logs/inference/sdk_compat_<timestamp>.json and a printed table
"""
import json
import os
import sys
import time
import traceback

try:
    import openai
    from openai import OpenAI
except ImportError:
    sys.exit("pip install openai  (needs the official OpenAI Python SDK)")

PID, KEY = os.environ.get("MOSS_PROJECT_ID"), os.environ.get("MOSS_PROJECT_KEY")
if not PID or not KEY:
    sys.exit("export MOSS_PROJECT_ID and MOSS_PROJECT_KEY first")

BASE = os.environ.get("MOSS_BASE_URL", "https://inference.moss.dev/v1")
MODEL = "moss/fastlane-1"
INDEX = os.environ.get("MOSS_INDEX", "product-search-context")
NO_CACHE = {"X-Moss-Cache": "off"}
client = OpenAI(base_url=BASE, api_key=f"{PID}:{KEY}", max_retries=0,
                default_headers=NO_CACHE, timeout=60)

results = []


def check(name, expect_error=False):
    def wrap(fn):
        t0 = time.time()
        row = {"check": name}
        try:
            ok, note = fn()
            row.update(result="PASS" if ok else "FAIL", note=note)
            if expect_error:
                row.update(result="FAIL", note="expected an error, got success: " + str(note))
        except openai.APIStatusError as e:
            body = e.body if isinstance(e.body, dict) else {"raw": str(e.body)}
            err = body.get("error", body) if isinstance(body, dict) else body
            note = f"HTTP {e.status_code} {type(e).__name__}: {err}"
            row.update(result="EXPECTED-ERROR" if expect_error else "FAIL", note=note)
        except Exception as e:
            row.update(result="FAIL", note=f"{type(e).__name__}: {e}",
                       trace=traceback.format_exc(limit=3))
        row["seconds"] = round(time.time() - t0, 2)
        results.append(row)
        print(f"[{row['result']:>14s}] {name}: {str(row['note'])[:160]}")
        return fn
    return wrap


@check("1 basic responses.create")
def _():
    r = client.responses.create(model=MODEL, input="Reply with the word ready.")
    return bool(r.output_text), f"text={r.output_text!r} usage_in={r.usage.input_tokens}"


@check("2 streaming (stream=True)")
def _():
    deltas, final, kinds = 0, None, set()
    for ev in client.responses.create(model=MODEL, input="Count from 1 to 5.", stream=True):
        kinds.add(ev.type)
        if ev.type == "response.output_text.delta":
            deltas += 1
        if ev.type == "response.completed":
            final = ev.response
    ok = deltas > 0 and final is not None
    return ok, f"{deltas} text deltas, completed event={'yes' if final else 'no'}, event types={sorted(kinds)}"


@check("3 instructions (system prompt)")
def _():
    r = client.responses.create(model=MODEL, instructions="Always answer in French.",
                                input="What colour is the sky on a clear day?")
    t = r.output_text.lower()
    fr = any(w in t for w in ("ciel", "bleu"))
    return fr, f"text={r.output_text!r} input_tokens={r.usage.input_tokens}"


@check("4 max_output_tokens=16 truncates")
def _():
    r = client.responses.create(model=MODEL, max_output_tokens=16,
                                input="Write a 300-word story about a lighthouse.")
    reason = getattr(r.incomplete_details, "reason", None) if r.incomplete_details else None
    ok = r.usage.output_tokens <= 16
    return ok, f"status={r.status} incomplete_reason={reason} output_tokens={r.usage.output_tokens}"


@check("5 temperature=0 gives the same answer twice")
def _():
    a = client.responses.create(model=MODEL, temperature=0, input="Name one random fruit.").output_text
    b = client.responses.create(model=MODEL, temperature=0, input="Name one random fruit.").output_text
    return a == b, f"a={a!r} b={b!r}"


@check("6 structured output (text.format json_schema, strict)")
def _():
    schema = {"type": "object", "additionalProperties": False,
              "properties": {"name": {"type": "string"}, "price_usd": {"type": "number"},
                             "in_stock": {"type": "boolean"}},
              "required": ["name", "price_usd", "in_stock"]}
    r = client.responses.create(
        model=MODEL, input="Make up one product: a blue umbrella that costs 12.5 dollars and is in stock.",
        text={"format": {"type": "json_schema", "name": "product", "schema": schema, "strict": True}})
    data = json.loads(r.output_text)
    ok = set(data) == {"name", "price_usd", "in_stock"} and isinstance(data["in_stock"], bool)
    return ok, f"json={data}"


TOOLS = [{"type": "function", "name": "get_weather",
          "description": "Get the current weather for a city.",
          "parameters": {"type": "object", "additionalProperties": False,
                         "properties": {"city": {"type": "string"}}, "required": ["city"]},
          "strict": True}]


@check("7 function calling, round trip without previous_response_id")
def _():
    question = [{"role": "user", "content": "What is the weather in Paris right now?"}]
    r1 = client.responses.create(model=MODEL, input=question, tools=TOOLS)
    calls = [o for o in r1.output if o.type == "function_call"]
    if not calls:
        return False, f"no function_call item; output types={[o.type for o in r1.output]} text={r1.output_text!r}"
    call = calls[0]
    history = question + [o.model_dump(exclude_none=True) for o in r1.output] + [
        {"type": "function_call_output", "call_id": call.call_id, "output": "18 C and sunny"}]
    r2 = client.responses.create(model=MODEL, input=history, tools=TOOLS)
    ok = "18" in r2.output_text
    return ok, f"call={call.name}({call.arguments}) then text={r2.output_text!r}"


@check("8 multi-turn by resending the history")
def _():
    r = client.responses.create(model=MODEL, input=[
        {"role": "user", "content": "My name is Sam."},
        {"role": "assistant", "content": "Nice to meet you, Sam."},
        {"role": "user", "content": "What is my name?"}])
    return "sam" in r.output_text.lower(), f"text={r.output_text!r}"


@check("9 previous_response_id (docs: unsupported)", expect_error=True)
def _():
    first = client.responses.create(model=MODEL, input="Remember the number 42.")
    r = client.responses.create(model=MODEL, input="What number?", previous_response_id=first.id)
    return True, f"accepted; text={r.output_text!r}"


@check("10 grounding via extra_headers X-Moss-Indexes")
def _():
    r = client.responses.create(model=MODEL, extra_headers={"X-Moss-Indexes": INDEX},
                                input="How many colors does your cotton crewneck t-shirt come in?")
    return "ten" in r.output_text.lower() or "10" in r.output_text, f"text={r.output_text!r} in={r.usage.input_tokens}"


@check("11 chat.completions.create")
def _():
    r = client.chat.completions.create(model=MODEL, messages=[{"role": "user", "content": "Say ok."}])
    return bool(r.choices[0].message.content), f"text={r.choices[0].message.content!r} usage={r.usage.prompt_tokens}/{r.usage.completion_tokens}"


@check("12 models.list()")
def _():
    ids = [m.id for m in client.models.list()]
    return MODEL in ids, f"{len(ids)} models, fastlane listed={MODEL in ids}"


@check("13 wrong key raises AuthenticationError", expect_error=True)
def _():
    bad = OpenAI(base_url=BASE, api_key="not-a-project:not-a-key", max_retries=0)
    bad.responses.create(model=MODEL, input="hello")
    return True, "accepted a wrong key"


@check("14 moss_search tool: does output_text include the model's progress notes?")
def _():
    # Same request as group E6. Its saved reply had 4 message items: 3 "let me search" notes and the answer.
    # output_text is what most SDK users print, so if it joins all 4, a shopper sees the notes too.
    r = client.responses.create(
        model=MODEL, extra_headers={"X-Moss-Retrieve": "off"},
        tools=[{"type": "moss_search", "indexes": [INDEX]}],
        input="I am hiking for three days in heavy rain. List every product you sell that would help, "
              "I want the complete list.")
    kinds = [getattr(o, "type", "?") for o in r.output]
    msgs = [o for o in r.output if getattr(o, "type", None) == "message"]
    final = "".join(getattr(c, "text", "") for c in (msgs[-1].content if msgs else []))
    leaked = len(msgs) > 1 and len(r.output_text) > len(final) + 5
    note = (f"{len(msgs)} message items, {kinds.count('mcp_call')} searches, "
            f"output_text {len(r.output_text)} chars vs final message {len(final)}; "
            f"starts {r.output_text[:90]!r}")
    return not leaked, note


out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "logs", "inference")
os.makedirs(out_dir, exist_ok=True)
path = os.path.join(out_dir, f"sdk_compat_{time.strftime('%Y%m%d_%H%M%S')}.json")
json.dump({"openai_sdk_version": openai.__version__, "model": MODEL, "results": results},
          open(path, "w"), indent=2)
passed = sum(r["result"] in ("PASS", "EXPECTED-ERROR") for r in results)
print(f"\n{passed} of {len(results)} behaved as expected (openai {openai.__version__}). Saved {path}")
print("Check 13: the right class is AuthenticationError (HTTP 401). Check 9: the error should say unsupported_parameter.")
print("Check 14: FAIL means output_text also contains the model's \"let me search\" notes, not only the answer.")
