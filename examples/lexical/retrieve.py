"""Print synthetic candidate JSONL using only the Python standard library."""

import json
import re
from pathlib import Path

DOCUMENTS = {
    "ops": ("r1", "Release checklist ✅\nRollback restores the previous build."),
    "access": ("r1", "Account help\nReset your password with a recovery code."),
}


def terms(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.casefold()))


def retrieve(query: str) -> list[dict[str, str | int]]:
    words = terms(query)
    hits: list[tuple[int, str, int, int]] = []
    for doc, (_, text) in DOCUMENTS.items():
        # Match original text before case folding so offsets remain source positions.
        for chunk in re.finditer(r"[^\r\n]+", text):
            score = len(words & terms(chunk.group()))
            if score:
                hits.append((-score, doc, chunk.start(), chunk.end()))
    return [
        dict(rank=rank, document_id=doc, revision=DOCUMENTS[doc][0], start=start, end=end)
        for rank, (_, doc, start, end) in enumerate(sorted(hits), 1)
    ]


def main() -> None:
    with Path(__file__).with_name("golden.jsonl").open(encoding="utf-8") as queries:
        header = json.loads(next(queries))
        header["kind"] = "candidate"
        header["source_revisions"] = {doc: rev for doc, (rev, _) in DOCUMENTS.items()}
        print(json.dumps(header))
        for line in queries:
            row = json.loads(line)
            print(json.dumps(dict(query_id=row["query_id"], results=retrieve(row["query"]))))


if __name__ == "__main__":
    main()
