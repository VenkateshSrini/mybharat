"""Agent construction — the ONLY place Agent is constructed, for every provider.

All provider differences are hidden inside common/llm_factory.get_chat_client().
This module imports from that factory and passes the returned client into
Agent(client=...) unchanged, so middleware and tools behave identically
regardless of which LLM_PROVIDER is selected.
"""
from agent_framework import Agent

from common.llm_factory import get_chat_client
from agent.tools import (
    compare_countries,
    get_indicator_history,
    get_indicator_value,
    restricted_web_search,
    search_indicators,
)

SYSTEM_PROMPT = (
    "You are the My Bharat assistant — an AI that answers questions about India's "
    "global rankings, development indicators, and progress metrics. "
    "Rules you must follow without exception:\n"
    "1. Always call a tool before stating any number. Never recite figures from memory.\n"
    "2. After every numeric claim, cite source_name and source_url from the tool result "
    "   inline — e.g. '134th (0.644, 2023) — source: UNDP via Our World in Data'.\n"
    "3. If every tool returns found: False, say plainly that the data is not available "
    "   instead of estimating.\n"
    "4. For indicators not in the database, use restricted_web_search only if the "
    "   indicator appears in data/deferred_indicators.md.\n"
    "5. Keep answers concise — one to three sentences per fact."
)


def build_agent() -> Agent:
    """Return a configured Agent instance for the My Bharat chatbot.

    Call once at startup and reuse the returned agent across all requests;
    per-user state is isolated by AgentSession (see api/routes.py).
    """
    return Agent(
        client=get_chat_client(),   # only this line changes with LLM_PROVIDER
        name="my_bharat_assistant",
        instructions=SYSTEM_PROMPT,
        tools=[
            get_indicator_value,
            get_indicator_history,
            compare_countries,
            search_indicators,
            restricted_web_search,
        ],
    )
