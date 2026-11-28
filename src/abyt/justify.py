"""Verse parsing and visual-width justification across hemistichs."""

from __future__ import annotations

import itertools
import sys
from collections.abc import Iterable

from abyt.arabic import (
    Cluster,
    eligible_slots,
    render_with_tatweels,
    strip_tatweel,
    tokenize_words,
)
from abyt.shaper import FontShaper


def parse_verses(lines: Iterable[str]) -> list[tuple[str, str]]:
    """Parse non-empty 'صدر * عجز' lines into (sadr, ajuz) pairs."""
    verses: list[tuple[str, str]] = []
    for lineno, raw_line in enumerate(lines, start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        parts = stripped.split("*")
        if len(parts) != 2:
            raise ValueError(
                f"Line {lineno}: expected 'صدر * عجز' with a single '*' delimiter"
            )
        sadr, ajuz = parts[0].strip(), parts[1].strip()
        if not sadr or not ajuz:
            raise ValueError(f"Line {lineno}: both hemistichs must be non-empty")
        verses.append((sadr, ajuz))
    return verses


def _ordered_slots(
    words: list[list[Cluster]],
    protect_lam_alef: bool,
) -> list[tuple[int, int]]:
    """Order eligible (word_idx, cluster_idx) slots round-robin."""
    per_word: list[tuple[int, list[tuple[int, int]]]] = []
    for w_idx, word in enumerate(words):
        slots = eligible_slots(word, protect_lam_alef=protect_lam_alef)
        if not slots:
            continue
        mid = (len(word) - 1) / 2.0
        ranked = sorted(slots, key=lambda idx: (abs(idx - mid), idx))
        per_word.append((w_idx, [(w_idx, c_idx) for c_idx in ranked]))

    # Longer words first, breaking ties in logical (RTL) appearance order.
    per_word.sort(key=lambda item: (-len(words[item[0]]), item[0]))

    ordered: list[tuple[int, int]] = []
    for group in itertools.zip_longest(*(slots for _, slots in per_word)):
        for pair in group:
            if pair is not None:
                ordered.append(pair)
    return ordered


def justify_hemistich(
    hemistich: str,
    target_width: int,
    shaper: FontShaper,
    max_iters: int = 500,
) -> str:
    """Stretch a single hemistich to match target_width using valid tatweels."""
    words = tokenize_words(hemistich)
    slots = _ordered_slots(words, protect_lam_alef=True)
    if not slots:
        slots = _ordered_slots(words, protect_lam_alef=False)

    curr_text = render_with_tatweels(words, {})
    curr_width = shaper.measure_width(curr_text)
    if curr_width >= target_width:
        return curr_text

    if not slots:
        print(
            f"Warning: no eligible tatweel slots in hemistich: {hemistich}",
            file=sys.stderr,
        )
        return curr_text

    counts: dict[tuple[int, int], int] = {}
    slot_cycle = itertools.cycle(slots)

    for _ in range(max_iters):
        slot = next(slot_cycle)
        counts[slot] = counts.get(slot, 0) + 1
        next_text = render_with_tatweels(words, counts)
        next_width = shaper.measure_width(next_text)

        if next_width <= curr_width or abs(next_width - target_width) >= abs(
            curr_width - target_width
        ):
            counts[slot] -= 1
            break

        curr_text = next_text
        curr_width = next_width
        if curr_width >= target_width:
            break

    return curr_text


def justify_verses(
    verses: list[tuple[str, str]],
    shaper: FontShaper,
) -> list[tuple[str, str]]:
    """Justify all hemistichs in verses to the widest hemistich's visual width."""
    if not verses:
        return []

    cleaned = [
        (
            render_with_tatweels(tokenize_words(strip_tatweel(sadr)), {}),
            render_with_tatweels(tokenize_words(strip_tatweel(ajuz)), {}),
        )
        for sadr, ajuz in verses
    ]
    target_width = max(
        shaper.measure_width(hemistich)
        for pair in cleaned
        for hemistich in pair
    )
    result: list[tuple[str, str]] = []
    for sadr, ajuz in cleaned:
        j_sadr = justify_hemistich(sadr, target_width, shaper)
        actual_sadr = shaper.measure_width(j_sadr)
        # Compensate sadr's quantization residual in ajuz so total verse ends align
        # within +-0.5 tatweel width while keeping '*' centered within +-0.5 tatweel.
        ajuz_target = 2 * target_width - actual_sadr
        j_ajuz = justify_hemistich(ajuz, ajuz_target, shaper)
        result.append((j_sadr, j_ajuz))
    return result
