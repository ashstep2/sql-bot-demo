# My Approach to This Assignment

## Quick Reference: Commands

```bash
# Dataset setup (creates all 3 datasets: full, quick, multi-turn)
uv run python eval.py --setup

# Run evals
uv run python eval.py --quick           # fast iteration loop (5)
uv run python eval.py                   # full benchmark run (21)

# Workflow: change agent → re-run → compare
# 1. Edit agent_config.py (prompt, tool descriptions, experiment prefix)
# 2. uv run python eval.py --quick
# 3. Compare experiments in UI
```

---

**Side Note:** I usually work in TypeScript; less familiar with Python.

## Phase 1: Understand the Agent

Before writing any evals, I ran the agent (CLI) to build intuition:
- Asked questions across each tool to understand what's in the DB
- Tested edge cases by hand (artists not in DB, invalid customer IDs, misspellings)

**Key insight:** Manual exploration before writing evals builds intuition for test cases.

## Phase 2: Build the Eval Dataset

**My process for each new test case:**
1. Pick a tool or use case to test
2. Get baseline info — run the agent, see what the DB returns
3. Write the test case in `eval_dataset.py`
4. Aim for coverage across: happy path, edge cases, missing data

**I organized tests into 7 categories:**
- Tool-specific happy paths (one per tool)
- No-tool tests (agent should respond without calling any tool)
- Edge cases (missing data, hallucination, invalid input)
- Input quality (misspellings, fuzzy matching)

21 single-turn test cases, plus a quick suite of 5 cases for fast iteration, plus 3 multi-turn conversation tests.

## Phase 3: Build the Eval Pipeline

**5 evaluators, layered from simple to complex:**

| Evaluator | Type | What it checks |
|---|---|---|
| `correct_tool_called` | Heuristic | Did the agent route to the right tool? |
| `answer_contains_reference` | Heuristic | Does the output contain expected data? |
| `custom_quality_judge` | LLM-as-judge (custom) | Music store-specific quality criteria |
| `correctness_judge` | LLM-as-judge (prebuilt) | General correctness vs. reference |
| `hallucination_judge` | LLM-as-judge (prebuilt) | Did the agent fabricate information? |

Plus a **summary evaluator** (`overall_pass_rate`) that runs once across all test cases.

**Design decision:** Heuristic evaluators are fast & deterministic. LLM judges catch nuance but cost tokens and add latency. Layering both = speed + depth.

## Phase 4: Extract Config for Fast Iteration

I pulled all tunable levers into `agent_config.py` so I can change the agent and re-run evals without touching core logic:

- **System prompt** (broken into ROLE, TOOL_ROUTING_INSTRUCTIONS, GUARDRAILS)
- **Tool descriptions** (what the LLM reads to decide which tool to call)
- **Model name + temperature**
- **Eval judge model** (separate from the agent model)
- **Experiment prefix** (version tag for each run in LangSmith)

**Why this matters:** Easier to iterate

## Phase 5: The Change -> Eval -> Compare Loop

```
uv run python eval.py --setup --quick   # dataset
uv run python eval.py --quick
```

## Interesting Findings

### 1. Hallucination from training data
The agent hallucinated answers using its own knowledge instead of the database:

> **Me:** Who sang the song All of the Lights?
> **Agent:** The song "All of the Lights" is performed by Kanye West.

> **Me:** Do you have the song All of the Lights?
> **Agent:** I couldn't find the song "All of the Lights" in our catalog.

Phrasing changes resulted in bypassing the tool. This led me to add the template `hallucination_judge` evaluator.

### 2. Tests that test multiple things at once
A misspelling test like "mellaticia songs" is actually testing two things: can the LLM correct the spelling, AND can the SQL find results? The LLM corrects to "Metallica" before calling the tool, so the test passes.

### 3. Conflicting prompt layers override each other
The agent was told "ALWAYS make sure you have the customer ID before invoking this." When a user said "What's the email for Customer 1?", the agent asked *again* for the customer ID instead of recognizing "1" as the ID.

**First fix attempt:** I updated `TOOL_ROUTING_INSTRUCTIONS` in the system prompt to say "treat customer numbers as the ID." Re-ran the eval — still failing. The agent was still refusing to call the tool.

**Root cause:** The tool description also said "ALWAYS make sure you have the customer ID before invoking this." The system prompt said to move forward; the tool description said to wait. The tool description won because it's the last thing the LLM reads right when deciding whether to call the tool (closer to the decision point).

**Debugging rule for agent tool-routing issues:**
1. Look at the output — did the tool get called or not?
2. If not, check **both** the system prompt AND the tool description for conflicting signals
3. The instruction closest to the decision point (tool description) will likely be followed.

**Takeaway:** When prompts live in multiple layers (system prompt, tool descriptions, guardrails), they can silently conflict. Evals catch the symptom.

### 4. Context plumbing for hallucination detection
The prebuilt `HALLUCINATION_PROMPT` requires a `{context}` variable, but `client.evaluate()` only passes `inputs`, `outputs`, and `reference_outputs`. I created a wrapper that extracts tool results from the agent's messages and passes them as context to the judge. This is the intended pattern per openevals' documentation.

### 5. SQL injection from user input
Asking "who sings It's Electric?" crashed the agent — the apostrophe in "It's" broke the SQL query. All four tools injected user input directly into SQL (`f"...LIKE '%{song_title}%'"`). Fixed by switching to parameterized queries (`parameters={"title": f"%{song_title}%"}`). Bug fix + security fix in prod use cases.

### 6. Rate limits shape eval design
Constant 429 errors. Two decisions: (a) the `--quick` flag for a 5-case fast loop, and (b) using `gpt-4o-mini` for judges during iteration.

### 7. Phrasing variation bypasses prompt guardrails
"What albums does Taylor Swift have?" triggered the tool correctly and returned "not found." But "what taylor swift albums are there" (same intent, different phrasing) bypassed the tool and the agent answered from training data (not ideal).

**Fix:** Added a mandatory tool usage rule to GUARDRAILS: "For ANY question about artists, albums, songs, or customers, ALWAYS use a tool." Previous guardrails were reactive (only kicked in after empty results). This makes tool usage proactive.

### 8. Multi-turn conversations test what single-turn can't
All initial tests were single-turn: one message in, one response out. Real customer interactions involve follow-ups ("Can you get my customer info?" → "It's 1").

Added a few multiturn test. This tests whether the agent can ask the right follow-up questions and carry context (e.g., "they" = AC/DC from the previous turn).

## Levers for Improving the Agent

| Lever | File | Impact |
|---|---|---|
| System prompt | `agent_config.py` | Behavior, guardrails, routing |
| Tool descriptions | `agent_config.py` | Which tool gets called |
| SQL queries | `agent.py` | What data comes back |
| Tool functions | `agent.py` | Pre/post-processing of results |
| Model | `agent_config.py` | Capability vs. cost/speed |
