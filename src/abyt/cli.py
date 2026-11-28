"""CLI entrypoint for abyt Arabic poetry justification."""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

from abyt.justify import justify_verses, parse_verses
from abyt.shaper import FontShaper, resolve_font_path, resolve_primary_font_path


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(
        prog="abyt",
        description="Unify visual width of Arabic poetry hemistichs (صدر * عجز) for omawrite.",
    )
    parser.add_argument(
        "input_file",
        nargs="?",
        type=Path,
        help="Optional input text file (reads from stdin if omitted).",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Write justified verses to a permanent .txt file instead of a temporary file.",
    )
    parser.add_argument(
        "-f",
        "--font",
        type=str,
        default=None,
        help="Path to an Arabic .ttf/.otf/.ttc font file or fontconfig family name.",
    )
    parser.add_argument(
        "--primary-font",
        type=str,
        default="monospace",
        help="Primary editor font for spaces/ASCII (default: monospace for omawrite; use 'none' for single-font mode).",
    )
    parser.add_argument(
        "--no-open",
        action="store_true",
        help="Do not launch omawrite; print to stdout unless -o is specified.",
    )
    return parser


def _read_input_lines(input_file: Path | None) -> list[str]:
    """Read lines from input_file, piped stdin, or interactive terminal paste."""
    if input_file is not None:
        return input_file.read_text(encoding="utf-8").splitlines()

    if not sys.stdin.isatty():
        return sys.stdin.read().splitlines()

    print(
        "Paste verses (صدر * عجز). Press Enter on an empty line or Ctrl+D to finish:",
        file=sys.stderr,
    )
    lines: list[str] = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        if not line.strip():
            if lines:
                break
            continue
        lines.append(line)
    return lines


def _launch_omawrite(path: Path) -> int:
    """Open path in omawrite and return its exit code."""
    try:
        proc = subprocess.run(["omawrite", str(path)], check=False)
        return proc.returncode
    except FileNotFoundError as exc:
        raise RuntimeError("omawrite executable not found on PATH") from exc


def run_cli(argv: list[str] | None = None) -> int:
    """Execute the abyt CLI and return an exit status code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        raw_lines = _read_input_lines(args.input_file)
        verses = parse_verses(raw_lines)
        if not verses:
            return 0

        font_path = resolve_font_path(args.font)
        primary_font_path = resolve_primary_font_path(args.primary_font)
        shaper = FontShaper(font_path, primary_font_path=primary_font_path)
        justified = justify_verses(verses, shaper)
        output_text = "".join(f"{sadr} * {ajuz}\n" for sadr, ajuz in justified)

        if args.output is not None:
            args.output.write_text(output_text, encoding="utf-8")
            if not args.no_open:
                return _launch_omawrite(args.output)
            return 0

        if args.no_open:
            sys.stdout.write(output_text)
            return 0

        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                prefix="abyt_",
                suffix=".txt",
                delete=False,
            ) as tmp:
                tmp.write(output_text)
                tmp_path = Path(tmp.name)
            return _launch_omawrite(tmp_path)
        finally:
            if tmp_path is not None:
                tmp_path.unlink(missing_ok=True)
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
