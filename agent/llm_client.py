import os
from abc import ABC, abstractmethod


class LLMClient(ABC):
    @abstractmethod
    def complete(self, system: str, prompt: str) -> str: ...


class AnthropicLLMClient(LLMClient):
    """
    Real LLM client used for actual runs -- requires ANTHROPIC_API_KEY to
    be set (see README). Used as the reasoning core for hypothesis
    formation and patch generation; the agent's *loop control* (state
    machine) never depends on this -- only step-level reasoning does.
    """

    def __init__(self, api_key: str | None = None, model: str = "claude-sonnet-4-5"):
        import anthropic  # pip install anthropic

        self.client = anthropic.Anthropic(api_key=api_key or os.environ.get("ANTHROPIC_API_KEY"))
        self.model = model

    def complete(self, system: str, prompt: str) -> str:
        response = self.client.messages.create(
            model=self.model,
            max_tokens=1500,
            system=system,
            messages=[{"role": "user", "content": prompt}],
        )
        return "".join(block.text for block in response.content if block.type == "text")
