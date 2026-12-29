"""Versioned numeric policy and exact, inclusive regression limits."""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .engine import Comparison, QueryMetrics


class PolicyError(ValueError):
    """Malformed or unsupported policy file."""


class Policy(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True, allow_inf_nan=False)

    version: int = Field(default=1, ge=1, le=1)
    max_recall_drop: Decimal = Field(default=Decimal("0.02"), ge=0, le=1)
    max_mrr_drop: Decimal = Field(default=Decimal("0.03"), ge=0, le=1)
    max_critical_regressions: int = Field(default=0, ge=0)


# Accept only a flat YAML block mapping of plain numeric scalars.
_ENTRY = re.compile(
    r"([a-z_]+): +([-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?)"
    r"(?: +#.*)?"
)


def load_policy(path: Path) -> Policy:
    values: dict[str, int | Decimal] = {}
    for line, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        match = _ENTRY.fullmatch(raw.rstrip())
        location = f"{path}:{line}"
        if not match:
            raise PolicyError(f"{location}: expected a plain numeric YAML entry")
        key, token = match.groups()
        if key not in Policy.model_fields or key in values:
            raise PolicyError(f"{location}: unknown or duplicate field {key}")
        if len(token) > 1000:
            raise PolicyError(f"{location}: numeric value for {key} is too long")
        try:
            number = Decimal(token)
            if abs(number.adjusted()) > 1000:
                raise ValueError
            if key in {"version", "max_critical_regressions"}:
                values[key] = int(token)
            else:
                values[key] = number
        except (ValueError, InvalidOperation) as exc:
            raise PolicyError(f"{location}: invalid numeric value for {key}") from exc
    if "version" not in values:
        raise PolicyError(f"{path}: version is required")
    try:
        return Policy.model_validate(values)
    except ValidationError as exc:
        error = exc.errors(include_input=False)[0]
        raise PolicyError(f"{path}: {error['loc'][0]}: {error['msg']}") from exc


@dataclass(frozen=True)
class Decision:
    policy: Policy
    critical_failures: tuple[str, ...]
    failed_checks: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return not self.failed_checks


def _rr(metrics: QueryMetrics) -> Fraction:
    return Fraction(1, metrics.completion_rank) if metrics.completion_rank else Fraction(0)


def decide(report: Comparison, policy: Policy) -> Decision:
    # Avoid float subtraction at exact boundaries, even for very large offsets.
    recall_drop = Fraction(0)
    mrr_drop = Fraction(0)
    critical: list[str] = []
    for row in report.queries:
        before, after = row.baseline, row.candidate
        recall_drop += Fraction(before.covered_chars - after.covered_chars, before.expected_chars)
        mrr_drop += _rr(before) - _rr(after)
        if row.critical and before.satisfied and not after.satisfied:
            critical.append(row.query_id)

    n = len(report.queries)
    failures: list[str] = []
    if recall_drop > Fraction(policy.max_recall_drop) * n:
        failures.append("max_recall_drop")
    if mrr_drop > Fraction(policy.max_mrr_drop) * n:
        failures.append("max_mrr_drop")
    if len(critical) > policy.max_critical_regressions:
        failures.append("max_critical_regressions")
    return Decision(policy, tuple(critical), tuple(failures))
