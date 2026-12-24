"""make read-message: read ONE buyer message with plain code and, if it is switched on, with the LLM.

Usage:  python -m apps.read_message ["the message"]
Without a message it uses a made-up one. Nothing is saved except the cost of the call, and
nobody is contacted. With the LLM off (the normal state) it costs nothing.
"""
import sys

from dotenv import load_dotenv

from adapters.llm import budget, claude
from agents.requirement_extractor import RequirementExtractor
from core.clock import SystemClock
from core.leads.plain_extractor import PlainCodeExtractor
from core.leads.requirement import ExtractorError, Requirement

SAMPLE = "Bhaiya 304 ka elbow 2 inch 40 pcs aur 1 inch tee 25 pcs, Cuttack bhejna hai, jaldi"


def show(title: str, r: Requirement) -> None:
    print(f"{title}:")
    for x in r.lines:
        print("  item  ", ", ".join(f"{k}={v}" for k, v in x.model_dump(exclude_none=True).items()))
    rest = {k: v for k, v in r.model_dump(mode="json", exclude={"lines"}).items() if v}
    print("  other ", rest or "nothing more stated")


def main(args: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")          # Hindi and Odia on a Windows console
    load_dotenv()
    message, now = " ".join(args).strip() or SAMPLE, SystemClock().now()
    print(f"Message: {message}")
    show("Plain code (free)", PlainCodeExtractor().extract(message, now).requirement)
    client, ledger = claude.from_env(), budget.from_env()
    if not client.enabled:
        print("LLM: switched off. Nothing was sent and nothing was spent.")
        return 0
    try:
        got = RequirementExtractor(client, ledger).extract(message, now)
    except (ExtractorError, budget.OverBudget) as exc:
        print(f"LLM: no result, a person would read this one. Reason: {exc}")
        return 1
    u = got.usage
    show(f"LLM ({u.model}, {u.prompt_version})", got.requirement)
    print(f"Cost: {u.cost_usd:.6f} US dollars, {u.tokens_in} tokens in, {u.tokens_out} out, {u.seconds:.1f} s")
    print(f"Spent so far: {ledger.spent:.4f} of the {ledger.cap} US dollar cap")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
