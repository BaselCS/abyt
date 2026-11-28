"""Arabic grapheme clustering, joining rules, and tatweel insertion."""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass

TATWEEL = "\u0640"
NON_JOINING_RIGHT_ONLY = frozenset("اأإآٱةىدذرزوؤء")
_LAM = "ل"
_ALEFS = frozenset("اأإآٱ")


@dataclass(slots=True)
class Cluster:
    """A base character paired with its attached combining marks."""

    base: str
    marks: str = ""


def is_arabic_letter(ch: str) -> bool:
    """Return True if ch is an Arabic letter (excluding tatweel U+0640)."""
    if len(ch) != 1 or ch == TATWEEL:
        return False
    if not unicodedata.category(ch).startswith("L"):
        return False
    return (
        "\u0600" <= ch <= "\u06ff"
        or "\u0750" <= ch <= "\u077f"
        or "\u08a0" <= ch <= "\u08ff"
    )


def strip_tatweel(text: str) -> str:
    """Remove pre-existing tatweel (U+0640) characters."""
    return text.replace(TATWEEL, "")


def tokenize_words(hemistich: str) -> list[list[Cluster]]:
    """Split a hemistich on whitespace and group base chars with Mn marks."""
    words: list[list[Cluster]] = []
    for raw_word in hemistich.split():
        clusters: list[Cluster] = []
        for ch in raw_word:
            if unicodedata.category(ch) == "Mn":
                if clusters:
                    clusters[-1].marks += ch
                else:
                    clusters.append(Cluster("", ch))
            else:
                clusters.append(Cluster(ch))
        if clusters:
            words.append(clusters)
    return words


def eligible_slots(word: list[Cluster], protect_lam_alef: bool = True) -> list[int]:
    """Return cluster indices in a word where tatweel may be inserted after marks."""
    arabic_indices = [
        idx for idx, cluster in enumerate(word) if is_arabic_letter(cluster.base)
    ]
    if len(arabic_indices) < 2:
        return []

    slots: list[int] = []
    # Never stretch after the final Arabic letter of a word.
    for idx in arabic_indices[:-1]:
        base = word[idx].base
        if base in NON_JOINING_RIGHT_ONLY:
            continue
        if (
            protect_lam_alef
            and base == _LAM
            and idx + 1 < len(word)
            and word[idx + 1].base in _ALEFS
        ):
            continue
        slots.append(idx)
    return slots


def render_with_tatweels(
    words: list[list[Cluster]],
    counts: dict[tuple[int, int], int],
) -> str:
    """Render tokenized words with tatweels inserted after each slot's marks."""
    rendered_words: list[str] = []
    for w_idx, word in enumerate(words):
        parts: list[str] = []
        for c_idx, cluster in enumerate(word):
            tatweels = TATWEEL * counts.get((w_idx, c_idx), 0)
            parts.append(f"{cluster.base}{cluster.marks}{tatweels}")
        rendered_words.append("".join(parts))
    return " ".join(rendered_words)
