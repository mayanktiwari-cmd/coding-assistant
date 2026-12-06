"""Regression tests: options without conflicts_with behave as before."""

import click
from click.testing import CliRunner


def test_independent_flags_still_combine():
    @click.command()
    @click.option("--json", is_flag=True)
    @click.option("--csv", is_flag=True)
    def cli(json, csv):
        click.echo(f"{json} {csv}")

    result = CliRunner().invoke(cli, ["--json", "--csv"])
    assert result.exit_code == 0
    assert result.output == "True True\n"


def test_unknown_option_kwarg_still_rejected():
    import pytest

    with pytest.raises(TypeError):
        click.Option(["--x"], not_a_real_parameter=True)
