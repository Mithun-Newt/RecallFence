# Contributing

Install uv and use Python 3.11 or newer. From the repository root, run these
PowerShell commands. The first command creates the local environment.

```powershell
uv sync --locked
uv run --locked ruff format --check .
uv run --locked ruff check .
uv run --locked mypy
uv run --locked pytest -q
uv run --locked recallfence --help
uv run --locked recallfence --version
uv build --no-sources
```

Use `uv run ruff format .` to apply formatting. When changing dependencies,
update pyproject.toml, run `uv lock`, and include uv.lock in the same change.
Review the lockfile diff for unrelated upgrades.

Keep pull requests focused. Describe observable changes and include a regression
test for each fix. Use synthetic examples to keep private documents out of fixtures.
CI is configured for Linux and Windows with Python 3.11 through 3.14.
After building, CI runs `uv run --locked python -I scripts/check_wheel.py`.
This installs the wheel and dependencies into a new temporary environment.
Run it locally only when installation is permitted.

See the [starter tasks](docs/good-first-issues.md) for scoped contributions
and [security policy](SECURITY.md) for private reporting guidance.
