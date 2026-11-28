# `abyt`: Arabic Poetry Visual-Width Justification CLI

* **Author:** BaselCS
* **Date:** 2026-11-28
* **Status:** Finalized Design (Review Findings Resolved)

---

## 1. The Problem

When pasting classical Arabic poetry (`صدر * عجز`, first and second hemistichs separated by `*`) into proportional-font editors such as `omawrite`, hemistichs (`شطور`) end at uneven visual widths. Counting characters or relying on monospace terminal widths fails because Arabic letters have different glyph widths, contextual shapes, ligatures (`لا`), and zero-width combining diacritics (`تشكيل`). Manually inserting tatweel (`ـ`, `U+0640`) by eye is slow, error-prone, and often breaks Arabic orthography when placed after right-joining or non-joining letters, at word ends, or before combining marks.

## 2. Overview

`abyt` is a lightweight Python CLI tool (`uv`-managed, Python >= 3.12) that reads pasted Arabic poetry verses in `صدر * عجز` format from the terminal, measures the true shaped visual width of every hemistich against the target system Arabic font, and stretches shorter hemistichs using valid, balanced tatweel (`U+0640`) insertion so all hemistichs share the same visual width. It writes the result to a temporary `.txt` file in the system temp directory, opens it directly in `omawrite`, and cleans up the temporary file when `omawrite` exits (or saves to a user-specified path via `-o`).

## 3. Goals

* **True Visual Alignment:** Unify all hemistichs (`صدر` and `عجز`) in a pasted poem to the visual width of the widest hemistich using shaped glyph metrics matching `omawrite`.
* **Orthographic Correctness:** Insert tatweel (`U+0640`) strictly after non-final dual-joining Arabic letters and after all combining diacritics attached to that letter, never after right-joining/non-joining letters (`ا أ إ آ ٱ ة ى د ذ ر ز و ؤ ء`) or at word boundaries, while preserving the `لا` ligature by default.
* **Balanced Aesthetics:** Distribute tatweels across eligible words in a hemistich rather than over-stretching a single letter.
* **Frictionless Omawrite Workflow:** Accept consecutive pasted lines in the terminal (`صدر * عجز`), preserve the exact `صدر * عجز` line format, open the output immediately in `omawrite`, and remove the temporary file once `omawrite` closes (with optional `-o` for permanent output).

## 4. Non-Goals

* **No GUI/TUI Editor:** `abyt` will not provide an interactive text editor or visual preview window; `omawrite` serves as the viewer.
* **No Prosody (`عروض`, Arabic meter) Parsing:** `abyt` will not detect meter or auto-split verses that lack the `*` delimiter.
* **No Monospace Terminal Alignment:** `abyt` targets proportional rendering in `omawrite`, not monospace terminal column alignment.
* **No Persistent Config System in MVP:** CLI flags (`--font`, `-o`, `--no-open`) cover configuration without extra config files.

---

## 5. Technical Plan

### Architecture & Data Flow

`abyt` separates pure Unicode/shaping logic from terminal I/O and `omawrite` process management.

```mermaid
flowchart LR
    A["Terminal Paste / Stdin / File"] --> B["Parse Verses (صدر * عجز)"]
    B --> C["Normalize (Strip existing U+0640)"]
    C --> D["uharfbuzz Width Measurement"]
    D --> E["Target Width = max(all hemistichs)"]
    E --> F["Round-Robin Tatweel Justification"]
    F <-->|"Iterative Re-shape"| G["Re-measure Shaped Width"]
    G --> H["Format (صدر * عجز) -> Temp .txt / -o / stdout"]
    H --> I["Launch omawrite & Wait -> Cleanup Temp"]
```

### Components & Interfaces

