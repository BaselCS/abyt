"""Unit tests for Arabic grapheme clustering and tatweel eligibility rules."""

from abyt.arabic import (
    TATWEEL,
    eligible_slots,
    render_with_tatweels,
    strip_tatweel,
    tokenize_words,
)


def test_yeh_hamza_is_eligible_and_hamza_is_excluded() -> None:
    words = tokenize_words("سئل")
    slots = eligible_slots(words[0])
    # 'س' (0) and 'ئ' (1) are dual-joining and non-final; 'ل' (2) is final.
    assert slots == [0, 1]

    hamza_words = tokenize_words("سءل")
    # 'ء' (1) is non-joining, only 'س' (0) is eligible.
    assert eligible_slots(hamza_words[0]) == [0]


def test_non_joining_right_only_letters_excluded() -> None:
    # Includes ا أ إ آ ٱ ة ى د ذ ر ز و ؤ ء and U+0640.
    words = tokenize_words("أردوزاٱةىذؤءـ")
    assert eligible_slots(words[0]) == []


def test_final_arabic_letter_excluded_even_with_punctuation() -> None:
    words = tokenize_words("بيت،")
    # 'ب' (0) and 'ي' (1) eligible; 'ت' (2) is the final Arabic letter before '،'.
    assert eligible_slots(words[0]) == [0, 1]


def test_lam_alef_ligature_protected_by_default() -> None:
    words = tokenize_words("سلام")
    # 'س' (0) eligible; 'ل' (1) before 'ا' (2) skipped when protect_lam_alef=True.
    assert eligible_slots(words[0], protect_lam_alef=True) == [0]
    assert eligible_slots(words[0], protect_lam_alef=False) == [0, 1]


def test_tatweel_placed_after_combining_marks() -> None:
    words = tokenize_words("عُلُوٌّ")
    # 'عُ' (0) and 'لُ' (1) are eligible; 'وٌّ' (2) is right-joining and final.
    assert eligible_slots(words[0]) == [0, 1]
    rendered = render_with_tatweels(words, {(0, 0): 1})
    assert rendered == f"عُ{TATWEEL}لُوٌّ"


def test_strip_tatweel_removes_existing_kashida() -> None:
    assert strip_tatweel("الـحَـياةِ") == "الحَياةِ"
