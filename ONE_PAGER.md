# Moss Inference: work-sample review

I tested Moss as if I were deciding whether to put it behind a customer-facing agent: every portal page, 43 scripted Inference API calls, 14 OpenAI SDK checks, 12 instruction tests, 11 browser tasks and 3 invalid task creates. The core product is fast, inspectable and generally honest. Its weakest areas are input validation, usage and pricing consistency, and task status semantics.

## Portal

**What I liked.** Logs & Traces is the strongest part of the portal. It shows the model, route, latency, tokens, retrievals and charge for each request, which made the billing checks possible. Playground timing and task replays are also useful.

**What I did not like.** Models, Usage and Logs do not always agree on prices or totals. Task costs can rise hours after completion when traffic is added, with no pending indicator. The Tasks page also labels `completed` tasks as Succeeded when the agent could not verify an answer or Moss's own schema check failed.

**What I would improve first.** Use one pricing and usage source, mark task cost as pending until traffic is final, and separate “completed,” “verified” and “no answer.”

## Inference API

**What I liked.** Grounded answers were correct and did not invent a missing product or price. Three grounded streaming calls produced a server first token in 88 to 96 ms. Ten OpenAI SDK checks passed, including streaming, structured output, function calling, multi-turn input and Chat Completions. Errors were usually actionable.

**What I did not like.** Blank input was accepted and billed all five times; four produced unrelated answers, and one ran to 7,309 output tokens. Fastlane-1 followed a simple language instruction only 3 of 7 times. One search-tool request disagreed with portal usage, and observed vendor-model charges did not consistently match either published price table.

**What I would improve first.** Reject blank input, set a safe default output limit, test instruction following continuously, and give API usage, portal logs and invoices one accounting path.

## Tasks API

**What I tested and found.** I tested factual lookup, an impossible goal, schema traps, minimum budget, cancellation, a two-page comparison, idempotent retries and five prompt-injection canaries. The agent found the correct library hours and all three books, refused to invent an unavailable number, preserved the truth when a schema pushed it toward a false answer, and replayed an idempotent request safely. None of the five canary phrases appeared in either of two answers. The weaknesses were control semantics. Each behaves as documented, so the concern is the design, not a defect: a $0.01 budget ended at $0.0239, cancellation took about 18 seconds to stop, and schema failures still ended `completed`. Across eight rechecked tasks, browser traffic, which the budget does not cap, added 42% of final spend several hours later.

**What I would improve first.** Add `no_answer` and `schema_mismatch` outcomes, exclude them from success rate, warn when a budget cannot cover one step, and show current and pending cost.

Full scripts, saved requests and responses, and screenshots: [github.com/JainShreya26/Moss-assessment](https://github.com/JainShreya26/Moss-assessment)
