"""Render a comparison without exposing query or source text."""

import json
from dataclasses import asdict, dataclass
from io import StringIO

from rich.console import Console
from rich.table import Table
from rich.text import Text

from .engine import Comparison, QueryMetrics
from .intervals import Spans
from .policy import Decision


def _metrics(score: QueryMetrics) -> dict[str, int | float | None]:
    return dict(
        recall=score.recall,
        mrr=score.mrr,
        satisfied=score.satisfied,
        covered_chars=score.covered_chars,
        expected_chars=score.expected_chars,
        completion_rank=score.completion_rank,
    )


def safe(value: str) -> str:
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in value)


def _markdown(value: str) -> str:
    return "".join(c if c.isalnum() or c in " .-+" else f"&#{ord(c)};" for c in safe(value))


def _spans(spans: Spans) -> str:
    return ", ".join(f"{s.document_id}@{s.revision} [{s.start},{s.end})" for s in spans) or "-"


@dataclass(frozen=True)
class Report:
    comparison: Comparison
    decision: Decision
    synthetic: bool = False

    @property
    def status(self) -> str:
        return "PASS" if self.decision.passed else "FAIL"

    def json(self) -> str:
        c, d = self.comparison, self.decision
        data = {
            "schema_version": 1,
            "k": c.k,
            "status": self.status,
            "synthetic": self.synthetic,
            "policy": d.policy.model_dump(mode="json"),
            "failed_checks": d.failed_checks,
            "critical_failures": d.critical_failures,
            "regressions": [q.query_id for q in c.regressions],
            "baseline": asdict(c.baseline),
            "candidate": asdict(c.candidate),
            "recall_delta": c.recall_delta,
            "mrr_delta": c.mrr_delta,
            "queries": [
                dict(
                    query_id=q.query_id,
                    critical=q.critical,
                    baseline=_metrics(q.baseline),
                    candidate=_metrics(q.candidate),
                    recall_delta=q.recall_delta,
                    mrr_delta=q.mrr_delta,
                    lost=[s.model_dump() for s in q.lost],
                    recovered=[s.model_dump() for s in q.recovered],
                )
                for q in c.queries
            ],
        }
        return json.dumps(data, sort_keys=True, ensure_ascii=True, allow_nan=False, indent=2) + "\n"

    def _tables(self) -> list[tuple[tuple[str, ...], list[tuple[str, ...]]]]:
        c = self.comparison
        a, b = c.baseline, c.candidate
        metrics: list[tuple[str, ...]] = [
            ("Recall", f"{a.recall:.4f}", f"{b.recall:.4f}", f"{c.recall_delta:+.4f}"),
            ("MRR", f"{a.mrr:.4f}", f"{b.mrr:.4f}", f"{c.mrr_delta:+.4f}"),
            (
                "Satisfied",
                str(a.fully_satisfied),
                str(b.fully_satisfied),
                f"{b.fully_satisfied - a.fully_satisfied:+d}",
            ),
        ]
        regressions = {q.query_id for q in c.regressions}
        critical = set(self.decision.critical_failures)
        rows: list[tuple[str, ...]] = []
        for q in c.queries:
            flag = (
                "CRITICAL"
                if q.query_id in critical
                else ("Regression" if q.query_id in regressions else "-")
            )
            rows.append(
                (
                    q.query_id,
                    flag,
                    f"{q.recall_delta:+.4f}",
                    f"{q.mrr_delta:+.4f}",
                    _spans(q.lost),
                    _spans(q.recovered),
                )
            )
        return [
            (("Metric", "Baseline", "Candidate", "Delta"), metrics),
            (("Query", "Failure", "Recall Δ", "MRR Δ", "Lost", "Recovered"), rows),
        ]

    def _summary(self) -> tuple[str, str, str]:
        c, d = self.comparison, self.decision
        label = "Synthetic demo" if self.synthetic else "Comparison"
        return (
            f"RecallFence | {label} | K={c.k} | {self.status}",
            f"Queries: {len(c.queries)} | Regressions: {len(c.regressions)} | "
            f"Critical failures: {len(d.critical_failures)}",
            "Failed checks: " + (", ".join(d.failed_checks) or "none"),
        )

    def markdown(self) -> str:
        title, counts, failed = self._summary()
        lines = [f"## {title}", "", counts, "", failed, ""]
        for headers, rows in self._tables():
            lines.extend(["| " + " | ".join(headers) + " |", "|" + " --- |" * len(headers)])
            for row in rows:
                lines.append("| " + " | ".join(map(_markdown, row)) + " |")
            lines.append("")
        return "\n".join(lines)

    def terminal(self, *, color: bool, width: int) -> str:
        stream = StringIO()
        console = Console(
            file=stream,
            width=max(80, width),
            force_terminal=color,
            color_system="standard" if color else None,
            highlight=False,
        )
        title, counts, failed = self._summary()
        style = "bold green" if self.decision.passed else "bold red"
        console.print(Text(title, style=style))
        console.print(counts)
        for headers, rows in self._tables():
            table = Table(*headers, header_style="bold cyan", expand=True)
            for row in rows:
                table.add_row(*(Text(safe(cell)) for cell in row))
            console.print(table)
        console.print(Text(failed, style=style))
        return stream.getvalue()
