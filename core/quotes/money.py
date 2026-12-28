"""How rupees are written: 13,25,250 and not 1,325,250. Display only, no arithmetic."""
from decimal import ROUND_HALF_UP, Decimal


def inr(amount: Decimal, paise: bool = False) -> str:
    """Indian grouping: the last three digits, then pairs."""
    text = str(abs(amount).quantize(Decimal("0.01") if paise else Decimal(1), rounding=ROUND_HALF_UP))
    whole, _, rest = text.partition(".")
    head, tail = whole[:-3], whole[-3:]
    while head:
        head, tail = head[:-2], f"{head[-2:]},{tail}"
    return f"{'-' if amount < 0 else ''}{tail}{'.' + rest if rest else ''}"
