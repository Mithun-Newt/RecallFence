"""Command-line entry point."""

from importlib.metadata import version
from typing import Annotated

import typer
from rich.console import Console

app = typer.Typer(add_completion=False)


@app.command()
def main(
    ctx: typer.Context,
    show_version: Annotated[
        bool, typer.Option("--version", help="Show the installed version.")
    ] = False,
) -> None:
    """RecallFence is a CLI for tracking retrieval regressions using evidence spans."""
    if show_version:
        Console().print(f"RecallFence {version('recallfence')}", highlight=False)
    else:
        typer.echo(ctx.get_help())
