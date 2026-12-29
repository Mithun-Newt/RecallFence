# RecallFence

RecallFence is a Python CLI for detecting retrieval regressions in
retrieval-augmented generation (RAG) applications. The planned comparison
will check whether baseline and candidate results cover the same evidence
spans in source documents, even when chunk boundaries change.

**Phase 1** provides help and version information only. The included GitHub
Actions workflow checks this project. Retrieval evaluation is still planned.

## Run from a checkout

With uv and Python 3.11 or newer, run from the repository root in PowerShell.

```powershell
uv sync --locked
uv run --locked recallfence --help
uv run --locked recallfence --version
```

The version command prints `RecallFence 0.1.0`. Running without arguments
shows help.

See [architecture](docs/architecture.md) for dependency choices and
[contributing](CONTRIBUTING.md) for verification commands.

Licensed under [Apache-2.0](LICENSE).
