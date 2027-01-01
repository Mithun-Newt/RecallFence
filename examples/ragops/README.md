# Experimental RAGOps trace adapter

This standalone Python 3.11+ example converts two saved retrieval runs into
RecallFence v0.1 inputs. It uses only the standard library. The separate
comparison step needs an existing RecallFence installation. No network,
model, external RAGOps code or live data is needed for the synthetic demo.

## Two-minute demo

From the RecallFence repository root, with Python 3.11+ and RecallFence on
PATH, run these two commands in PowerShell or a POSIX shell. Choose a new
output directory if `build/ragops-demo` already exists. Run the second command
only if the first succeeds.

```sh
python -I -S examples/ragops/adapter.py --snapshot examples/ragops/fixtures/snapshot.json --cases examples/ragops/fixtures/cases.jsonl --baseline examples/ragops/fixtures/baseline.jsonl --candidate examples/ragops/fixtures/lost.jsonl --output build/ragops-demo
recallfence compare --golden build/ragops-demo/golden.jsonl --baseline build/ragops-demo/baseline.jsonl --candidate build/ragops-demo/candidate.jsonl --k 1
```

**Expect FAIL and exit 1 from compare.** The synthetic candidate retains
only 5 of the 14 required characters in `admin approval`. Inspect
`build/ragops-demo/mapping-audit.json` for the trace IDs and source offsets.
For a passing run, use `boundaries.jsonl` instead of `lost.jsonl` and a fresh
directory in both commands.

## What has been verified

