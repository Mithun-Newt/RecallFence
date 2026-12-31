# RecallFence

Catch RAG retrieval regressions in pull requests by checking which source
passages disappeared from the top K results. RecallFence compares ranked
JSONL exports using document IDs, revisions and character offsets. It runs
locally without a model, API key or vector database.

[PyPI](https://pypi.org/project/recallfence/) · [GitHub release v0.1.0](https://github.com/Mithun-Newt/RecallFence/releases/tag/v0.1.0)

## Install and run the demo

Use Python 3.11 or newer. The demo includes its own synthetic data.

```sh
pip install recallfence
recallfence demo
```

**Exit 1 is intentional.** The candidate retrieves more evidence overall,
but loses ten required characters of the critical rollback instructions.
The demo runs offline after setup.

| Synthetic demo at K=5 | Baseline | Candidate |
| --- | ---: | ---: |
| Evidence recall | 50% | 87.5% |
| Evidence MRR | 0.50 | 0.75 |
| Fully satisfied queries | 2 of 4 | 3 of 4 |

```text
RecallFence | Synthetic demo | K=5 | FAIL
Queries: 4 | Regressions: 1 | Critical failures: 1
…
Failed checks: max_critical_regressions
```

These measurements describe four synthetic queries. The wider chunk for
`boundaries` retains all required evidence. The `rollback` query loses
`manual@v1 [20,30)`. The two other queries recover their evidence.

## Run a passing comparison from source

The [quick start](https://github.com/Mithun-Newt/RecallFence/blob/main/docs/quick-start.md) walks through installation and the
[standard-library lexical retriever](https://github.com/Mithun-Newt/RecallFence/blob/main/examples/lexical/retrieve.py). From
the repository root in PowerShell, use uv to set up the development environment.

```powershell
uv sync --locked
```

To repeat the demo from source, run `uv run --locked recallfence demo`.
For a passing check, generate and compare the lexical results.

```powershell
uv run --locked python examples/lexical/retrieve.py | Set-Content -Encoding ascii candidate.jsonl
uv run --locked recallfence compare --golden examples/lexical/golden.jsonl --baseline examples/lexical/baseline.jsonl --candidate candidate.jsonl --policy examples/lexical/policy.yaml
```

Both synthetic queries pass. The exporter escapes Unicode for ASCII-safe
JSON. For other exporters, preserve UTF-8 without a byte order mark.
Add `--format json --output report.json` for automation or
`--format markdown` for a GitHub job summary.

## Integrate

1. Annotate required spans in a [golden dataset](https://github.com/Mithun-Newt/RecallFence/blob/main/docs/data-contract.md).
2. Export ranked results for the same query IDs and source revisions.
3. Choose [regression limits](https://github.com/Mithun-Newt/RecallFence/blob/main/docs/policy.md). Defaults permit recall and
   MRR drops of 0.02 and 0.03 respectively and zero critical failures.
4. Follow the [GitHub Actions guide](https://github.com/Mithun-Newt/RecallFence/blob/main/docs/integration.md) to keep the
   evaluator and reference inputs on a trusted base revision.

## Limits and trust

RecallFence checks declared intervals and revisions. It cannot verify
source contents, authenticate candidate exports or judge answer quality.
Every marked span is required. Comparisons and reports are held in memory.
Identifiers remain visible in reports. Read [SECURITY.md](https://github.com/Mithun-Newt/RecallFence/blob/main/SECURITY.md)
before processing untrusted records.

[CLI and exit codes](https://github.com/Mithun-Newt/RecallFence/blob/main/docs/cli.md) · [Metric definitions](https://github.com/Mithun-Newt/RecallFence/blob/main/docs/metrics.md) ·
[Architecture](https://github.com/Mithun-Newt/RecallFence/blob/main/docs/architecture.md) · [Contributing](https://github.com/Mithun-Newt/RecallFence/blob/main/CONTRIBUTING.md) ·
[Changelog](https://github.com/Mithun-Newt/RecallFence/blob/main/CHANGELOG.md) · [Apache-2.0](https://github.com/Mithun-Newt/RecallFence/blob/main/LICENSE)
