import hashlib
import json


def canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def pct(x: float, digits: int = 1, sign: bool = False) -> str:
    """Percent with round-half-up, matching the report app's JS toFixed (0.9125 -> 91.3%, not 91.2%)."""
    from decimal import ROUND_HALF_UP, Decimal
    d = Decimal(repr(x * 100)).quantize(Decimal(1).scaleb(-digits), ROUND_HALF_UP)
    return f"{'+' if sign and d >= 0 else ''}{d}%"
