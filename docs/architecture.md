# RecallFence architecture

The installed `recallfence` script calls `recallfence.cli:app`. Typer parses
arguments and renders help. With no arguments the command prints help and
exits successfully. For `--version`, Python reads the installed distribution
metadata and Typer prints one line. Unknown options return exit code 2.

The src layout makes tests import the installed package, so a missing package
in the build configuration is easier to catch. The package initializer has no
side effects. Evaluation is independent of Typer and Rich.

## Input validation

`recallfence.contracts` defines strict Pydantic records for the
[JSONL contract](data-contract.md). Run headers identify the role of each
file. Both runs share one ranked result format.

`recallfence.jsonl.load_inputs` reads one binary line at a time so UTF-8
errors point to the correct line. It checks document revisions against the
caller’s manifest and indexes validated records by query ID for order-independent
alignment. Memory use grows with the total number of records and spans.
No source documents are loaded. The loader has no CLI dependency.

## Evaluation

`recallfence.intervals` computes source-aware intersections, unions and
differences. `recallfence.engine.evaluate` scores one validated ranked list.
`compare` accepts the existing in-memory Inputs object and returns typed
dataclasses in query ID order. Neither operation reads files or prints output.
See [metrics](metrics.md) for the algorithm and regression definition.

## Policy and presentation

`policy.decide` uses exact character counts and completion ranks from the
comparison to check inclusive limits. It never alters scores. `reports.Report`
renders the same decision in all three formats. The CLI selects the destination
and maps errors to exit codes. Demo JSONL resources travel inside the Python
package and pass through the same loader, comparison and policy functions.

## Integration and distribution

The [lexical example](../examples/lexical/retrieve.py) has no RecallFence
imports. It demonstrates a JSONL boundary between retrieval and evaluation.
The [pull request workflow](integration.md) uses different runners to
generate and evaluate candidate records. Project CI separately builds
distributions, then checks the installed wheel in a disposable environment
outside the checkout. See the [contributor guide](../CONTRIBUTING.md)
for verification commands.

## Tool choices

| Tool | Role |
| --- | --- |
| Python 3.11+ | Provides native type syntax and standard library distribution metadata. |
| uv | Resolves dependencies, locks versions across Python versions and manages the local environment. |
| Hatchling | Builds wheels and source archives from pyproject.toml without a setup script. |
| Typer | Derives the CLI and help text from typed arguments. |
| Rich | Renders comparison tables and Typer help. |
| Pydantic v2 | Enforces strict record types and validates intervals and rank order. |
| pytest | Runs smoke tests and parameterizes the two ways to request help. |
| Hypothesis | Exercises interval boundaries across generated integer pairs. |
| Ruff | Checks imports, common errors and formatting with one tool. |
| mypy | Checks source and test annotations in strict mode against the minimum Python version. |
| GitHub Actions | Exercises the locked environment and package build on pushes and pull requests with read-only repository access. |

Development tools live in the dev dependency group so installing the wheel
does not pull in the test suite or static checkers. CI uses locked installs
to catch drift between declared requirements and the lockfile. The build
runs separately in isolation to check packaging without local source overrides.
