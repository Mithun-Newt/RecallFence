# Your first retrieval check

Use Python 3.11 or newer from the root of a RecallFence checkout.
For development, run `uv sync --locked`. To try a reviewed wheel instead,
run `python -m pip install dist/recallfence-0.1.0-py3-none-any.whl`
inside an activated virtual environment and omit `uv run --locked` below.
Dependency installation may require network access.

## 1. See a failing gate

```powershell
uv run --locked recallfence --version
uv run --locked recallfence demo
$LASTEXITCODE
```

Expect version 0.1.0 and exit 1 from the demo. At K=5 the synthetic
candidate recovers setup and upgrade instructions, but loses half the
rollback evidence. A critical failure overrides the aggregate improvement.

## 2. Generate candidate records

Use a new output filename to avoid overwriting existing data.
From the repository root in PowerShell, run

```powershell
uv run --locked python -I -S examples/lexical/retrieve.py | Set-Content -Encoding ascii candidate.jsonl
Get-Content candidate.jsonl
```

On macOS or Linux use `python3 -I -S examples/lexical/retrieve.py > candidate.jsonl`.
The script uses only the standard library and emits ASCII-safe JSONL.

[retrieve.py](../examples/lexical/retrieve.py) scans original document lines
with regular expressions. Each query and chunk is scored by the number of
distinct shared case-folded words. Positive hits sort by descending score,
then document ID and offsets. Ranks start at 1. The generator never uses
the expected intervals to select hits.

For `Release checklist ✅\nRollback restores the previous build.`, the
second line spans [20,57). The check mark occupies one Unicode code point.
The exporter takes offsets before case folding and gets the revision
from its own document map. Empty hit lists must still be exported.

## 3. Check the result

```powershell
uv run --locked recallfence compare --golden examples/lexical/golden.jsonl --baseline examples/lexical/baseline.jsonl --candidate candidate.jsonl --policy examples/lexical/policy.yaml --k 5
$LASTEXITCODE
```

Expect PASS, exit 0, recall 1.0 and MRR 1.0 for both runs. To inspect the
output in automation add `--format json --output report.json`. When switching
to your data, use the [contract](data-contract.md) and [integration
guide](integration.md). Exit 2 indicates invalid data or arguments, 3
indicates a dataset or source conflict, and 4 indicates an internal failure.
