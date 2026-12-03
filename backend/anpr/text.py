"""Plate text rules that work for any script (Latin, Devanagari, Arabic, ...)."""

import unicodedata

# Characters OCR often mixes up in Latin plates, and non-ASCII digits, matched as equal
LATIN_CONFUSED = {"O": "0", "I": "1", "Z": "2", "S": "5", "B": "8"}


def clean(text):
    """Upper case, without spaces, punctuation or control characters.
    Letters, digits and combining marks (e.g. Devanagari vowel signs) are kept."""
    out = []
    for ch in unicodedata.normalize("NFC", text or "").upper():
        if unicodedata.category(ch)[0] not in "PZC":
            out.append(ch)
    return "".join(out)


def key(text, confused=LATIN_CONFUSED):
    """Text for matching plates: cleaned, look-alikes equal, any digit as 0-9."""
    out = []
    for ch in clean(text):
        if ch.isdigit():
            ch = str(unicodedata.digit(ch, ch))
        out.append(confused.get(ch, ch))
    return "".join(out)
