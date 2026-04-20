"""
Evaluation suite for SQL Support Bot

Run once to set up dataset:
    uv run python eval.py --setup

Run evals:
    uv run python eval.py

View results: https://smith.langchain.com

Architecture:
    1. Target function — wraps the agent so evaluate() can call it
    2. Dataset — imported from eval_dataset.py
    3. Evaluators — five layers of grading:
       a. correct_tool_called      (heuristic: did the agent route to the right tool?)
       b. answer_contains_reference (heuristic: does the output contain expected data?)
       c. custom_judge             (LLM-as-judge: custom music store quality criteria)
       d. correctness_judge        (LLM-as-judge: prebuilt correctness check)
       e. hallucination_judge      (LLM-as-judge: prebuilt hallucination detection)
    4. Run evaluation — orchestrates everything via client.evaluate()
"""

from dotenv import load_dotenv
from langsmith import Client, traceable
from openevals.llm import create_llm_as_judge
from openevals.prompts import CORRECTNESS_PROMPT, HALLUCINATION_PROMPT
from eval_dataset import EVAL_EXAMPLES, EVAL_EXAMPLES_QUICK, EVAL_EXAMPLES_MULTI_TURN
from agent_config import EVAL_JUDGE_MODEL, EXPERIMENT_PREFIX

load_dotenv()

client = Client()

DATASET_NAME = "SQL Support Bot Eval"
DATASET_NAME_QUICK = "SQL Support Bot Eval (Quick)"
DATASET_NAME_MULTI = "SQL Support Bot Eval (Multi-Turn)"


# ============================================================
# 1. TARGET FUNCTION — wraps the agent so evaluate() can call it
# ============================================================

@traceable
def run_agent(inputs: dict) -> dict:
    """Invoke the agent with a user message and return output + messages."""
    from agent import create_agent

    agent = create_agent()
    result = agent.invoke({"messages": [{"role": "user", "content": inputs["input"]}]})

    if result and "messages" in result:
        ai_message = result["messages"][-1]
        content = ai_message.content if hasattr(ai_message, "content") else str(ai_message)

        # ADDED THIS - Extract tool results from messages to use as context for hallucination judge
        # extracts the SQL results
        tool_results = []
        for msg in result["messages"]:
            if hasattr(msg, "type") and msg.type == "tool":
                tool_results.append(msg.content)

        context = "\n".join(tool_results) if tool_results else "No tools were called."

        return {"output": content, "messages": result["messages"],  "context": context}
    return {"output": "", "messages": [], "context": ""}


@traceable
def run_agent_multi_turn(inputs: dict) -> dict:
    """Invoke the agent with a multi-turn conversation and return the final output."""
    from agent import create_agent

    agent = create_agent()
    messages = []

    for user_msg in inputs["conversation"]:
        messages.append({"role": "user", "content": user_msg})
        result = agent.invoke({"messages": messages})
        if result and "messages" in result:
            messages = result["messages"]

    if messages:
        ai_message = messages[-1]
        content = ai_message.content if hasattr(ai_message, "content") else str(ai_message)

        tool_results = []
        for msg in messages:
            if hasattr(msg, "type") and msg.type == "tool":
                tool_results.append(msg.content)

        context = "\n".join(tool_results) if tool_results else "No tools were called."

        return {"output": content, "messages": messages, "context": context}
    return {"output": "", "messages": [], "context": ""}


# ============================================================
# 2. DATASET — imported from eval_dataset.py
# ============================================================

def setup_dataset(quick=False):
    """Delete existing dataset if it exists, then create fresh with current test cases."""
    name = DATASET_NAME_QUICK if quick else DATASET_NAME
    examples = EVAL_EXAMPLES_QUICK if quick else EVAL_EXAMPLES

    if client.has_dataset(dataset_name=name):
        client.delete_dataset(dataset_name=name)

    dataset = client.create_dataset(
        dataset_name=name,
        description="Eval dataset for music store SQL support agent",
    )
    client.create_examples(dataset_id=dataset.id, examples=examples)
    print(f"Created dataset '{name}' with {len(examples)} examples")


def setup_dataset_multi():
    """Create multi-turn conversation dataset."""
    name = DATASET_NAME_MULTI
    if client.has_dataset(dataset_name=name):
        client.delete_dataset(dataset_name=name)

    dataset = client.create_dataset(
        dataset_name=name,
        description="Multi-turn conversation tests for music store SQL support agent",
    )
    client.create_examples(dataset_id=dataset.id, examples=EVAL_EXAMPLES_MULTI_TURN)
    print(f"Created dataset '{name}' with {len(EVAL_EXAMPLES_MULTI_TURN)} examples")


# ============================================================
# 3. EVALUATORS
# ============================================================

# --- 3a. Heuristic: did the agent call the right tool? ---
def correct_tool_called(inputs: dict, outputs: dict, reference_outputs: dict) -> dict:
    """Did the agent call the expected tool?"""

    # What tool did we expect? (from the test case)
    expected_tool = reference_outputs.get("expected_tool")

    # If no expected tool set, skip this check
    if not expected_tool:
        return {"key": "correct_tool", "score": 1, "comment": "No tool expectation set"}

    # Collect all tools the agent actually called from its messages
    messages = outputs.get("messages", [])
    tools_called = []
    for msg in messages:
        if hasattr(msg, "tool_calls") and msg.tool_calls:
            tools_called.extend([tc["name"] for tc in msg.tool_calls])

    # Grade: is the expected tool in the list?
    score = 1 if expected_tool in tools_called else 0
    return {
        "key": "correct_tool",
        "score": score,
        "comment": f"Expected: {expected_tool}, Called: {tools_called}",
    }


