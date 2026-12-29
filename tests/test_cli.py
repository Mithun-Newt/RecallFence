from importlib.metadata import version

import pytest
from rich.text import Text
from typer.testing import CliRunner

from recallfence.cli import app

runner = CliRunner()


@pytest.mark.parametrize("args", [[], ["--help"]])
@pytest.mark.parametrize("color", [False, True])
def test_help(args: list[str], color: bool) -> None:
    result = runner.invoke(app, args, color=color)
    assert result.exit_code == 0
    # Rich may insert styling between the two dashes even with color=False in CI.
    plain = Text.from_ansi(result.stdout).plain
    assert "--version" in plain
    assert "--help" in plain


def test_version() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.output.strip() == f"RecallFence {version('recallfence')}"


def test_unknown_option() -> None:
    result = runner.invoke(app, ["--unknown"])
    assert result.exit_code == 2
