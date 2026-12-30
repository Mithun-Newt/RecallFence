from decimal import Decimal
from pathlib import Path

import pytest

from recallfence.engine import Aggregate, Comparison, QueryComparison, QueryMetrics
from recallfence.policy import Policy, PolicyError, decide, load_policy


def test_defaults_and_overrides(tmp_path: Path) -> None:
    path = tmp_path / "policy.yaml"
    path.write_text("# default\nversion: 1\n", encoding="utf-8")
    assert load_policy(path) == Policy()
    path.write_text("version: 1\nmax_mrr_drop: 1e-1 # custom\nmax_critical_regressions: 2")
    policy = load_policy(path)
    assert policy.max_mrr_drop == Decimal("0.1")
    assert policy.max_recall_drop == Decimal("0.02")
    assert policy.max_critical_regressions == 2


@pytest.mark.parametrize(
    "bad",
    [
        "version: 1",
        "max_mrr_drop: " + "0" * 1001,
        "unknown: 1",
        "max_recall_drop: 0\nmax_recall_drop: 0",
        "max_mrr_drop: .inf",
        "max_mrr_drop: .NaN",
        "max_mrr_drop: 1.01",
        "max_recall_drop: -0.01",
        "max_recall_drop: false",
        "max_recall_drop: '0.1'",
        "max_critical_regressions: 1.0",
        "max_critical_regressions: -1",
        "max_critical_regressions: true",
        "max_mrr_drop: null",
        "max_mrr_drop: &a 0",
        "max_recall_drop: !!float 0.1",
        "---",
        "max_recall_drop: 1e9999999",
    ],
)
def test_bad_policy(tmp_path: Path, bad: str) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text("version: 1\n" + bad)
    with pytest.raises(PolicyError, match="bad.yaml"):
        load_policy(path)


@pytest.mark.parametrize("content", ["", "version: 2", "version: 1.0", "max_mrr_drop: 0"])
def test_version(tmp_path: Path, content: str) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text(content)
    with pytest.raises(PolicyError):
        load_policy(path)


def test_exact_boundaries() -> None:
    # 1/20 - 1/50 rounds up in binary floating point. The exact drop is 0.03.
    assert 1 / 20 - 1 / 50 > 0.03
    a = QueryMetrics((), 100, 100, 20)
    b = QueryMetrics((), 100, 100, 50)
    row = QueryComparison("q", True, a, b, (), ())
    result = Comparison(50, Aggregate(1, 1 / 20, 1), Aggregate(1, 1 / 50, 1), (row,))
    decision = decide(result, Policy())
    assert decision.passed and not decision.critical_failures
    assert decide(result, Policy(max_mrr_drop=Decimal("0.029999999999999999"))).failed_checks == (
        "max_mrr_drop",
    )


def test_sub_float_recall_gap() -> None:
    size = 10**20
    for gap in (0, 1):
        a = QueryMetrics((), size * 90 // 100, size, None)
        b = QueryMetrics((), size * 88 // 100 - gap, size, None)
        row = QueryComparison("q", True, a, b, (), ())
        result = Comparison(1, Aggregate(0.9, 0, 0), Aggregate(0.88, 0, 0), (row,))
        decision = decide(result, Policy())
        assert decision.passed == (gap == 0)
        assert not decision.critical_failures
