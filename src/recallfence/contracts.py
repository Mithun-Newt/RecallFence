"""Strict wire records for version 1 of the RecallFence JSONL format."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Text = Annotated[str, StringConstraints(pattern=r"\S")]


class _Record(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class DatasetMetadata(_Record):
    schema_version: Literal["1"]
    dataset_id: Text
    dataset_version: Text
    source_revisions: Annotated[dict[Text, Text], Field(min_length=1)]


class GoldenHeader(DatasetMetadata):
    kind: Literal["golden"]


class BaselineRun(DatasetMetadata):
    """Run header followed by one RetrievalResults record per query."""

    kind: Literal["baseline"]


class CandidateRun(DatasetMetadata):
    kind: Literal["candidate"]


class EvidenceSpan(_Record):
    document_id: Text
    revision: Text
    start: Annotated[int, Field(ge=0)]
    end: Annotated[int, Field(gt=0)]

    @model_validator(mode="after")
    def check_interval(self) -> Self:
        if self.end <= self.start:
            raise ValueError("end must be greater than start")
        return self


class GoldenQuery(_Record):
    query_id: Text
    query: Text
    expected: Annotated[list[EvidenceSpan], Field(min_length=1)]
    critical: bool = False


class RankedResult(EvidenceSpan):
    rank: Annotated[int, Field(gt=0)]


class RetrievalResults(_Record):
    query_id: Text
    results: list[RankedResult]

    @model_validator(mode="after")
    def check_ranks(self) -> Self:
        for index, result in enumerate(self.results):
            if result.rank != index + 1:
                raise ValueError(f"results[{index}].rank must be {index + 1}")
        return self
