"""Removes invisible characters that only hide something in a text (D116).

BGDB's descriptions carried runs of Unicode variation selectors after the first word of each
paragraph: invisible on the page, but copied along with the text. Removed are:
- variation selectors, except a single one right after an emoji, symbol or punctuation mark
  (❤️, ↔️, ‼️) or before a keycap (1️⃣), where it chooses how the sign looks;
- zero-width space, word joiners and invisible operators, byte order marks, bidirectional
  controls, which can make a text read differently than it shows, and the "tag" characters,
  except in a subdivision flag (England, Scotland, Wales);
- the ideographic variation selectors, which only choose between forms of CJK characters.
The zero-width joiner stays: emoji such as families are built with it.
"""

import re
import unicodedata

FLAG = "\U0001f3f4[\U000e0020-\U000e007e]+\U000e007f"
_HIDDEN = re.compile(
    f"({FLAG})|[\u200b\u2060-\u2064\ufeff\u202a-\u202e\u2066-\u2069"
    "\U000e0000-\U000e007f\U000e0100-\U000e01ef]"
)
_SELECTORS = re.compile("[\ufe00-\ufe0f]+")
KEYCAP = "\u20e3"


def strip_hidden(text: str) -> str:
    if not isinstance(text, str):
        return text
    text = _HIDDEN.sub(lambda match: match.group(1) or "", text)

    def keep(match: re.Match[str]) -> str:
        before = text[match.start() - 1] if match.start() else ""
        after = text[match.end()] if match.end() < len(text) else ""
        styles = before and (unicodedata.category(before)[0] in "SP" or after == KEYCAP)
        return match.group()[0] if len(match.group()) == 1 and styles else ""

    return _SELECTORS.sub(keep, text)
