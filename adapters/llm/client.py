"""What any LLM provider must look like to us (step 4.4). Swap the provider, keep the rest."""
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

FINISHED = "end_turn"   # the only stop reason whose answer is used


@dataclass(frozen=True)
class LLMReply:
    text: str
    model: str
    tokens_in: int
    tokens_out: int      # includes any hidden thinking: it is billed as output
    stop_reason: str


@dataclass(frozen=True)
class Price:
    """US dollars per million tokens."""
    tokens_in: Decimal
    tokens_out: Decimal

    def cost(self, tokens_in: int, tokens_out: int) -> Decimal:
        return (tokens_in * self.tokens_in + tokens_out * self.tokens_out) / 1_000_000


class LLMDisabled(RuntimeError):
    """The live LLM is switched off. This is the normal state."""


class LLMError(RuntimeError):
    """The provider did not answer. Messages never contain the API key or the buyer's text."""

    def __init__(self, message: str, *, retry: bool = False, maybe_billed: bool = False):
        super().__init__(message)
        self.retry = retry                  # worth another try in a moment
        self.maybe_billed = maybe_billed    # we got no answer, but the provider may still charge for it


class LLMClient(Protocol):
    model: str
    price: Price

    def complete(self, system: str, user: str, schema: dict, max_tokens: int) -> LLMReply: ...
