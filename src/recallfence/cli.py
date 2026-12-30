"""Command-line entry point."""

import sys
from contextlib import ExitStack
from enum import StrEnum
from importlib.metadata import version
from importlib.resources import as_file, files
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated

import typer
from rich.console import Console

from .engine import compare
from .jsonl import CompatibilityError, InputError, Inputs, load_inputs
from .policy import Policy, PolicyError, decide, load_policy
from .reports import Report, safe

app = typer.Typer(add_completion=False, pretty_exceptions_enable=False)


class Format(StrEnum):
    terminal = "terminal"
    json = "json"
    markdown = "markdown"


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    show_version: Annotated[
        bool, typer.Option("--version", help="Show the installed version.", is_eager=True)
    ] = False,
) -> None:
    """RecallFence is a CLI for tracking retrieval regressions using evidence spans."""
    if show_version:
        typer.echo(f"RecallFence {version('recallfence')}")
        raise typer.Exit()
    if ctx.invoked_subcommand is None:
        typer.echo(ctx.get_help())


def _demo_inputs() -> Inputs:
    root = files("recallfence").joinpath("demo_data")
    with ExitStack() as stack:
        paths = [
            stack.enter_context(as_file(root.joinpath(f"{name}.jsonl")))
            for name in ("golden", "baseline", "candidate")
        ]
        return load_inputs(*paths)


def _write(output: Path, text: str) -> None:
    temp: Path | None = None
    try:
        with NamedTemporaryFile(dir=output.parent, delete=False) as handle:
            temp = Path(handle.name)
            handle.write(text.encode("utf-8"))
        temp.replace(output)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def _run(
    paths: tuple[Path, Path, Path] | None,
    k: int,
    policy: Path | None,
    fmt: Format,
    output: Path | None,
) -> int:
    try:
        if (
            output
            and paths
            and any(output.resolve() == p.resolve() for p in (*paths, policy) if p is not None)
        ):
            raise InputError("output must differ from every input file")
        limits = load_policy(policy) if policy else Policy()
        data = _demo_inputs() if paths is None else load_inputs(*paths)
        comparison = compare(data, k)
        report = Report(comparison, decide(comparison, limits), synthetic=paths is None)
        if fmt == Format.json:
            text = report.json()
        elif fmt == Format.markdown:
            text = report.markdown()
        else:
            console = Console()
            text = report.terminal(
                color=output is None and console.is_terminal and not console.no_color,
                width=console.width if not output else 100,
            )
        if output is not None:
            _write(output, text)
        elif hasattr(sys.stdout, "buffer") and not sys.stdout.isatty():
            sys.stdout.buffer.write(text.encode("utf-8"))
            sys.stdout.buffer.flush()
        else:
            sys.stdout.write(text)
        return 0 if report.decision.passed else 1
    except CompatibilityError as exc:
        typer.echo(safe(str(exc)), err=True)
        return 3
    except (InputError, PolicyError, OSError, UnicodeError) as exc:
        typer.echo(safe(str(exc)), err=True)
        return 2
    except Exception:
        typer.echo("Unexpected internal failure while generating comparison.", err=True)
        return 4


@app.command("compare")
def compare_command(
    golden: Annotated[Path, typer.Option(help="Golden JSONL dataset.")],
    baseline: Annotated[Path, typer.Option(help="Baseline JSONL run.")],
    candidate: Annotated[Path, typer.Option(help="Candidate JSONL run.")],
    k: Annotated[int, typer.Option("--k", min=1, help="Top ranked results per query.")] = 5,
    policy: Annotated[Path | None, typer.Option(help="Optional numeric YAML policy.")] = None,
    fmt: Annotated[Format, typer.Option("--format")] = Format.terminal,
    output: Annotated[
        Path | None, typer.Option(help="Write UTF-8 report instead of stdout.")
    ] = None,
) -> None:
    """Compare evidence coverage and apply regression limits."""
    raise typer.Exit(_run((golden, baseline, candidate), k, policy, fmt, output))


@app.command()
def demo() -> None:
    """Run an offline synthetic comparison that intentionally fails the gate (exit 1)."""
    raise typer.Exit(_run(None, 5, None, Format.terminal, None))
