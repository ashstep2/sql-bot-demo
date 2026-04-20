# System Architecture

## File Structure

```
sql-support-bot/
  agent_config.py      # All tunable levers (prompt, model, tool descriptions, experiment prefix)
  agent.py             # Agent + tools + SQL queries
  eval_dataset.py      # Data in JSON
  eval.py              # Eval pipeline (target functions, evaluators)
  README.md            # Process walkthrough + findings
  ARCHITECTURE.md      # This
  CHANGELOG.md         # Iteration history — what changed per version + eval results
```

## Agent Architecture

```
                              agent_config.py
          ┌──────────────────────┬───────────────────────────┐
          |                      |                           |
    SYSTEM_PROMPT          TOOL_DESCRIPTIONS           MODEL_SETTINGS
    ┌──────────────────┐   (attached per-tool          gpt-4o-mini
    | 1. ROLE          |    via @tool decorator)        temperature: 0
    | 2. ROUTING       |
    | 3. GUARDRAILS    |
    | 4. EDGE_CASES    |
    └────────┬─────────┘
             |
             v
User ────> DeepAgent ────> decides which tool to call (or none)
             |                          |
             v                          v
        Direct response         ┌───────────────────────────────────┐
        (no tool needed)        |  get_albums_by_artist(artist)     |
                                |  get_tracks_by_artist(artist)     |
                                |  check_for_songs(song_title)      |
                                |  get_customer_info(customer_id)   |
                                └───────────────┬───────────────────┘
                                                |
                                          parameterized SQL
                                                |
                                                v
                                    ┌───────────────────────┐
                                    |   Chinook  DB         |
                                    └───────────────────────┘
```

## System Prompt Layers

The LLM reads instructions from multiple layers. **Order matters — conflicts between layers cause bugs.**

```
Layer 1: ROLE                    "You are a helpful customer service representative..."
Layer 2: TOOL_ROUTING_INSTRUCTIONS    When to use each tool, customer ID handling
Layer 3: GUARDRAILS              Politeness, ask for info before calling tools
Layer 4: EDGE_CASES              Empty results handling, no hallucination rule
Layer 5: TOOL_DESCRIPTIONS       Attached directly to each tool via @tool(description=...)
         ^^^^^^^^^^^^^^^^^
         This layer is closest to the tool-call decision —
         it can override instructions from layers 1-4
```

## Eval Infrastructure

```
eval_dataset.py                          eval.py
┌─────────────────────┐          ┌──────────────────────────────────┐
|  7 test categories  |          |  Two target functions:           |
|  ─────────────────  |          |                                  |
|  ALBUM_TESTS        |          |  run_agent (single-turn)         |
|  TRACK_TESTS        |          |    - invokes agent with 1 msg    |
|  SONG_SEARCH_TESTS  |          |    - extracts output + context   |
|  CUSTOMER_TESTS     |          |                                  |
|  NO_TOOL_TESTS      |          |  run_agent_multi_turn            |
|  EDGE_CASE_TESTS    |          |    - sends N messages in sequence|
| INPUT_QUALITY_TESTS |          |    - preserves conversation      |
|  ─────────────────  |          |      history between turns       |
|  21 single-turn     |          └──────────────┬───────────────────┘
|   3 multi-turn      |  ──────>                |
|   5 quick cases     |          ┌──────────────v───────────────────┐
└─────────────────────┘          |  client.evaluate()               |
                                 |    data = dataset                |
                                 |    evaluators = [5 evaluators]   |
                                 |    summary_evaluators = [1]      |
                                 └──────────────┬───────────────────┘
                                                |
                                                v
                                 ┌─────────────────────────────────┐
                                 |  LangSmith Dashboard             |
                                 |    - per-case scores             |
                                 |    - experiment comparison       |
                                 |    - overall_pass_rate           |
                                 └──────────────────────────────────┘
```

## Evaluator Stack

Layered from fast/cheap to slow/expensive:

```
┌─────────────────────────────────────────────────────────────────┐
|  HEURISTIC (deterministic, instant)                             |
|  ┌───────────────────────┐  ┌─────────────────────────────────┐ |
|  | correct_tool_called   |  | answer_contains_reference       | |
|  | Did agent route to    |  | Does output contain expected    | |
|  | the right tool?       |  | data (string match)?            | |
|  └───────────────────────┘  └─────────────────────────────────┘ |
├─────────────────────────────────────────────────────────────────┤
|  LLM-AS-JUDGE (costs tokens, catches nuance)                    |
|  ┌──────────────────┐ ┌──────────────┐ ┌──────────────────────┐ |
|  | custom_quality   | | correctness  | | hallucination        | |
|  | Music store      | | Prebuilt     | | Prebuilt prompt      | |
|  | criteria (4 pts) | | prompt       | | + context wrapper    | |
|  | Scored 0-1 in    | | Binary 0/1   | | Binary 0/1           | |
|  | 0.25 increments  | |              | |                      | |
|  └──────────────────┘ └──────────────┘ └──────────────────────┘ |
├─────────────────────────────────────────────────────────────────┤
|  SUMMARY (runs once after all test cases)                       |
|  ┌─────────────────────────────────────────────────────────────┐|
|  | overall_pass_rate                                           ||
|  | What % of test cases got the right answer?                  ||
|  └───────────────────────────────────────────────────────────── |
└─────────────────────────────────────────────────────────────────┘
```

## Data Flow Through evaluate()

```
Dataset row              Target function           Evaluators
───────────              ───────────────           ──────────

inputs:                                            
  {"input": "..."}  ──>  run_agent(inputs) ──>  evaluator(
                              |                    inputs,      <── from dataset
                              v                    outputs,     <── from run_agent return
                         returns:                  reference_outputs <── from dataset
                           output (text)           )
                           messages (full trace)        |
                           context (tool results)       v
                                                   {"key": "...", "score": 0/1}
                                                        |
                                                        v
                                                   LangSmith Dashboard
```

## Iteration Workflow

```
  ┌──────────────────────────────┐
  |  1. Edit agent_config.py     |
  |    - change prompt/model     |
  |    - update EXPERIMENT_PREFIX|
  └──────────────┬───────────────┘
                 v
  ┌──────────────────────────────┐
  |  2. Run eval                 |
  |     uv run python eval.py    |
  |       --quick                |
  └──────────────┬───────────────┘
                 v
  ┌──────────────────────────────┐
  |  3. Compare                  |
  └──────────────┬───────────────┘
                 |
                 v
          Scores improved? ──yes──> Ship
                 |
                 No
                 |
                 v
          Debug: output -> context -> prompt layers
                 |
                 └──> back to step 1
```

## EXTRA  - Database Schema

**Tables the agent uses directly:**

```
Artist (275 rows)              Album (347 rows)              Track (3,503 rows)
┌──────────────┐              ┌──────────────────┐           ┌──────────────────────┐
| ArtistId (PK)|──────┐       | AlbumId (PK)     |──────┐    | TrackId (PK)         |
| Name         |      └─────> | ArtistId (FK)    |      └──> | AlbumId (FK)         |
└──────────────┘              | Title            |           | Name                 |
                              └──────────────────┘           | MediaTypeId (FK)     |
                                                             | GenreId (FK)         |
Customer (59 rows)                                           | Composer             |
┌──────────────────┐                                         | Milliseconds         |
| CustomerId (PK)  |                                         | Bytes                |
| FirstName        |                                         | UnitPrice            |
| LastName         |                                         └──────────────────────┘
| Company          |
| Address          |
| City / State     |
| Country          |
| PostalCode       |
| Phone / Fax      |
| Email            |
| SupportRepId (FK)|
└──────────────────┘
```