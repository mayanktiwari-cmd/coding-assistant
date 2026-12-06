"""Regression tests: groups without aliases behave exactly as before."""

import click
from click.testing import CliRunner


def test_plain_group_dispatch_unchanged():
    @click.group()
    def cli():
        pass

    @cli.command()
    def hello():
        click.echo("hi")

    runner = CliRunner()
    assert runner.invoke(cli, ["hello"]).output == "hi\n"
    result = runner.invoke(cli, ["hel"])
    assert result.exit_code == 2
    assert "No such command 'hel'" in result.output


def test_add_command_with_name_unchanged():
    @click.group()
    def cli():
        pass

    @click.command()
    def hello():
        click.echo("hi")

    cli.add_command(hello, "greet")
    assert CliRunner().invoke(cli, ["greet"]).output == "hi\n"
    with click.Context(cli) as ctx:
        assert cli.list_commands(ctx) == ["greet"]
