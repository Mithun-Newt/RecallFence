# Evidence-aware retrieval metrics

RecallFence measures whether a ranked list covers required source characters.
These are evidence-aware variants of conventional recall and mean reciprocal
rank. A relevant chunk can contribute partial credit to recall. Reciprocal
rank requires the whole evidence set, possibly across several chunks.

## Python example

Run from the repository root in the uv environment.

```python
from pathlib import Path

from recallfence.engine import compare
from recallfence.jsonl import load_inputs

root = Path("tests/fixtures")
inputs = load_inputs(root / "golden.jsonl", root / "baseline.jsonl", root / "candidate.jsonl")
report = compare(inputs, k=2)
print(report.candidate)
for row in report.regressions:
    print(row.query_id, row.recall_delta, row.mrr_delta, row.lost, row.recovered)
```

Use `evaluate(expected, run, k)` for one query, where `expected` contains
EvidenceSpan objects and `run` is a RetrievalResults record. Use the
[JSONL loader](data-contract.md) to validate manifests and query alignment
before comparing files. The engine trusts validated record fields.

## Definitions

A position is the triple (document ID, revision, Unicode code point index).
A span [start, end) represents exactly end − start positions. Only identical
document IDs and revisions match. A different revision contributes no overlap
in a standalone evaluation. The loader rejects incompatible input manifests.

For query q let E be the union of expected spans. Let C(i) be the intersection
of E with the union of retrieved spans at ranks 1 through i. Use all available
results when i exceeds the list length. Vertical bars count unique positions.

| Output | Formula |
| --- | --- |
| Evidence Recall@K | R(q) = ∣C(K)∣ / ∣E∣ |
| Completion rank | t = min { i ≤ K such that ∣C(i)∣ = ∣E∣ } |
| Evidence reciprocal rank@K | RR(q) = 1/t if t exists, otherwise 0 |
| Aggregate recall | Σ R(q) / N |
| Evidence MRR@K | Σ RR(q) / N |
| Fully satisfied count | Σ 1[∣C(K)∣ = ∣E∣] |
| Newly lost | C_baseline(K) ∖ C_candidate(K) |
| Newly recovered | C_candidate(K) ∖ C_baseline(K) |

N is the number of queries. Each query has equal weight, including queries
with empty retrievals, which score zero. Empty datasets, empty expected sets
and nonpositive or noninteger K (including booleans) raise ValueError.

The per-query `mrr` field holds RR(q). Deltas are candidate minus baseline,
and aggregate deltas are means of query deltas. Satisfaction uses exact
integer lengths even if displayed recall rounds to 1. A regression is a query
with any lost evidence or a decrease in reciprocal rank. This includes
replacement of one passage by another at equal recall. Recovered intervals
are retained independently. The `critical` flag does not change scores.

After scoring, the CLI applies the [regression policy](policy.md). It fails
if the mean recall drop, MRR drop or critical failure count exceeds its
limit. A critical failure occurs when a critical query was fully satisfied
at K in the baseline but is no longer fully satisfied at K in the candidate.

## Worked examples

For document A, [0,5) and [3,8) combine to eight positions. Document B adds
[0,2), giving ten required positions. At K=2 the baseline returns A[0,6)
twice. The candidate returns B[0,2) then A[4,10). Only A[4,8) contributes
from that second chunk. Both recalls are 6/10 and both reciprocal ranks are
zero. The candidate lost A[0,4) and recovered A[6,8) and B[0,2). Adding
A[0,5) at rank 3 completes the candidate, giving recall 1 and RR 1/3.

In the five checked-in queries the baseline always covers [1,4) at rank 1.
For overlap, the candidate first covers [1,3), then adds [3,4). Its recall
rises from 2/3 to 1 and its reciprocal rank rises from 0 to 1/2.

| K | Baseline recall / MRR | Candidate recall / MRR | Satisfied baseline → candidate |
| --- | --- | --- | --- |
| 1 | 1 / 1 | 8/15 / 0.4 | 5 → 2 |
| 2 | 1 / 1 | 0.6 / 0.5 | 5 → 3 |

At K=2 the candidate recalls are 1, 0, 0, 1, 1 in sorted query ID order.
The corresponding reciprocal ranks are 1, 0, 0, 1/2, 1.

## Algorithm and cost

1. Sort expected spans by source and offset. Merge overlapping or touching
   spans of the same source.
2. Sort the top K chunks by source and start while retaining original ranks.
   Sweep required intervals left to right. A min-heap tracks ranks and ends.
   Discard expired entries when they reach the top. Advance to the next
   chunk start, active minimum-rank chunk end or required interval end.
3. Each covered segment's minimum active rank is the first prefix that covers
   it. The maximum of these first ranks is the earliest prefix covering
   everything if the integer covered length equals the required length.
4. Merge covered segments and subtract the two unions in both directions
   using ordered scans. Return intervals in source order and queries by ID.

For E input spans and T = min(K, available results), each run takes
O((E + T) log(E + T + 1)) time and O(E + T) working space per query.
Each chunk enters and leaves the heap at most once. Sorting dominates
interval differences as well. Comparison adds O(N log N) for query ordering
and retains per-query results and their output intervals. Costs are
independent of document length under constant-cost integer operations.

## Limitations

Offsets and revisions are caller declarations. The engine cannot validate
the underlying text, judge semantic equivalence, or measure answer quality.
All expected spans are required. Alternative sufficient sets are unsupported.
Duplicate chunks consume ranks even though they add no repeated coverage.
Equivalent unions guarantee equal recall, while different prefix coverage
can change reciprocal rank. Ratios use floating-point arithmetic.