1. **Font & Shaping (`src/abyt/shaper.py`)**
   * Resolves the Arabic `.ttf`/`.otf`/`.ttc` font path via `--font` or defaults to `fc-match -f '%{file}' ":lang=ar"` (e.g., `/usr/share/fonts/noto/NotoNaskhArabic-Regular.ttf`).
   * Path-like `--font` inputs (containing `/` or ending in `.ttf`/`.otf`/`.ttc`) must exist on disk or raise `RuntimeError` immediately without falling back to `fc-match`. Family-name inputs are queried via `fc-match -f '%{file}' "<family>:lang=ar"`, raising `RuntimeError` if `fc-match` is missing or returns an unusable path.
   * Loads the font once into `uharfbuzz.Face` / `uharfbuzz.Font` and exposes `measure_width(text: str) -> int`, returning total shaped `x_advance` in font design units (integer, avoiding floating-point drift).
   * Shapes text with `direction="rtl"`, `script="Arab"`, and `language="ar"` so contextual forms, `لا` ligatures, and kerning match Qt/HarfBuzz rendering in `omawrite`.

2. **Arabic Grapheme & Tatweel Engine (`src/abyt/arabic.py`)**
   * Parses each hemistich into words and grapheme clusters (`base + marks`), identifying combining marks via `unicodedata.category(ch) == "Mn"` (orphan leading marks attach to `Cluster("", marks)` and are non-eligible).
   * Normalizes inter-word whitespace to a single space `" "` on render and strips pre-existing `U+0640` before width calculation.
   * Identifies eligible insertion slots inside each word:
     * Base character must be an Arabic letter (excluding `U+0640` and right-joining/non-joining set `ا أ إ آ ٱ ة ى د ذ ر ز و ؤ ء`; `ئ` `U+0626` is dual-joining and eligible).
     * Must NOT be the final Arabic letter of the word.
     * Must NOT be `ل` followed immediately by `ا`/`أ`/`إ`/`آ`/`ٱ` (preserving the `لا` ligature) unless a fallback pass is needed when no other slots exist.
   * Exposes `render_with_tatweels(words: list[list[Cluster]], counts: dict[tuple[int, int], int]) -> str`, placing `counts[(word_idx, cluster_idx)]` copies of `U+0640` *after* the base letter's combining marks.

3. **Width Justification (`src/abyt/justify.py`)**
   * Returns `[]` immediately if `verses` is empty.
   * Computes `measure_width(h)` for every hemistich (`صدر` and `عجز`) across all verses and sets `target_width = max(widths)`.
   * For each shorter hemistich:
     * Orders eligible words by descending `Cluster` count (ties broken by logical order), and orders slots within each word medial-first (ascending distance from `(len(word) - 1) / 2`, ties broken in logical order). Builds a round-robin slot sequence (1st slot per word, 2nd slot per word, etc.) and cycles with `itertools.cycle` if additional tatweels are needed. Falls back to `protect_lam_alef=False` only if the primary pass yields zero slots.
     * If still zero eligible slots, emits a warning to `stderr` and leaves the hemistich unchanged.
     * Iteratively increments tatweel counts one at a time, measuring the re-shaped candidate width at each step, and stops when `abs(new_width - target_width) >= abs(curr_width - target_width)` or `new_width <= curr_width` (with a safety iteration cap).

4. **CLI & Omawrite Launcher (`src/abyt/cli.py` & `src/abyt/__init__.py`)**
   * CLI flags via stdlib `argparse`:
     * Optional positional `input_file` (reads from `stdin` if omitted).
     * `-o, --output <path>`: save permanently to `<path>` instead of a temporary file.
     * `-f, --font <path_or_family>`: custom font override.
     * `--no-open`: print to `stdout` (when `-o` is omitted, creating no temp file) or save to `-o` without launching `omawrite`.
   * Input handling: when `sys.stdin.isatty()`, prints a concise prompt to `stderr` (`Paste verses (صدر * عجز). Empty line or Ctrl+D to finish:`) and finishes on EOF or an empty line after at least one non-empty line. Empty input exits `0` with no output.
   * Line parsing: splits each non-empty line on `*` (requiring exactly 2 non-empty hemistichs). On malformed input, `RuntimeError`, `OSError`, or missing `omawrite` (`FileNotFoundError`), prints a clear message to `stderr` and exits with code `1`.
   * Temp file & lifecycle: when launching `omawrite` without `-o`, writes `صدر * عجز` lines (UTF-8) to a temporary `.txt` file in the system temp directory (`tempfile.gettempdir()`), runs `subprocess.run(["omawrite", str(tmp_path)])`, and removes `tmp_path` in a `finally:` block once `omawrite` exits.

