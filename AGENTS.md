# Repository Guidelines

## Project Structure & Module Organization

The installable Python package lives in `src/dual_jigsaw/`. Core data types and validation are in `model.py`; exact-search implementations are split across `solver.py`, `indexed_solver.py`, `z3_solver.py`, and `cp_sat_solver.py`; `cli.py` exposes the command-line interface. Add unit tests under `tests/`, generally mirroring the module name (for example, `test_metrics.py`). JSON fixtures and saved research results belong in `examples/`, interchange contracts in `schemas/`, utility entry points in `scripts/`, and generated illustrations in `visualizations/`. Keep broader experimental conclusions in `findings.md`, not in source comments.

## Build, Test, and Development Commands

- `python3 -m venv .venv && source .venv/bin/activate` creates an isolated environment.
- `python3 -m pip install -e '.[solver]'` installs the package plus Z3 and OR-Tools backends. Use `-e .` only when optional solver tests are not needed.
- `PYTHONPATH=src python3 -m unittest discover -s tests -v` runs the complete regression suite from a checkout.
- `PYTHONPATH=src python3 -m dual_jigsaw analyze examples/exact_two_trivial_3x4.json` exercises the CLI without installing it.
- `dual-jigsaw certify PUZZLE ASSEMBLY_A ASSEMBLY_B --backend cp-sat` runs an exact-two certification after editable installation.

There is no separate compilation step; packaging uses setuptools through `pyproject.toml`.

## Coding Style & Naming Conventions

Target Python 3.11 or newer. Follow existing PEP 8 conventions: four-space indentation, `snake_case` functions and modules, `PascalCase` classes, and uppercase module constants. Preserve type annotations, `from __future__ import annotations`, focused docstrings, and immutable `@dataclass(frozen=True, slots=True)` models where appropriate. No formatter or linter is configured, so keep imports grouped as standard library then local package, and match surrounding line wrapping.

## Testing Guidelines

Tests use the standard-library `unittest` framework. Name files `test_<area>.py`, classes `<Subject>Tests`, and methods `test_<behavior>`. Add regression fixtures to `examples/` only when they are useful beyond one test; otherwise use builders in `tests/helpers.py`. Run the full suite before submitting. CP-SAT tests require the `solver` extra, and large certification cases can take longer than ordinary unit tests.

## Commit & Pull Request Guidelines

Recent commits use short, imperative, sentence-case subjects such as `Add checkpointed proof search for 1000-piece candidate`. Keep each commit focused and include updated tests or fixtures with behavioral changes. Pull requests should explain the problem and approach, list commands run, link relevant issues or research notes, and call out changes to schemas or saved results. Include before/after images when modifying SVG output or other visualizations.
