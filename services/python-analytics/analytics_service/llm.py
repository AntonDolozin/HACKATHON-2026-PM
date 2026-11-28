"""LLM boundary. Only a deterministic stub exists until a provider is chosen.

The diagnosis code (scripts/prediction.py) should depend on LlmClient only, so a
real provider can be added here without touching the rest of the service.
The LLM may propose hypotheses and phrase explanations; the statistical checks
that confirm or reject hypotheses stay in code.
"""
from typing import Any, Protocol
from .settings import get_settings


class LlmClient(Protocol):
    name: str

    def generate_hypotheses(self, context: dict[str, Any]) -> list[dict[str, Any]]:
        """Return candidate hypotheses: [{"id", "title", "obvious"}]."""

    def explain(self, context: dict[str, Any]) -> str:
        """Return a plain-language explanation built ONLY from the given context."""


class StubLlmClient:
    """Deterministic stand-in: no network, no API key."""

    name = "stub"

    def generate_hypotheses(self, context: dict[str, Any]) -> list[dict[str, Any]]:
        initial = (context.get("initialHypothesis") or {}).get("title", "The obvious explanation")
        return [
            {"id": "H1", "title": initial, "obvious": True},
            {"id": "H2", "title": "A change or event in a source that nobody looked at", "obvious": False},
            {"id": "H3", "title": "Seasonal or random variation", "obvious": False},
        ]

    def explain(self, context: dict[str, Any]) -> str:
        return "Stub explanation: no LLM is configured."


def get_llm_client() -> LlmClient:
    provider = get_settings().llm_provider
    if provider == "stub":
        return StubLlmClient()
    raise ValueError(f"Unsupported LLM_PROVIDER: {provider!r} (only 'stub' exists so far)")
