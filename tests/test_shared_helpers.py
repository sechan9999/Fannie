"""Each app keeps its own copy of llmjson.py so it installs on its own. The copies must not drift."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COPIES = [ROOT / "sgfl" / "llmjson.py", ROOT / "FraudLens" / "fraudlens" / "llmjson.py",
          ROOT / "AIDisclosure" / "aidr" / "llmjson.py", ROOT / "ModelSwap" / "mswap" / "llmjson.py"]


def test_llmjson_copies_are_identical():
    texts = {p.relative_to(ROOT).as_posix(): p.read_bytes() for p in COPIES}
    first = texts[COPIES[0].relative_to(ROOT).as_posix()]
    assert all(t == first for t in texts.values()), [k for k, t in texts.items() if t != first]


def test_parse_and_find_quote():
    from sgfl.llmjson import find_quote, parse_json_reply
    assert parse_json_reply('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json_reply('Sure, here it is: {"a": 1} hope that helps') == {"a": 1}
    assert parse_json_reply("no json here") is None
    text = "Base Pay (this period): $1,000.00\nNote"
    assert find_quote(text, "base pay  (THIS period): $1,000.00") == [(0, 33)]
    assert find_quote(text, "$9.99") == []
