"""Removes invisible characters that only hide something in a text (D116).

BGDB's descriptions carried runs of Unicode variation selectors after the first word of each
paragraph: invisible on the page, but copied along with the text. Removed are:
- variation selectors, except a single one right after an emoji or symbol (❤️, the keycap 1️⃣),
  where it chooses how the symbol looks;
- zero-width space, word joiners and invisible operators, byte order marks, the "tag"
  characters and bidirectional controls, which can make a text read differently than it shows.
The zero-width joiner stays: emoji such as families are built with it.
"""

import re
import unicodedata

_ALWAYS = re.compile(
    "[\u200b\u2060-\u2064\ufeff\u202a-\u202e\u2066-\u2069"
    "\U000e0000-\U000e007f\U000e0100-\U000e01ef]"
)
_SELECTORS = re.compile("[\ufe00-\ufe0f]+")
KEYCAP = "\u20e3"


def strip_hidden(text: str) -> str:
    if not isinstance(text, str):
        return text
    text = _ALWAYS.sub("", text)

    def keep(match: re.Match[str]) -> str:
        before = text[match.start() - 1] if match.start() else ""
        after = text[match.end()] if match.end() < len(text) else ""
        styles = before and (unicodedata.category(before) == "So" or after == KEYCAP)
        return match.group()[0] if len(match.group()) == 1 and styles else ""

    return _SELECTORS.sub(keep, text)