On the [pinned public benchmark](https://github.com/iitking/RAGOps/tree/2fde283c12ad4f01186b1a8291f6f095bb1479c5/data),
strict matching mapped 11 of 46 answerable cases. Opt-in inline-code mapping
mapped **45/46 answerable cases and 45/50 overall**, including 34 additional
cases. Four questions have no reference evidence. One passage
(`fastapi-0017`) still differs from the source. Neither mode found ambiguity.
These counts measure reference mapping, not retrieval accuracy.

In separate **synthetic retrieval** experiments on both eligible subsets,
full and expanded source windows passed at K=1. Keeping only the first half
of the required characters (rounded down) failed recall and MRR checks.
No live RAGOps export or running retriever has been verified.

## Run all five examples

From the repository root in PowerShell, with the existing development
environment, run the following. Use the default native exit-code handling
(`$PSNativeCommandUseErrorActionPreference` off). Two adapter rejections on
stderr and one policy failure are deliberate. Each run uses a new directory.

```powershell
$example = 'examples/ragops'
$f = "$example/fixtures"
$py = '.venv/Scripts/python.exe'
$cli = '.venv/Scripts/recallfence.exe'
$out = Join-Path $env:TEMP ("rf-ragops-" + [guid]::NewGuid())
$out
foreach ($name in 'identical','boundaries','lost','ambiguous','wrong') {
    $cases = if ($name -eq 'ambiguous') { 'ambiguous' } else { 'cases' }
    $run = if ($name -eq 'ambiguous') { 'identical' } else { $name }
    $dir = Join-Path $out $name
    & $py -I -S "$example/adapter.py" --snapshot "$f/snapshot.json" --cases "$f/$cases.jsonl" --baseline "$f/baseline.jsonl" --candidate "$f/$run.jsonl" --output $dir
    $code = $LASTEXITCODE
    $audit = Get-Content -Raw "$dir/mapping-audit.json" | ConvertFrom-Json
    "$name adapter=$code status=$($audit.status)"
    if ($name -in 'ambiguous','wrong') {
        if ($code -ne 2 -or $audit.status -ne 'rejected' -or (Test-Path "$dir/*.jsonl")) { throw $name }
        continue
    }
    if ($code -ne 0 -or $audit.status -ne 'ok') { throw $name }
    $report = & $cli compare --golden "$dir/golden.jsonl" --baseline "$dir/baseline.jsonl" --candidate "$dir/candidate.jsonl" --k 1 --format json
    $code = $LASTEXITCODE
    $r = $report | ConvertFrom-Json
    "compare=$code $($r.status) recall=$($r.candidate.recall) mrr=$($r.candidate.mrr)"
    $expected = if ($name -eq 'lost') { 1 } else { 0 }
    if ($code -ne $expected) { throw $name }
}
```

| Candidate | Expected at K=1 |
| --- | --- |
| identical | PASS, 14/14 characters, MRR 1 |
| boundaries | PASS, overlapping chunks with different boundaries, 14/14, MRR 1 |
| lost | FAIL, 5/14, MRR 0, missing [23,32) |
| ambiguous | Conversion rejected because `approval` appears twice |
| wrong | Conversion rejected because the candidate declares the wrong digest |

The baseline covers `admin approval` at [18,32). The lost case retains only
`admin`. In boundaries the first window [17,34) contains a space on each
side. The exported text matches [18,33) exactly. Inspect the recorded change
with `Get-Content "$out/boundaries/mapping-audit.json"`.

## Input agreement

All bundled fixtures are synthetic. The traces contain just the relevant fields from
[RAGOps query events](https://github.com/iitking/RAGOps/blob/2fde283c12ad4f01186b1a8291f6f095bb1479c5/app/api.py#L343-L364).
The snapshot and per-run manifests are additional adapter inputs.

- `--snapshot` is a UTF-8 JSON object with dataset_id, dataset_version and
  documents keyed by stable ID. Freeze the already normalized strings used
  at indexing time. Hash their exact decoded UTF-8 text with SHA-256, preserving
  case, line breaks and whitespace. The adapter performs no normalization.
- `--cases` contains one JSON object per line with a unique id, question,
  source_document_id and nonempty reference_contexts. All passages must be
  required and each must occur exactly once in the selected view. The optional
  critical flag defaults to false. Unanswerable, ambiguous or unmatched cases
  reject the entire conversion. Curate evidence independently before retrying.
- `--baseline` and `--candidate` are separate JSONL exports. Each must have
  a companion JSON manifest with the same stem, e.g. [baseline.json](fixtures/baseline.json).
  Record the full source_revisions map at index build time and trace_to_query
  when collecting requests. Each case needs exactly one /query trace per run
  with matching question text. An explicit empty retrieved_chunks list is
  valid. Missing, duplicate, extra or sanitized mismatches are rejected.
- Array order supplies ranks starting at 1. The adapter ignores scores,
  answers and citations. Every retrieved document_id and metadata.start_char
  and end_char must identify a valid zero-based, half-open Python character
  slice. Its text must match exactly, optionally after stripping only outer
  whitespace and checking the resulting slice again. There is no offset
  search, fuzzy matching, dropped result or rank compression.

## Audit golden cases before conversion

By default, references must match the frozen source literally. To inspect
all cases without trace files or comparison outputs, run this from the root
in PowerShell. Substitute your own snapshot and cases as needed.

```powershell
$dir = Join-Path $env:TEMP ("rf-audit-" + [guid]::NewGuid())
$f = "examples/ragops/fixtures"
$argsForAudit = @("examples/ragops/adapter.py", "--snapshot", "$f/snapshot.json",
                  "--cases", "$f/cases.jsonl", "--audit-only")
& .venv/Scripts/python.exe -I -S @argsForAudit --output "$dir/strict"
& .venv/Scripts/python.exe -I -S @argsForAudit --inline-code --output "$dir/inline"
Get-Content -Raw "$dir/inline/mapping-audit.json"
```

Each audit writes only `mapping-audit.json`. Exit 0 means inspection finished.
Check `counts` and `cases` for supported, unsupported and ambiguous records,
line numbers, methods and rejection reasons. Duplicate IDs invalidate every
occurrence. A bad snapshot, unreadable file or empty benchmark fails the audit.
Audit mode does not validate traces or select a subset for conversion.

## Optional inline-code mapping

To apply the same mapping during conversion, add `--inline-code` to the
adapter command with both trace paths. Conversion still stops at the first
invalid case. Use this option only when paired single backticks denote
formatting and references contain the plain content.

For example, matching `use foo!` against ``use `foo`!`` yields [0,4), [5,8)
and [9,10). The gaps are delimiters. Concatenating the original slices must
reproduce the reference exactly. Even an existing raw match is rejected if
the comparison view creates a second occurrence. The snapshot, revision,
retrieved chunks and ranking remain unchanged. The audit records zero-based
delimiter pairs for the document and source intervals per reference. A
contiguous match is marked `exact` even inside a code span.

This is a restricted character mapping, not a Markdown parser. It rejects
unbalanced, consecutive or escaped backticks, triple tildes, multiline or
whitespace-padded code anywhere in the referenced document, and backticks in
references. It cannot infer whether a balanced pair is literal. Use strict
mode for literal text, embedded languages or other Markdown constructs.
There is no case folding, Unicode normalization or approximate matching.

## Reproduce the public reference audit

1. Download the [RAGOps source ZIP at the audited commit](https://github.com/iitking/RAGOps/archive/2fde283c12ad4f01186b1a8291f6f095bb1479c5.zip)
   outside this checkout. Extract only `data/eval/test.jsonl` and the 17 files
   under `data/raw/`, keeping their paths and original bytes. No RAGOps code
   needs to run. The rest of the audit works offline.
2. Save the Python block below as `audit_public.py` outside both repositories.
   It verifies the input fingerprint, recreates the normalized snapshot using
   the pinned [cleaning rules](https://github.com/iitking/RAGOps/blob/2fde283c12ad4f01186b1a8291f6f095bb1479c5/app/ingestion/cleaning.py#L13-L41)
   and runs the local adapter twice. The measured run used Python 3.11
   (Unicode 14.0.0).
3. From the RecallFence root, replace both placeholders in
   `python -I -S "<script-dir>/audit_public.py" "<extracted-root>/data"`.
   Check the two count summaries and the per-case audits under the printed
   temporary directory. This step does not generate retrieval traces.

```python
from pathlib import Path
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import unicodedata as ud

source = Path(sys.argv[1])
work = Path(tempfile.mkdtemp(prefix="ragops-audit-"))
print("Audit directory", work)
cases = source / "eval/test.jsonl"
files = sorted((source / "raw").glob("*"))
digest = hashlib.sha256()
for path in [cases, *files]:
    digest.update(hashlib.sha256(path.read_bytes()).digest())
if digest.hexdigest() != "e336a22bd5202c2cfac05503eb7f101524f5b4f9f7e19acc8cb7534e81087303":
    raise SystemExit("Unexpected inputs. Check the commit and original line endings.")

docs = {}
for path in files:
    raw = path.read_text(encoding="utf-8", errors="replace")
    match = re.search(r"(?:Document ID|Doc ID|ID):\s*([a-zA-Z0-9_-]+)", raw, re.I)
    if not match or match[1] in docs:
        raise SystemExit(f"Missing or duplicate document ID in {path.name}")
    s = ud.normalize("NFKC", raw).translate({0x200B: None, 0xFEFF: None, 160: 32})
    s = "".join(c for c in s if c in "\n\t" or not ud.category(c).startswith("C"))
    s = "\n".join(re.sub(r"[ \t]+", " ", line).strip() for line in s.split("\n"))
    docs[match[1]] = re.sub(r"\n{3,}", "\n\n", s).strip()

snapshot = work / "snapshot.json"
snapshot.write_text(
    json.dumps(
        {
            "dataset_id": "ragops-public-audit",
            "dataset_version": "2fde283c12ad4f01186b1a8291f6f095bb1479c5",
            "documents": docs,
        }
    ),
    encoding="utf-8",
)
for mode, flags in [("strict", []), ("inline", ["--inline-code"])]:
    out = work / mode
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            "examples/ragops/adapter.py",
            "--audit-only",
            "--snapshot",
            snapshot,
            "--cases",
            cases,
            "--output",
            out,
            *flags,
        ],
        check=True,
    )
    print(mode, json.loads((out / "mapping-audit.json").read_bytes())["counts"])
```

## Conversion outputs and limits

Use a fresh `--output` path. On success (0) the adapter writes golden.jsonl,
baseline.jsonl, candidate.jsonl and mapping-audit.json. The audit includes
revisions, golden offsets, trace IDs, counts and corrections. Input validation
stops at the first error (2) and writes only a rejected audit if the output
directory is writable. An existing directory is never reused. Compare only
after success. The separate compare command uses its normal policy exits.

Hashes check consistency with the supplied manifests. The adapter cannot
authenticate an index, prove trace completeness or reconstruct an unknown
snapshot. Exact passages are a prerequisite. Each case refers to one golden
document. Documents and traces are held in memory. Treat query text and
identifiers in outputs as sensitive. Use trusted, size-bounded inputs and a
private output location. Writes are sequential. Discard the output on any
write failure. This example covers final retrieval only.
