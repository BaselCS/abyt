"""Unit tests for verse parsing and visual-width justification."""

from __future__ import annotations

import pytest

from abyt.arabic import TATWEEL
from abyt.justify import justify_verses, parse_verses
from abyt.shaper import FontShaper, resolve_font_path, resolve_primary_font_path


def _get_shaper_or_skip(mixed: bool = False) -> FontShaper:
    try:
        font_path = resolve_font_path(None)
        primary_path = resolve_primary_font_path("monospace") if mixed else None
    except RuntimeError as exc:
        pytest.skip(f"No system font available: {exc}")
    return FontShaper(font_path, primary_font_path=primary_path)


def test_parse_verses_skips_blank_lines_and_validates() -> None:
    verses = parse_verses(
        [
            "",
            "  عُلُوٌّ في الحَياةِ وَفي المَماتِ * لَحَقٌّ تِلكَ إِحدى المُعجِزاتِ  ",
            "   ",
        ]
    )
    assert verses == [
        ("عُلُوٌّ في الحَياةِ وَفي المَماتِ", "لَحَقٌّ تِلكَ إِحدى المُعجِزاتِ")
    ]

    with pytest.raises(ValueError, match="Line 2"):
        parse_verses(["أول * ثاني", "سطر بدون فاصل"])


def test_justify_verses_empty_input() -> None:
    shaper = _get_shaper_or_skip()
    assert justify_verses([], shaper) == []


def test_justify_verses_converges_visual_width() -> None:
    shaper = _get_shaper_or_skip()
    verses = [
        ("عُلُوٌّ في الحَياةِ وَفي المَماتِ", "لَحَقٌّ تِلكَ إِحدى المُعجِزاتِ"),
        ("بيت قصير", "شطر أطول بكثير من غيره هنا"),
    ]
    justified = justify_verses(verses, shaper)
    widths = [shaper.measure_width(h) for pair in justified for h in pair]
    target = max(widths)
    tatweel_w = shaper.measure_width(TATWEEL)
    # Every hemistich should be within at most ~1 tatweel width of target.
    for w in widths:
        assert abs(w - target) <= tatweel_w


def test_zero_slot_hemistich_warns_without_hanging(
    capsys: pytest.CaptureFixture[str],
) -> None:
    shaper = _get_shaper_or_skip()
    verses = [("أو زار دارا", "عُلُوٌّ في الحَياةِ وَفي المَماتِ")]
    justified = justify_verses(verses, shaper)
    captured = capsys.readouterr()
    assert "no eligible tatweel slots" in captured.err
    assert justified[0][0] == "أو زار دارا"


def test_mixed_font_omawrite_alignment_on_six_verses() -> None:
    shaper = _get_shaper_or_skip(mixed=True)
    verses = [
        ("عُلُوٌّ في الحَياةِ وَفي المَماتِ", "لَحَقٌّ تِلكَ إِحدى المُعجِزاتِ"),
        ("كَأَنَّ الناسَ حَولَكَ حينَ قاموا", "وُفودُ نَداكَ أَيّامَ الصِلاتِ"),
        ("كَأَنَّكَ قائِمٌ فيهِم خَطيباً", "وَكُلُّهُمُ قِيامٌ لِلصَلاةِ"),
        ("مَدَدتَ يَدَيكَ نَحوَهُمُ احتِفاءً", "كَمَدِّهِما إِلَيهِم بِالهِباتِ"),
        ("وَلَمّا ضاقَ بَطنُ الأَرضِ عَن أَن", "يَضُمَّ عُلاكَ مِن بَعدِ الوَفاةِ"),
        ("أَصاروا الجَوَّ قَبرَكَ وَاِستَعاضوا", "عَنِ الأَكفانِ ثَوبَ السافِياتِ"),
    ]
    justified = justify_verses(verses, shaper)
    tatweel_w = shaper.measure_width(TATWEEL)
    sadr_widths = [shaper.measure_width(s) for s, _ in justified]
    line_widths = [shaper.measure_width(f"{s} * {a}") for s, a in justified]

    assert max(sadr_widths) - min(sadr_widths) <= tatweel_w
    assert max(line_widths) - min(line_widths) <= tatweel_w
