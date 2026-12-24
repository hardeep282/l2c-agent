"""Claude over the Messages API. Switched OFF unless explicitly enabled (ADR-032).

From Anthropic's docs, checked 24 Dec 2026:
- models/haiku-5-5/migration-guide: the model ID is claude-haiku-5-5; temperature must be left
  out; thinking is on by default, is billed as output, and can be turned off; "refusal" is a
  stop reason to handle.
- build-with-claude/structured-outputs: the answer shape goes in output_config.format.
- about-claude/pricing: 0.10 / 0.50 US dollars per million tokens in / out, for prompts up to
  100,000 tokens. Ours are about 2,000.
Enable only with LLM_LIVE=1 and ANTHROPIC_API_KEY in .env, the same idea as ADR-015.
"""
import os
from collections.abc import Mapping
from decimal import Decimal

from adapters.llm.client import LLMDisabled, LLMError, LLMReply, Price

MODEL = "claude-haiku-5-5"
PRICES = {MODEL: Price(Decimal("0.10"), Decimal("0.50"))}   # a model without a price here cannot be called


class ClaudeClient:
    def __init__(self, api_key: str, *, enabled: bool = False, model: str = MODEL, sdk=None, timeout: float = 30.0):
        self.model, self.price = model, PRICES[model]
        self.enabled, self._key, self._sdk, self._timeout = enabled, api_key, sdk, timeout

    def __repr__(self) -> str:
        return f"ClaudeClient(model={self.model}, enabled={self.enabled}, key=***)"

    def complete(self, system: str, user: str, schema: dict, max_tokens: int) -> LLMReply:
        if not self.enabled:
            raise LLMDisabled("the live LLM is switched off (needs LLM_LIVE=1 and ANTHROPIC_API_KEY in .env)")
        import anthropic     # imported only when really used, so tests and other commands never load it
        # The SDK would retry by itself; we do it in the agent instead, where each try is counted against the cap.
        sdk = self._sdk or anthropic.Anthropic(api_key=self._key, max_retries=0, timeout=self._timeout)
        try:
            reply = sdk.messages.create(
                model=self.model, max_tokens=max_tokens, system=system, thinking={"type": "disabled"},
                messages=[{"role": "user", "content": user}],
                output_config={"format": {"type": "json_schema", "schema": schema}})
        except anthropic.APIConnectionError as exc:      # includes timeouts: the answer may exist and be billed
            raise LLMError(f"no answer from Claude: {type(exc).__name__}", retry=True, maybe_billed=True) from None
        except anthropic.APIStatusError as exc:
            again = exc.status_code == 429 or exc.status_code >= 500
            raise LLMError(f"Claude refused the request: {type(exc).__name__} (HTTP {exc.status_code})", retry=again) from None
        except anthropic.AnthropicError as exc:
            raise LLMError(f"problem talking to Claude: {type(exc).__name__}", maybe_billed=True) from None
        return LLMReply(text="".join(b.text for b in reply.content if b.type == "text"), model=reply.model,
                        tokens_in=reply.usage.input_tokens, tokens_out=reply.usage.output_tokens,
                        stop_reason=reply.stop_reason or "unknown")


def from_env(env: Mapping[str, str] | None = None) -> ClaudeClient:
    """Off unless LLM_LIVE=1 and a key is set."""
    env = os.environ if env is None else env
    key = (env.get("ANTHROPIC_API_KEY") or "").strip()
    return ClaudeClient(key, enabled=bool(key) and (env.get("LLM_LIVE") or "").strip() == "1")