---

## 6. Alternatives Considered

### 1. Character-Count or Monospace Width (`len()` / `wcwidth`)
* **Rejected because:** `omawrite` renders Arabic text with a proportional font (`Noto Naskh Arabic`), where glyph widths vary widely (`ا` vs `ش` vs `ـ`), contextual forms change advance widths, and diacritics have zero advance width. Equal character counts produce visibly ragged hemistichs in `omawrite`.

### 2. Pillow (`ImageFont.truetype`) or Pango (`PyGObject`) for Width Measurement
* **Rejected because:**
  * `Pillow` only shapes Arabic properly if compiled against `libraqm` + `fribidi` + `harfbuzz`, and silently falls back to broken unshaped Arabic when `raqm` is missing.
  * `Pango` requires heavy system bindings (`gobject-introspection`, `cairo`, `pango`) that complicate `uv` virtual environments.
  * `uharfbuzz` installs cleanly via `uv`, has zero GUI dependencies, and uses the same HarfBuzz shaping engine that Qt uses inside `omawrite`.

### 3. Naive Single-Word / First-Slot Tatweel Stretching
* **Rejected because:** Inserting all required tatweels after the first eligible letter creates an unnatural gap inside a single word while leaving the rest of the hemistich unstretched. Round-robin distribution (one tatweel per eligible word per pass) keeps word proportions balanced.

### 4. Fixed 2-Minute Timer for Temporary File Deletion
* **Rejected because:** A fixed background timer either deletes the file while the user is still reading/editing it in `omawrite`, blocks the terminal for 2 minutes, or leaks orphan files if the terminal is closed early. Waiting for the `omawrite` process to exit before deleting the temp file in a `finally:` block guarantees clean lifecycle management (with `-o` available if `omawrite` is used in a single-instance detached mode).

---

## 7. Detailed Implementation

All changes live inside `/home/basel/برمجة/python/abyt`. No existing files are deleted.

### Unified File & Execution Plan

1. **[`pyproject.toml`](../../pyproject.toml)** *(Modified)*
   * **What changes:** Add `uharfbuzz` to `project.dependencies`, and add `pytest` to `[dependency-groups].dev` (managed via `uv`). Update `project.description` to describe the CLI.
   * **Why:** `uharfbuzz` provides HarfBuzz shaping and advance-width measurement; `pytest` enables automated unit and CLI testing via `uv run pytest`.

2. **[`src/abyt/shaper.py`](../../src/abyt/shaper.py)** *(Created)*
   * **What changes:** Implement `resolve_font_path(font: str | None) -> Path` and `FontShaper` with `measure_width(text: str) -> int`.
   * **Why:** Decouples `fontconfig` and `uharfbuzz` (`direction="rtl"`, `script="Arab"`, `language="ar"`) from justification logic. Path-like `--font` values fail fast if missing; family names query `fc-match -f '%{file}'`.

