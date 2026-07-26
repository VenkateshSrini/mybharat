"""Chat client factory — the ONE place in the codebase that constructs a chat client.

Returns a bare provider client (never an Agent). The single agent construction
point is agent/chat_agent.py, which calls get_chat_client() and passes the
result into Agent(client=...).

Provider selection and all credentials come entirely from environment variables.
Docker-injected vars win over .env because load_dotenv(override=False) only fills
in variables that are NOT already present in os.environ.
"""
import os

from dotenv import load_dotenv

load_dotenv(override=False)


def get_chat_client():
    """Return a bare chat client for whichever LLM_PROVIDER is configured.

    All three branches return an object that satisfies the same protocol that
    Agent(client=...) expects, so agent/chat_agent.py never needs a provider
    branch itself — only the client object changes.

    Defaults (used when LLM_MODEL is unset):
        gemini    → gemini-2.5-flash
        openai    → gpt-4o-mini
        anthropic → claude-haiku-4-5
    """
    provider = os.environ.get("LLM_PROVIDER", "gemini").lower()
    model = os.environ.get("LLM_MODEL")  # None → each branch picks its own default

    if provider == "gemini":
        # MAF has no dedicated Gemini client. Google publishes an OpenAI-compatible
        # endpoint for Gemini (https://ai.google.dev/gemini-api/docs/openai), so we
        # route Gemini through OpenAIChatCompletionClient pointed at that endpoint —
        # it still satisfies the same protocol that Agent(client=...) expects.
        # Passing base_url= and api_key= directly mirrors the standard openai SDK
        # pattern and avoids constructing an intermediate AsyncOpenAI object.
        from agent_framework.openai import OpenAIChatCompletionClient

        api_key = os.environ["GEMINI_API_KEY"]
        return OpenAIChatCompletionClient(
            model=model or "gemini-2.5-flash",
            api_key=api_key,
            base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        )

    if provider == "openai":
        from agent_framework.openai import OpenAIChatCompletionClient

        api_key = os.environ["OPENAI_API_KEY"]
        return OpenAIChatCompletionClient(
            model=model or "gpt-4o-mini",
            api_key=api_key,
        )

    if provider == "anthropic":
        from agent_framework.anthropic import AnthropicClient

        api_key = os.environ["ANTHROPIC_API_KEY"]
        # model= and api_key= are the confirmed direct constructor parameters
        # (see agent_framework.anthropic.AnthropicClient docs). We explicitly pass
        # our own LLM_MODEL variable rather than relying on AnthropicClient's own
        # env-var auto-read, to have one consistent variable name across providers.
        return AnthropicClient(
            model=model or "claude-haiku-4-5",
            api_key=api_key,
        )

    raise ValueError(
        f"Unknown LLM_PROVIDER '{provider}'. "
        "Set LLM_PROVIDER to one of: gemini, openai, anthropic "
        "(via Docker environment or .env)."
    )
