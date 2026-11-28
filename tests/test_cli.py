"""CLI tests for abyt."""

from __future__ import annotations

import io
import subprocess
from pathlib import Path

import pytest

from abyt.cli import run_cli
from abyt.shaper import resolve_font_path


def _skip_if_no_arabic_font() -> None:
    try:
        resolve_font_path(None)
    except RuntimeError as exc:
        pytest.skip(f"No system Arabic font available: {exc}")


def test_cli_no_open_prints_to_stdout_without_temp_file(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _skip_if_no_arabic_font()
    sample = "عُلُوٌّ في الحَياةِ وَفي المَماتِ * لَحَقٌّ تِلكَ إِحدى المُعجِزاتِ\n"
    monkeypatch.setattr("sys.stdin", io.StringIO(sample))
    rc = run_cli(["--no-open"])
    assert rc == 0
    out = capsys.readouterr().out
    assert " * " in out


def test_cli_output_flag_writes_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _skip_if_no_arabic_font()
    in_file = tmp_path / "in.txt"
    out_file = tmp_path / "out.txt"
    in_file.write_text(
        "عُلُوٌّ في الحَياةِ وَفي المَماتِ * لَحَقٌّ تِلكَ إِحدى المُعجِزاتِ\n",
        encoding="utf-8",
    )
    rc = run_cli([str(in_file), "-o", str(out_file), "--no-open"])
    assert rc == 0
    assert out_file.is_file()
    assert " * " in out_file.read_text(encoding="utf-8")


def test_cli_launches_omawrite_and_cleans_temp_file(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _skip_if_no_arabic_font()
    seen_paths: list[Path] = []
    real_run = subprocess.run

    def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        if cmd[0] != "omawrite":
            return real_run(cmd, **kwargs)  # type: ignore[arg-type]
        p = Path(cmd[1])
        seen_paths.append(p)
        assert p.is_file()
        assert " * " in p.read_text(encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(
        "sys.stdin",
        io.StringIO("عُلُوٌّ في الحَياةِ وَفي المَماتِ * لَحَقٌّ تِلكَ إِحدى المُعجِزاتِ\n"),
    )
    rc = run_cli([])
    assert rc == 0
    assert len(seen_paths) == 1
    assert not seen_paths[0].exists()


def test_cli_missing_omawrite_returns_1(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _skip_if_no_arabic_font()
    real_run = subprocess.run

    def fake_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        if cmd[0] != "omawrite":
            return real_run(cmd, **kwargs)  # type: ignore[arg-type]
        raise FileNotFoundError("omawrite")

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(
        "sys.stdin",
        io.StringIO("عُلُوٌّ في الحَياةِ وَفي المَماتِ * لَحَقٌّ تِلكَ إِحدى المُعجِزاتِ\n"),
    )
    rc = run_cli([])
    assert rc == 1
    assert "omawrite executable not found" in capsys.readouterr().err


def test_cli_missing_font_path_returns_1(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        "sys.stdin",
        io.StringIO("عُلُوٌّ في الحَياةِ وَفي المَماتِ * لَحَقٌّ تِلكَ إِحدى المُعجِزاتِ\n"),
    )
    rc = run_cli(["--font", "/nonexistent/font.ttf", "--no-open"])
    assert rc == 1
    assert "Font file not found" in capsys.readouterr().err
