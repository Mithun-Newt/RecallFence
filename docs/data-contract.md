# RecallFence JSONL contract v1

Call the Python loader with three paths in golden, baseline, candidate order.
Run this example from the repository root after `uv sync --locked`.

```python
from pathlib import Path
from recallfence.jsonl import load_inputs

root = Path("tests/fixtures")
inputs = load_inputs(root / "golden.jsonl", root / "baseline.jsonl", root / "candidate.jsonl")
assert inputs.candidate["empty"].results == []
```

Each UTF-8 file contains one JSON object per physical line, with LF or CRLF
line endings. A final newline is optional. Blank lines, duplicate JSON keys,
unknown fields, missing fields and nulls are invalid. Strings must contain a
non-whitespace character. Values are compared exactly, preserving case,
whitespace and Unicode normalization. Numbers and booleans cannot stand in
for strings. Integers exclude floats, booleans and numeric strings.

## Valid three-file example

**golden.jsonl**

```jsonl
{"kind":"golden","schema_version":"1","dataset_id":"demo","dataset_version":"v1","source_revisions":{"guide":"r1"}}
{"query_id":"q1","query":"Find 🌍é中","expected":[{"document_id":"guide","revision":"r1","start":1,"end":4}]}
```

**baseline.jsonl**

```jsonl
{"kind":"baseline","schema_version":"1","dataset_id":"demo","dataset_version":"v1","source_revisions":{"guide":"r1"}}
{"query_id":"q1","results":[{"rank":1,"document_id":"guide","revision":"r1","start":0,"end":5}]}
```

**candidate.jsonl**

```jsonl
{"kind":"candidate","schema_version":"1","dataset_id":"demo","dataset_version":"v1","source_revisions":{"guide":"r1"}}
{"query_id":"q1","results":[]}
```

### File headers

Line 1 identifies the file role. The three header schemas extend
`DatasetMetadata` with a fixed `kind`.

| Schema | Required kind | Remaining lines |
| --- | --- | --- |
| GoldenHeader | `"golden"` | GoldenQuery |
| BaselineRun | `"baseline"` | RetrievalResults |
| CandidateRun | `"candidate"` | RetrievalResults |

The common fields must agree across all files.

| Field | Meaning |
| --- | --- |
| schema_version | String `"1"` selects this wire format. |
| dataset_id | String identifying the evaluation dataset. |
| dataset_version | String identifying a specific edition of that dataset. |
| source_revisions | Nonempty object mapping document IDs to revision strings. Include every referenced document, even distractors, in all three headers. Key order is immaterial. |

### EvidenceSpan and RankedResult

Every span has a string `document_id`, the matching string `revision` from
the header, and integer offsets satisfying `0 <= start < end`.
Use zero-based, half-open Unicode code point positions in the exact source
revision. For `A🌍é中BCD`, Python's `source[1:4]` gives `🌍é中`. The emoji
occupies one position. A combining mark counts separately. Convert byte or
UTF-16 offsets before exporting. Preserve original line endings.

Visually identical text can still have different offsets. In the precomposed
form `"Caf\u00e9!"` the `\u00e9` is one code point, so the accent is
`[3, 4)` and `"Caf\u00e9!"[3:4]` is `"\u00e9"`; the `!` is `[4, 5)`. In the
decomposed form `"Cafe\u0301!"` the accent is `e` plus a combining acute
accent, two code points, so it is `[3, 5)` and `"Cafe\u0301!"[3:5]` is
`"e\u0301"`; the `!` moves to `[5, 6)`. Both strings look like `Café!`, but
their lengths are 5 and 6. Annotate the exact form stored in the source
revision. Normalizing the text after annotating it changes the length, so
the old offsets then slice different characters: after NFC normalization the
decomposed `[3, 5)` span gives `"\u00e9!"` instead of the accent alone.

**The caller supplies all offsets and revision metadata.** RecallFence checks
interval structure and agreement between declarations. It has no source
documents and cannot verify document content, length, revision authenticity
or whether a span contains the intended evidence.

A `RankedResult` adds a positive integer `rank` to the four span fields.
Overlapping intervals and changes to chunk boundaries are valid.

### Query records and alignment

- `GoldenQuery` requires string `query_id`, string `query` and a nonempty
  `expected` array of EvidenceSpan objects. Supply at least one query.
  Optional `critical` accepts only JSON booleans and defaults to false.
  Comparison preserves this flag without changing scores or weighting.
- `RetrievalResults` requires string `query_id` and a `results` array of
  RankedResult objects in contiguous rank order starting at 1.
- Every query ID must occur exactly once in each file. Row order may differ.
  An empty array records a completed retrieval with no hits. Omitting the
  query row is an input error.

The returned `Inputs` contains the golden header as `metadata` and three
dictionaries keyed by query ID. Validation stops at the first error.
`InputError` includes the path and one-based line number. A missing row
points to the next line at EOF. File access errors propagate as `OSError`.

## Invalid examples

Each line below independently replaces candidate line 2 in the example.

```jsonl
{"query_id":"q1","results":[{"rank":1,"document_id":"guide","revision":"r1","start":4,"end":4}]}
{"query_id":"q1","results":[{"rank":1,"document_id":"guide","revision":"r2","start":1,"end":4}]}
{"query_id":"q1","results":[{"rank":2,"document_id":"guide","revision":"r1","start":1,"end":4}]}
{"query_id":"q1"}
{"query_id":"unknown","results":[]}
```

In order, these contain an empty interval, a conflicting revision, a skipped
first rank, an absent results field and an unexpected ID. Repeating the valid
candidate row produces a duplicate on line 3. Removing it produces
`candidate.jsonl:2: missing query ID 'q1' at EOF`.

An incompatible candidate header would fail on line 1 because the golden
dataset uses version `v1`.

```jsonl
{"kind":"candidate","schema_version":"1","dataset_id":"demo","dataset_version":"v2","source_revisions":{"guide":"r1"}}
```

## Reproducible fixtures

The checked-in files under `tests/fixtures` use the synthetic source above.
The baseline always returns [1, 4). The candidate rows cover an exact hit
(`success`), an unrelated interval (`missing`), two overlapping chunks
(`overlap`), a wider chunk (`changed`) and zero hits (`empty`).
Substitute `incompatible.jsonl` for the candidate to trigger a revision
conflict on line 2. See [metrics](metrics.md) for fixture scores.
