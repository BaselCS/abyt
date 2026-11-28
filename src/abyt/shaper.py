"""Font resolution and HarfBuzz mixed-font (Qt fallback) width measurement."""

from __future__ import annotations

import subprocess
import unicodedata
from pathlib import Path

import uharfbuzz as hb

_FONT_EXTENSIONS = {".ttf", ".otf", ".ttc"}
_EM_SCALE = 10_000


def _resolve_with_fc_match(query: str) -> Path:
    """Resolve a fontconfig pattern to an existing font file path."""
    try:
        proc = subprocess.run(
            ["fc-match", "-f", "%{file}", query],
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError as exc:
        raise RuntimeError(
            "fc-match not found; pass an explicit .ttf/.otf path via --font"
        ) from exc

    resolved = proc.stdout.strip()
    if proc.returncode != 0 or not resolved:
        raise RuntimeError(f"Failed to resolve font for query: {query}")

    path = Path(resolved)
    if not path.is_file():
        raise RuntimeError(f"Resolved font path does not exist: {path}")
    return path


def resolve_font_path(font: str | None = None) -> Path:
    """Resolve an explicit Arabic font path or fontconfig family to a font file."""
    if font is not None:
        candidate = Path(font).expanduser()
        if "/" in font or candidate.suffix.lower() in _FONT_EXTENSIONS:
            if not candidate.is_file():
                raise RuntimeError(f"Font file not found: {font}")
            return candidate
        return _resolve_with_fc_match(f"{font}:lang=ar")
    return _resolve_with_fc_match(":lang=ar")


def resolve_primary_font_path(primary_font: str | None = "monospace") -> Path | None:
    """Resolve the editor's primary font (used for spaces/ASCII before Arabic fallback).

    Passing None or 'none' disables mixed-font shaping (single Arabic font mode).
    """
    if primary_font is None or primary_font.strip().lower() == "none":
        return None
    candidate = Path(primary_font).expanduser()
    if "/" in primary_font or candidate.suffix.lower() in _FONT_EXTENSIONS:
        if not candidate.is_file():
            raise RuntimeError(f"Primary font file not found: {primary_font}")
        return candidate
    return _resolve_with_fc_match(primary_font)


class FontShaper:
    """Measures shaped text advance width with primary + Arabic fallback fonts.

    Mirrors Qt's font fallback behavior in editors like omawrite (IBM Plex Mono
    for spaces/ASCII punctuation, falling back to Noto Naskh Arabic for Arabic).
    Returns normalized integer units (10_000 units = 1 em).
    """

    def __init__(
        self,
        font_path: Path,
        primary_font_path: Path | None = None,
    ) -> None:
        ar_blob = hb.Blob.from_file_path(str(font_path))
        ar_face = hb.Face(ar_blob)
        self._ar_font = hb.Font(ar_face)
        self._ar_upem = ar_face.upem

        self._primary_font: hb.Font | None = None
        self._primary_upem: int = 0
        if primary_font_path is not None and primary_font_path != font_path:
            pr_blob = hb.Blob.from_file_path(str(primary_font_path))
            pr_face = hb.Face(pr_blob)
            self._primary_font = hb.Font(pr_face)
            self._primary_upem = pr_face.upem

    def _shape_run(self, text: str, use_primary: bool) -> int:
        buf = hb.Buffer()
        buf.add_str(text)
        if use_primary and self._primary_font is not None:
            buf.direction = "ltr"
            buf.script = "Latn"
            buf.language = "en"
            hb.shape(self._primary_font, buf)
            raw_adv = sum(pos.x_advance for pos in buf.glyph_positions)
            return round(raw_adv * _EM_SCALE / self._primary_upem)

        buf.direction = "rtl"
        buf.script = "Arab"
        buf.language = "ar"
        hb.shape(self._ar_font, buf)
        raw_adv = sum(pos.x_advance for pos in buf.glyph_positions)
        return round(raw_adv * _EM_SCALE / self._ar_upem)

    def measure_width(self, text: str) -> int:
        """Return total shaped x_advance in fixed-point em units (10_000 = 1 em)."""
        if not text:
            return 0
        if self._primary_font is None:
            return self._shape_run(text, use_primary=False)

        total = 0
        run_chars: list[str] = []
        run_primary: bool | None = None

        for ch in text:
            if unicodedata.category(ch) == "Mn" and run_primary is not None:
                use_primary = run_primary
            else:
                use_primary = self._primary_font.get_nominal_glyph(ord(ch)) is not None

            if run_primary is not None and use_primary != run_primary:
                total += self._shape_run("".join(run_chars), run_primary)
                run_chars = [ch]
                run_primary = use_primary
            else:
                run_chars.append(ch)
                run_primary = use_primary

        if run_chars and run_primary is not None:
            total += self._shape_run("".join(run_chars), run_primary)
        return total
