"""Currency display helper: values are stored in USD, shown as USD or INR."""

from config import USD_INR_RATE

_CURRENCY = "USD"
SYMBOLS = {"USD": "$", "INR": "₹"}


def set_currency(mode: str) -> str:
    global _CURRENCY
    mode = (mode or "USD").strip().upper()
    _CURRENCY = mode if mode in SYMBOLS else "USD"
    return _CURRENCY


def get_currency() -> str:
    return _CURRENCY


def _indian_group(value: float) -> str:
    """1234567.89 -> '12,34,567.89' (Indian digit grouping)."""
    negative = value < 0
    text = f"{abs(value):.2f}"
    whole, _, decimals = text.partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups) + "," + tail
    return f"{'-' if negative else ''}{whole}.{decimals}"


def to_display(value: float) -> float:
    """Convert a stored USD value into the display currency."""
    if value is None:
        return 0.0
    if _CURRENCY == "INR":
        return float(value) * USD_INR_RATE
    return float(value)


def fmt(value: float, currency: str | None = None) -> str:
    """Format a stored USD value for display, e.g. '$1,234.56' or '₹1,08,640.00'."""
    mode = (currency or _CURRENCY).upper()
    converted = float(value or 0.0)
    if mode == "INR":
        converted = converted * USD_INR_RATE
        return f"₹{_indian_group(converted)}"
    return f"${converted:,.2f}"


def fmt_compact(value: float) -> str:
    """Short form for cards: $1.2K / ₹1.2L."""
    converted = to_display(value)
    symbol = SYMBOLS[_CURRENCY]
    if _CURRENCY == "INR":
        if abs(converted) >= 1_00_00_000:
            return f"{symbol}{converted / 1_00_00_000:.2f}Cr"
        if abs(converted) >= 1_00_000:
            return f"{symbol}{converted / 1_00_000:.2f}L"
    else:
        if abs(converted) >= 1_000_000:
            return f"{symbol}{converted / 1_000_000:.2f}M"
        if abs(converted) >= 1_000:
            return f"{symbol}{converted / 1_000:.1f}K"
    return fmt(value)
