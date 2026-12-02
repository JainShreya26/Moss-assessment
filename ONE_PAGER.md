# Moss Inference: work-sample review

I tested Moss as if I were choosing it for a customer-facing agent: every portal page, 43 scripted Inference API calls, 14 OpenAI SDK checks, 12 instruction tests, 11 browser tasks and 3 invalid task creates. The core product is fast, easy to audit and generally honest; its weak spots are input validation, billing consistency and how task outcomes are reported.

## Portal

**What I liked.** Logs & Traces is the strongest page: it shows the model, route, latency, tokens, retrievals and charge for every request, which made the billing checks possible. Task replays are also useful.

**What I did not like.** Models, Usage and Logs disagree on some prices and totals; a Usage chart showed 604K “Inference tokens” where the table row of the same name showed 4.3K, because the chart includes tasks. The Tasks page labels `completed` tasks as Succeeded even when the agent found no answer or Moss's own schema check failed.

**What I would improve first.** Use one pricing and usage source, label what each Usage number includes, mark task cost as pending until traffic is final, and separate “completed,” “verified” and “no answer.”

## Inference API

**What I liked.** Grounded answers were correct and never invented a missing product or price, with a server first token in 88 to 96 ms. Ten OpenAI SDK checks passed, including streaming, structured output, function calling and Chat Completions, and errors were usually actionable.

**What I did not like.** Blank input was accepted and billed all five times; four produced unrelated answers, and one ran to 7,309 output tokens. Fastlane-1 followed a simple language instruction only 3 of 7 times. `moss_search` returned 3 passages per search, not the documented default of 5, and one request ran 11 searches but was logged and billed as 4 retrievals and 868 of its 4,709 input tokens. Vendor-model charges did not consistently match either published price table.

**What I would improve first.** Reject blank input, set a default output limit, test instruction following continuously, fix the search default, and give API usage, logs and invoices one accounting path.

## Tasks API

**What I tested.** 11 tasks: a factual lookup, an impossible goal, schema traps, the minimum budget, cancellation, a two-page comparison, idempotent retries and a page with five hidden prompt-injection instructions.

**What I liked.** The agent was honest and accurate: it found the correct library hours and all three cheapest books (one only on page 2), refused to invent an unavailable number, kept the true answer when a schema pushed for a false one, and followed none of the hidden instructions. Idempotent retries never started a second, billed task.

**What I did not like.** Browser traffic is billed hours after a task ends and is not capped by the budget; across eight rechecked tasks it added 42% of final spend.

**Where I broke it.** Not the agent, which I could not make lie or follow injected text, but its limits and labels: a $0.01 budget ended at $0.0239, a cancelled task ran about 18 more seconds, and four tasks with no answer or a failed schema check still ended `completed`. All three are documented, so this is a design concern.

**Results.** 5 correct answers, 4 trap tasks answered honestly (the impossible goal and three schema traps), 1 task stopped by its budget and 1 cancelled.

Scripts, raw requests and responses, and screenshots: [github.com/JainShreya26/Moss-assessment](https://github.com/JainShreya26/Moss-assessment)

I used Claude (an AI assistant) to write the test scripts, analyse results and organise the evidence README. I ran the tests and wrote this review. Details are in the README under "How I used AI".