# --- 3b. Heuristic: does the output contain expected data? ---
def answer_contains_reference(inputs: dict, outputs: dict, reference_outputs: dict) -> dict:
    """Does the response contain the expected information?"""

    agent_output = str(outputs.get("output", "")).lower()
    reference = str(reference_outputs.get("reference", "")).lower()

    if reference == "not found":
        # Expect the agent to say it couldn't find something
        score = 1 if any(phrase in agent_output for phrase in [
            "not found", "couldn't find", "don't have", "no results", "not in"
        ]) else 0
    else:
        # Expect specific data in the response
        score = 1 if reference in agent_output else 0

    return {
        "key": "answer_correctness",
        "score": score,
        "comment": f"Looking for '{reference}' in output",
    }


# --- 3c. LLM-as-judge: overall quality ---
MUSIC_STORE_EVAL_PROMPT = """You are evaluating a music store customer support agent.

The user asked: {inputs}
The agent responded: {outputs}
The expected answer should contain: {reference_outputs}

Evaluate whether the agent:
1. Used the database to answer (not its own knowledge)
2. Responded politely and helpfully
3. Asked for clarification when needed (e.g. customer ID)
4. Did NOT hallucinate information not in the database

Return true if the response is satisfactory, false otherwise."""

custom_quality_judge = create_llm_as_judge(
    prompt=MUSIC_STORE_EVAL_PROMPT,
    feedback_key="quality_score",
    model=EVAL_JUDGE_MODEL,
    # remove below if we want to keep 0/1 buckets
    choices=[0.0, 0.25, 0.5, 0.75, 1.0], # could also do something continuous -> continuous=True
)

# --- 3d. LLM-as-judge: prebuilt correctness ---
correctness_judge = create_llm_as_judge(
    prompt=CORRECTNESS_PROMPT,
    feedback_key="correctness",
    model=EVAL_JUDGE_MODEL,
)

# --- 3e. LLM-as-judge: prebuilt hallucination detection --- 
# NOTE: Need a wrapper to pass in context variable - fails otherwise
_hallucination_judge = create_llm_as_judge(
    prompt=HALLUCINATION_PROMPT,
    feedback_key="hallucination",
    model=EVAL_JUDGE_MODEL,
)

def hallucination_judge(inputs: dict, outputs: dict, reference_outputs: dict) -> dict:
    context = outputs.get("context", "No context available.")
    return _hallucination_judge(
        inputs=inputs,
        outputs=outputs,
        reference_outputs=reference_outputs,
        context=context,
    )

# -- LAST - Summary: aggregate pass rate across all test cases ---
def overall_pass_rate(inputs: list[dict], outputs: list[dict], reference_outputs: list[dict]) -> dict:
    """What percentage of test cases got the right answer?"""
    correct = 0
    # Loop through each test case's output and expected reference, paired together
    for output, ref in zip(outputs, reference_outputs):
        # Get the responses to compare
        agent_output = str(output.get("output", "")).lower()            # agent's actual response text, lowercased
        reference = str(ref.get("reference", "")).lower()               # expected answer from the test case, lowercased

        # Two paths — same logic as answer_contains_reference, just batched
        if reference == "not found":
            # We expected "not found" — check if agent said something like "couldn't find"
            if any(p in agent_output for p in ["couldn't find", "not found", "don't have", "not in"]):
                correct += 1
        else:
            # We expected specific data — check if it appears in the response
            if reference in agent_output:
                correct += 1

    # Return the percentage: correct answers / total test cases
    return {"key": "overall_pass_rate", "score": correct / len(outputs)}

# ============================================================
# 4. RUN EVALUATION
# ============================================================

def run_eval(quick=False):
    """Run all evaluators against the dataset."""
    name = DATASET_NAME_QUICK if quick else DATASET_NAME
    results = client.evaluate(
        run_agent,               # target function called
        data=name,               # inputs fed into agent
        evaluators=[             # evaluate() calls each evaluator with (inputs, outputs, reference_outputs)
            correct_tool_called,
            answer_contains_reference,
            custom_quality_judge,
            correctness_judge,
            hallucination_judge,
        ],
        summary_evaluators=[overall_pass_rate],
        experiment_prefix=f"{EXPERIMENT_PREFIX}-quick" if quick else EXPERIMENT_PREFIX,
        max_concurrency=1,
    )
    print("Yay we have run our evals! Let's view results at https://smith.langchain.com")


def run_eval_multi_turn():
    """Run evaluators against multi-turn conversation test cases."""
    results = client.evaluate(
        run_agent_multi_turn,
        data=DATASET_NAME_MULTI,
        evaluators=[
            correct_tool_called,
            answer_contains_reference,
            custom_quality_judge,
            hallucination_judge,
        ],
        experiment_prefix=f"{EXPERIMENT_PREFIX}-multi",
        max_concurrency=1,
    )
    print("Multi-turn eval complete! View results at https://smith.langchain.com")


# ============================================================
# 5. ENTRY POINT
# ============================================================

if __name__ == "__main__":
    import sys

    quick = "--quick" in sys.argv
    multi = "--multi" in sys.argv

    if "--setup" in sys.argv:
        setup_dataset(quick=False)
        setup_dataset(quick=True)
        setup_dataset_multi()
    elif multi:
        run_eval_multi_turn()
    else:
        run_eval(quick=quick)
