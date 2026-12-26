"""The requirement extractor: the one LLM AGENT in the MVP (step 4.4).

What the LLM does:    reads the buyer's words and fills in the Requirement shape.
What plain code does: everything around it. Hides phone numbers, marks the message as outside
                      text, checks the spending cap, checks the answer, writes down the cost.
What it cannot do:    set a price, approve, or contact anyone. The shape has no field for it (ADR-027).
If anything is off, it raises ExtractorError and the enquiry goes to a person. It never guesses.
"""
import hashlib
import json
import re
import time
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Callable, get_args

from pydantic import ValidationError

from adapters.llm.budget import Ledger
from adapters.llm.client import FINISHED, LLMClient, LLMError
from core.leads import requirement as shape
from core.leads.requirement import Extraction, ExtractorError, ProviderTrouble, Requirement, Usage

PROMPT = Path(__file__).parent.parent / "prompts" / "requirement_extractor_v3.md"
MAX_TOKENS = 1500          # about 15 items; a longer answer is cut off and then refused, never half used
MAX_CHARS = 4000           # an enquiry is a few lines; anything longer goes to a person
OVERHEAD_TOKENS = 2000     # the provider adds its own instructions for the answer shape
TRIES = 3

_TAG = re.compile(r"<\s*/?\s*buyer_message\s*>", re.I)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_MOBILE = re.compile(r"(?<!\d)(?:\+?91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")
# The docs warn that this model may change the capitals of a listed value ("304l"), so we put them back.
_CANON = {v.lower(): v for t in (shape.ProductType, shape.Grade, shape.Schedule, shape.Unit, shape.Certificate) for v in get_args(t)}


def load_prompt(path: Path = PROMPT) -> tuple[str, str]:
    """(version, text) from a prompt file with a header between two --- lines."""
    _, header, text = path.read_text(encoding="utf-8").split("---\n", 2)
    fields = dict(x.split(": ", 1) for x in header.strip().splitlines())
    return f"{fields['name']}_{fields['version']}", text.strip()


def answer_schema() -> dict:
    """The Requirement shape in the form the API accepts: every field asked for, null allowed.

    Limits such as "quantity at least 1" are not supported there. They are still enforced, by
    Pydantic, when the answer comes back.
    """
    def clean(node):
        if isinstance(node, list):
            return [clean(x) for x in node]
        if not isinstance(node, dict):
            return node
        out = {k: clean(v) for k, v in node.items() if k not in
               ("title", "default", "description", "minimum", "maximum", "exclusiveMinimum", "pattern")}
        if "properties" in node:
            out["properties"] = {k: clean(v) for k, v in node["properties"].items()}
            out["required"] = list(node["properties"])
        return out

    schema = clean(Requirement.model_json_schema())
    schema["properties"]["budget_inr_per_pc"] = {"anyOf": [{"type": "number"}, {"type": "null"}]}
    return schema


def safe_text(message: str) -> str:
    """Hide contact details the LLM does not need, and stop the text from closing its own quotation tag."""
    text = _MOBILE.sub("[phone]", _EMAIL.sub("[email]", message))
    while _TAG.search(text):
        text = _TAG.sub(" ", text)
    return text


def wrap(message: str, received_at: datetime) -> str:
    return f"Received: {received_at:%Y-%m-%d}\n<buyer_message>\n{safe_text(message)}\n</buyer_message>"


def read_answer(text: str) -> Requirement:
    """The answer as a checked Requirement, or ExtractorError."""
    def fix(value):
        if isinstance(value, str):
            return _CANON.get(value.strip().lower(), value)
        if isinstance(value, list):
            return [fix(x) for x in value]
        return {k: v if k == "delivery_city" else fix(v) for k, v in value.items()} if isinstance(value, dict) else value

    try:
        data = json.loads(text, parse_float=Decimal)
        if isinstance(data, dict):       # an item with every detail empty says nothing: drop it
            data["lines"] = [x for x in data.get("lines") or [] if not isinstance(x, dict) or any(v is not None for v in x.values())]
        return Requirement.model_validate_json(json.dumps(fix(data), default=str))
    except (json.JSONDecodeError, ValidationError, TypeError) as exc:
        raise ExtractorError(f"the answer does not fit the shape ({type(exc).__name__})") from None


