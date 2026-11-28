"""abyt package entrypoint."""

from abyt.cli import run_cli


def main() -> None:
    """Run the abyt CLI."""
    raise SystemExit(run_cli())
