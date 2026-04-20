# My Changelog — Agent Improvements 

Track of changes to improve agent performance.

## Summary

- **v6** — Narrowed `check_for_songs` from `SELECT *` to `SELECT Name, Composer`
- **v5** — Added mandatory tool usage guardrail to prevent phrasing-dependent bypasses
- **v4** — Multi-turn conversation tests (follow-ups, clarifications, context carryover)
- **v3** — Scoped "not found" language to "our database" + fixed SQL injection in all 4 tools
- **v2** — Added hallucination guardrail + fixed customer ID recognition + split prompt into 4 components
- **v1** — Baseline agent + eval infrastructure 

---

## v6 Cleaner SQL Output

**1. Narrowed check_for_songs query** (`agent.py`)
- Changed: `SELECT *` -> `SELECT Name, Composer`
- **Why:** Since it was taking time for evals to run, I figured we only need very relevant information. Plus, less tokens.

---

## v5 Mandatory Tool Usage + Phrasing Variation Test

**1. Mandatory tool usage guardrail** 
- Added: "For ANY question about artists, albums, songs, or customers, ALWAYS use a tool to look it up. Never answer from your own knowledge, even if you think you know the answer."
- **Why:** Discovered that "What albums does Taylor Swift have?" triggered the tool correctly, but "what taylor swift albums are there" bypassed the tool entirely and hallucinated from training data. 


**2. Simplified tool description for get_customer_info** (`agent_config.py`)
- Simplified original prompt: "Look up customer info by their numeric ID."
- **Why:** Keeping tool descriptions simple. Priotirize having routing logic live in TOOL_ROUTING_INSTRUCTIONS - single source of truth, avoiding prompt layer conflicts.


---

## v4 Multi-Turn Conversation Tests

**1. Added multi-turn target function** 
(`eval.py` - `run_agent_multi_turn()` 

**2. Added multi-turn test cases** (`eval_dataset.py`)

**3. Added --multi CLI flag** (`eval.py`)


### Why multi-turn matters:
- Prev tests were single-turn

---

## v3 - Improved Empty Results Messaging + SQL Safety

**1. Improved EDGE_CASES guardrail - scoped language** (`agent_config.py`)
- To: "tell the customer the item was not found in our proprietary database. Clarify that it may still exist but is not in our catalog."
- Added: partial results handling — "if a tool returns only some results, mention that more results may exist"
- **Why:** The hallucination judge was scoring "couldn't find Taylor Swift" as a hallucination because the judge knows Taylor Swift exists. By scoping the response to "our proprietary database," the agent makes a factual claim and will likely pass the test (good for eval scores and customer experience).

**2. Fixed SQL injection vulnerability in all 4 tools** (`agent.py`)
- Update: Parameterized queries
- **Why:** Apostrophes in input (e.g., "It's Electric") crashed the agent with `sqlite3.OperationalError: near "s": syntax error`.

---

## v2 Prompt Fixes (Customer ID + Hallucination Guardrail)

**1. Added EDGE_CASES guardrail** (`agent_config.py`)
- Added: "If a tool returns empty results, tell the customer the item was not found. NEVER use your own knowledge to answer. Only use data returned by the tools."
- **Why:** Agent was hallucinating Taylor Swift albums from training data when the DB returned empty results.

**2. Updated TOOL_ROUTING_INSTRUCTIONS for customer ID** (`agent_config.py`)
- Added: "If the user mentions a customer number, treat that as the customer ID. Only ask if none is provided at all." (Removed an "always ask for ID" note)
- Added: Customer ID range validation (1-5).
- **Why:** Agent was asking "what's your customer ID?" when user said "Customer 1".

**3. Updated get_customer_info tool description** (`agent_config.py`)
- To: "Look up customer info given their ID. If you have it, call the tool. If you don't have it, ask the user to provide it."
- **Why:** Tool description was conflicting with system prompt. Tool description is closer to the decision point -> overriding the routing instructions. 

### System prompt structure change:
- Split into 4 components: `ROLE`, `TOOL_ROUTING_INSTRUCTIONS`, `GUARDRAILS`, `EDGE_CASES`
- Updated `SYSTEM_PROMPT`
- Each component is independently editable

---

## v1  Baseline

Original agent as provided, with eval infrastructure added:
- eval.py, eval_dataset.py, agent_config.py created
- 21 test cases across 7 categories
- 5 evaluators (2 heuristic + 3 LLM-as-judge) + 1 summary evaluator
- Quick suite (5 cases) for fast iteration
- **Baseline scores:** overall_pass_rate = 0.60 (3/5 quick tests passing)