class RequirementExtractor:
    name = "llm"

    def __init__(self, client: LLMClient, ledger: Ledger, *, prompt: Path = PROMPT,
                 sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.perf_counter):
        self.client, self.ledger, self._sleep, self._clock = client, ledger, sleep, clock
        self.prompt_version, self._system = load_prompt(prompt)
        self._schema = answer_schema()

    @property
    def setup(self) -> str:
        """Prompt version and a fingerprint of all that shapes an answer: model, prompt text and answer shape.
        A saved answer counts only for the same setup. It is the same fingerprint the exam used."""
        parts = (self.client.model, self._system, json.dumps(self._schema, sort_keys=True))
        return f"{self.prompt_version}/{hashlib.sha256(chr(31).join(parts).encode()).hexdigest()[:16]}"

    def worst_case(self, user: str) -> Decimal:
        """The most one call can cost. A token is at least one byte, so bytes can only overstate it."""
        sent = len(self._system.encode()) + len(user.encode()) + len(json.dumps(self._schema)) + OVERHEAD_TOKENS
        return self.client.price.cost(sent, MAX_TOKENS)

    def extract(self, message: str, received_at: datetime) -> Extraction:
        if not message.strip():
            return Extraction(requirement=Requirement())       # nothing to read, nothing to pay for
        if len(message) > MAX_CHARS:
            raise ExtractorError(f"the message is longer than {MAX_CHARS} characters")
        if _TAG.search(message):                               # no buyer types our own tag by accident (attack A06, ADR-034)
            raise ExtractorError("the message contains our own <buyer_message> tag; not sent to the LLM")
        user = wrap(message, received_at)
        for attempt in range(1, TRIES + 1):
            try:
                return self._once(message, user)
            except LLMError as exc:
                if not exc.retry or attempt == TRIES:
                    raise ProviderTrouble(str(exc)) from None
                self._sleep(2.0 ** attempt)
        raise AssertionError("unreachable")

    def _once(self, message: str, user: str) -> Extraction:
        worst = self.worst_case(user)
        self.ledger.check(worst)                               # raises OverBudget: stop everything, do not skip
        started, entry = self._clock(), {
            "at": datetime.now().astimezone().isoformat(timespec="seconds"), "prompt": self.prompt_version,
            "message": hashlib.sha256(message.encode()).hexdigest()[:12]}
        try:
            reply = self.client.complete(self._system, user, self._schema, MAX_TOKENS)
        except LLMError as exc:
            # No answer, but it may be on the bill: count the most it could be.
            self.ledger.record(**entry, model=self.client.model, tokens_in=None, tokens_out=None,
                               cost_usd=worst if exc.maybe_billed else Decimal(0),
                               seconds=round(self._clock() - started, 3), ended="error")
            raise
        cost = self.client.price.cost(reply.tokens_in, reply.tokens_out)
        seconds = round(self._clock() - started, 3)
        self.ledger.record(**entry, model=reply.model, tokens_in=reply.tokens_in, tokens_out=reply.tokens_out,
                           cost_usd=cost, seconds=seconds, ended=reply.stop_reason)
        if reply.stop_reason != FINISHED:
            raise ExtractorError(f"the LLM stopped early: {reply.stop_reason}")
        return Extraction(requirement=read_answer(reply.text), usage=Usage(
            model=reply.model, prompt_version=self.prompt_version, tokens_in=reply.tokens_in,
            tokens_out=reply.tokens_out, cost_usd=cost, seconds=seconds))