3. **[`src/abyt/arabic.py`](../../src/abyt/arabic.py)** *(Created)*
   * **What changes:** Implement `Cluster(base: str, marks: str)`, `NON_JOINING_RIGHT_ONLY = frozenset("اأإآٱةىدذرزوؤء")`, `strip_tatweel(text: str) -> str`, `tokenize_words(hemistich: str) -> list[list[Cluster]]` (using `unicodedata.category(ch) == "Mn"` for combining marks), `eligible_slots(word: list[Cluster], protect_lam_alef: bool = True) -> list[int]` (explicitly excluding `U+0640`), and `render_with_tatweels(words: list[list[Cluster]], counts: dict[tuple[int, int], int]) -> str` (joining words with `" "` and placing `U+0640` after `cluster.marks`).
   * **Why:** Enforces Arabic orthographic invariants deterministically and makes them unit-testable without HarfBuzz.

4. **[`src/abyt/justify.py`](../../src/abyt/justify.py)** *(Created)*
   * **What changes:** Implement `parse_verses(lines: Iterable[str]) -> list[tuple[str, str]]` (skipping blank lines, splitting on `*`, raising `ValueError` with 1-based line number on invalid lines) and `justify_verses(verses: list[tuple[str, str]], shaper: FontShaper) -> list[tuple[str, str]]` (early-returning `[]` on empty input, ordering words by descending `Cluster` count and slots medial-first, cycling round-robin with `itertools.cycle`, falling back to `protect_lam_alef=False` if needed, warning to `stderr` on zero-slot hemistichs, and stopping when `abs(new_width - target_width) >= abs(curr_width - target_width)` or `new_width <= curr_width`).
   * **Why:** Accounts for contextual shaping/kerning changes after tatweel insertion and prevents infinite loops or empty-input crashes.

5. **[`src/abyt/cli.py`](../../src/abyt/cli.py)** *(Created)*
   * **What changes:** Implement `build_parser()` and `run_cli(argv: list[str] | None = None) -> int` supporting `input_file`, `-o/--output`, `-f/--font`, and `--no-open`. Reads TTY/piped `stdin` or `input_file`, exits `0` on empty input, catches `ValueError`/`RuntimeError`/`OSError` (including missing `omawrite`) to `stderr` with exit `1`, prints to `stdout` when `--no-open` is used without `-o`, and otherwise writes to a system temp `.txt` file (`tempfile.gettempdir()`), runs `omawrite`, and unlinks the temp file in `finally:`.
   * **Why:** Matches the terminal-paste + `omawrite` preview workflow cleanly while supporting scripted/piped usage.

6. **[`src/abyt/__init__.py`](../../src/abyt/__init__.py)** *(Modified)*
   * **What changes:** Replace the `main()` stub with a call to `cli.run_cli()` and `raise SystemExit(...)`.
   * **Why:** Keeps the existing `[project.scripts] abyt = "abyt:main"` entrypoint working.

7. **[`README.md`](../../README.md)** *(Modified)*
   * **What changes:** Document installation/execution with `uv run abyt`, paste instructions, CLI flags (`-o`, `-f`, `--no-open`), and `omawrite` integration.
   * **Why:** Replaces the empty `README.md` with clear user documentation.

8. **[`tests/test_arabic.py`](../../tests/test_arabic.py), [`tests/test_justify.py`](../../tests/test_justify.py), [`tests/test_cli.py`](../../tests/test_cli.py)** *(Created)*
   * **What changes:**
     * `test_arabic.py`: verify `ئ` is eligible, `ء` and `ا أ إ آ ٱ ة ى د ذ ر ز و ؤ` and `U+0640` are excluded, final letters are excluded, `لا` is protected by default, combining marks stay attached before `U+0640`, and pre-existing `U+0640` is stripped.
     * `test_justify.py`: verify width convergence with `FontShaper` (skipping cleanly if no system Arabic font is present in CI), deterministic round-robin distribution, zero-slot warning, empty-input handling, and malformed-line errors.
     * `test_cli.py`: verify `parse_verses`, `-o` output, `--no-open` `stdout` without temp file, missing `omawrite` handling, and mocked `subprocess.run(["omawrite", ...])` + temp file cleanup.
   * **Why:** Ensures orthographic correctness, visual-width convergence, and safe temp-file lifecycle.
