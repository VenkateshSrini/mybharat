"""Grounding guardrail — ensures every number the agent states came from a tool call.

How it works:
  1. Each tool function calls `capture_tool_result(result)` before returning.
  2. The API route handler sets a fresh ContextVar list before calling agent.run(),
     then reads and resets it afterwards.
  3. `run_grounding_check` compares digit sequences in the answer to those found in
     any tool result collected during this run; if a number in the answer was not
     present in any tool result, the answer is replaced with a safe refusal.
"""
import re
from contextvars import ContextVar
from typing import Any

NUMBER_PATTERN = re.compile(r"\d[\d,]*\.?\d*")

# Per-async-task list of string-ified tool results. Reset before each agent.run().
_current_run_tool_results: ContextVar[list[str]] = ContextVar("current_run_tool_results")

SAFE_REFUSAL = (
    "I don't have a verified figure for that from the connected data sources. "
    "Try rephrasing, or check the Data Sources tab for what's currently covered."
)


def capture_tool_result(result: Any) -> None:
    """Called by tool functions to register their output for the grounding check."""
    try:
        _current_run_tool_results.get().append(str(result))
    except LookupError:
        pass  # No active grounding context — skip silently (e.g. during testing)


def run_grounding_check(answer_text: str, tool_results: list[str]) -> str:
    """Return the answer if all its numbers are grounded in tool results.

    A number appearing in the answer that was not present in any tool result
    this turn is treated as a hallucination and replaced with SAFE_REFUSAL.
    If no tools were called at all and the answer contains numbers, it is also
    replaced — the agent must not state a figure it didn't look up.
    """
    answer_numbers = set(NUMBER_PATTERN.findall(answer_text))
    if not answer_numbers:
        return answer_text  # No numeric claims — prose-only answers are always safe

    if not tool_results:
        # Numbers in the answer but no tools were called → memory-only claim, reject
        return SAFE_REFUSAL

    grounded_numbers = set(NUMBER_PATTERN.findall(" ".join(tool_results)))
    ungrounded = answer_numbers - grounded_numbers
    if ungrounded:
        return SAFE_REFUSAL

    return answer_text
