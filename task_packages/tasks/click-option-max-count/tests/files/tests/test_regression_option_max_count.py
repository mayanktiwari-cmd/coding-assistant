"""Regression tests: multiple options without max_count are unlimited."""

import click
from click.testing import CliRunner


def test_unlimited_multiple_option():
    @click.command()
    @click.option("--tag", multiple=True)
    def cli(tag):
        click.echo(len(tag))

    result = CliRunner().invoke(cli, ["--tag", "x"] * 50)
    assert result.exit_code == 0
    assert result.output == "50\n"


def test_nargs_validation_message_unchanged():
    @click.command()
    @click.option("--pt", nargs=2, multiple=True)
    def cli(pt):
        pass

    result = CliRunner().invoke(cli, ["--pt", "1"])
    assert result.exit_code == 2
    assert "Option '--pt' requires 2 arguments." in result.output
