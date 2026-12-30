# CLI reference

```text
recallfence [--help] [--version]
recallfence demo
recallfence compare --golden PATH --baseline PATH --candidate PATH
                    [--k INTEGER] [--policy PATH]
                    [--format terminal|json|markdown] [--output PATH]
```

No arguments shows help. The [input files](data-contract.md) must have
matching query IDs, datasets and source revisions. K defaults to 5 and
must be positive. Omit the policy path to use the [built-in limits](policy.md).
The default report is a Rich terminal table. Diagnostics go to stderr.
The report goes to stdout unless an output path is supplied. The parent
directory must exist. An existing report is replaced atomically, including
on a policy failure. An input file cannot be the output.

`demo` evaluates bundled synthetic data offline at K=5 with the default policy.
The rollback query loses manual@v1 [20,30). The boundaries query receives
a wider chunk covering the same evidence. Setup and upgrade recover all
their evidence. The demo intentionally returns 1.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Policy passed, or help/version succeeded |
| 1 | Completed comparison violated at least one limit |
| 2 | Invalid arguments, file access, malformed data, missing or extra query IDs, or invalid policy |
| 3 | Dataset ID, dataset version, source manifest, document identity or revision conflict |
| 4 | Unexpected comparison or reporting failure |

## Reports

Terminal and GitHub Markdown reports include aggregate metrics, per-query
deltas, critical failures, lost and recovered intervals, and failed check
names. In a GitHub Actions shell, append the report with
`recallfence compare --golden golden.jsonl --baseline baseline.jsonl --candidate candidate.jsonl --format markdown >> "$GITHUB_STEP_SUMMARY"`.
The process still returns its policy exit code. Use shell redirection for
appending because `--output` replaces the destination.

JSON schema version 1 uses a single object with sorted keys, stable query ID
order, no timestamps, UTF-8 bytes and a trailing newline. The following fields
are always present.

| Fields | Values |
| --- | --- |
| schema_version, k, synthetic, status | Integer 1, positive integer, bundled demo flag, PASS or FAIL |
| policy | Version and critical count as integers, decimal drop limits as exact strings |
| failed_checks | Array of failed policy field names |
| critical_failures, regressions | Arrays of query IDs, independent of allowed limits |
| baseline, candidate | Objects containing numeric recall, mrr and integer fully_satisfied |
| recall_delta, mrr_delta | Numeric candidate minus baseline changes |
| queries | Array of the records below |

Each query contains query_id, critical, recall_delta, mrr_delta, baseline,
candidate, lost and recovered. Each side contains recall, mrr (per-query
reciprocal rank), satisfied, covered_chars, expected_chars and completion_rank
(integer or null). Lost and recovered arrays contain [evidence spans](data-contract.md).
JSON preserves original identifiers with JSON escaping. Markdown encodes
punctuation in untrusted cells and terminal output treats identifiers as
literal text. Reports omit query text and source content. Review identifiers
before sharing reports.
