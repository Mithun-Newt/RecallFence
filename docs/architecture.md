# Phase 1 architecture

The installed `recallfence` script calls `recallfence.cli:app`. Typer parses
arguments and renders help. With no arguments the command prints help and
exits successfully. For `--version`, Python reads the installed distribution
metadata and Rich prints one line. Unknown options return exit code 2.

The src layout makes tests import the installed package, so a missing package
in the build configuration is easier to catch. The package initializer has no
side effects. Future comparison logic should accept data independently of
Typer and Rich so a CI runner can reuse it. No evaluation or storage interface
is defined yet.

## Tool choices

| Tool | Role |
| --- | --- |
| Python 3.11+ | Provides native type syntax and standard library distribution metadata. |
| uv | Resolves dependencies, locks versions across Python versions and manages the local environment. |
| Hatchling | Builds wheels and source archives from pyproject.toml without a setup script. |
| Typer | Derives the CLI and help text from typed arguments. |
| Rich | Handles terminal rendering for the version line and Typer help. |
| Pydantic v2 | Reserved for validating future evidence records. Included in the requested stack but unused by the CLI. |
| pytest | Runs smoke tests and parameterizes the two ways to request help. |
| Hypothesis | Available for future property tests of span boundaries. Phase 1 has no span operations to test. |
| Ruff | Checks imports, common errors and formatting with one tool. |
| mypy | Checks source and test annotations in strict mode against the minimum Python version. |
| GitHub Actions | Exercises the locked environment and package build on pushes and pull requests with read-only repository access. |

Development tools live in the dev dependency group so installing the wheel
does not pull in the test suite or static checkers. CI uses locked installs
to catch drift between declared requirements and the lockfile. The build
runs separately in isolation to check packaging without local source overrides.
