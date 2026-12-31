# Your first retrieval check

## 1. Install and run the demo

Use Python 3.11 or newer in an activated virtual environment. Install from
[PyPI](https://pypi.org/project/recallfence/) and run the bundled demo without
cloning the repository.

```sh
pip install recallfence
recallfence demo
```

**Expect FAIL and exit 1.** In PowerShell, check `$LASTEXITCODE` immediately
after the demo. At K=5 the synthetic
candidate recovers setup and upgrade instructions, but loses half the
rollback evidence. A critical failure overrides the aggregate improvement.

Check your installed version with `recallfence --version`. See the
[v0.1.0 release](https://github.com/Mithun-Newt/RecallFence/releases/tag/v0.1.0)
for the corresponding source code.

## 2. Generate candidate records

The remaining steps use the repository's lexical example. Open PowerShell
at the checkout root. For development, run `uv sync --locked`, then
`uv run --locked recallfence --version` and `uv run --locked recallfence demo`.
If you already installed with pip, omit `uv run --locked` below. The same
applies if you installed a reviewed wheel with `python -m pip install <wheel-path>`.

Use a new output filename to avoid overwriting existing data.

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
indicates a [dataset or source conflict](cli.md#troubleshooting-exit-code-3),
and 4 indicates an internal failure.
