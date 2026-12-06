"""Feature tests: subcommand aliases for click.Group."""

import pytest

import click
from click.testing import CliRunner


def _make_cli():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["ls", "l"])
    def list_items():
        """List all items."""
        click.echo("listing")

    @cli.command()
    def remove():
        """Remove an item."""
        click.echo("removing")

    return cli


def test_alias_invokes_command():
    """Covers: R1"""
    runner = CliRunner()
    for name in ("list-items", "ls", "l"):
        result = runner.invoke(_make_cli(), [name])
        assert result.exit_code == 0, result.output
        assert result.output == "listing\n"


def test_add_command_accepts_aliases():
    """Covers: R2"""

    @click.group()
    def cli():
        pass

    @click.command()
    def status():
        click.echo("ok")

    cli.add_command(status, aliases=("st",))
    cli.add_command(status, name="state", aliases="stat")
    runner = CliRunner()
    for name in ("status", "st", "state", "stat"):
        result = runner.invoke(cli, [name])
        assert result.exit_code == 0, (name, result.output)
        assert result.output == "ok\n"


def test_string_alias_is_single_name():
    """Covers: R2"""

    @click.group()
    def cli():
        pass

    @cli.command(aliases="go")
    def start():
        click.echo("started")

    runner = CliRunner()
    assert runner.invoke(cli, ["go"]).output == "started\n"
    result = runner.invoke(cli, ["g"])
    assert result.exit_code == 2
    assert "No such command 'g'" in result.output


def test_canonical_name_reported():
    """Covers: R3"""
    seen = {}

    @click.group()
    @click.pass_context
    def cli(ctx):
        seen["invoked"] = ctx.invoked_subcommand

    @cli.command(aliases=["ls"])
    @click.pass_context
    def list_items(ctx):
        seen["info_name"] = ctx.info_name

    result = CliRunner().invoke(cli, ["ls"])
    assert result.exit_code == 0, result.output
    assert seen == {"invoked": "list-items", "info_name": "list-items"}


def test_alias_help_uses_canonical_name():
    """Covers: R3"""
    result = CliRunner().invoke(_make_cli(), ["ls", "--help"])
    assert result.exit_code == 0
    assert "Usage: cli list-items [OPTIONS]" in result.output


def test_aliases_not_listed():
    """Covers: R4"""
    cli = _make_cli()
    with click.Context(cli) as ctx:
        assert cli.list_commands(ctx) == ["list-items", "remove"]
    result = CliRunner().invoke(cli, ["--help"])
    lines = [line.split()[0] for line in result.output.splitlines()
             if line.startswith("  ") and line.strip()]
    assert "ls" not in lines
    assert "l" not in lines
    assert "list-items" in lines


def test_alias_conflicts_with_command_name():
    """Covers: R5"""
    cli = _make_cli()
    with pytest.raises(ValueError):

        @cli.command(aliases=["remove"])
        def delete():
            pass


def test_alias_equal_to_own_name_rejected():
    """Covers: R5"""

    @click.group()
    def cli():
        pass

    with pytest.raises(ValueError):

        @cli.command(aliases=["sync"])
        def sync():
            pass


def test_alias_already_taken():
    """Covers: R5"""
    cli = _make_cli()
    with pytest.raises(ValueError):

        @cli.command(aliases=["ls"])
        def lsblk():
            pass


def test_command_name_shadowing_alias_rejected():
    """Covers: R5"""
    cli = _make_cli()
    with pytest.raises(ValueError):

        @cli.command("ls")
        def other():
            pass


def test_alias_with_token_normalize_func():
    """Covers: R6"""

    @click.group(context_settings={"token_normalize_func": str.lower})
    def cli():
        pass

    @cli.command(aliases=["ls"])
    def list_items():
        click.echo("listing")

    result = CliRunner().invoke(cli, ["LS"])
    assert result.exit_code == 0, result.output
    assert result.output == "listing\n"


def test_unknown_name_still_errors():
    """Covers: R7"""
    result = CliRunner().invoke(_make_cli(), ["lst"])
    assert result.exit_code == 2
    assert "No such command 'lst'" in result.output


def test_alias_in_chain_mode():
    """Covers: R1, R3"""
    order = []

    @click.group(chain=True)
    def cli():
        pass

    @cli.command(aliases=["a"])
    def alpha():
        order.append("alpha")

    @cli.command(aliases=["b"])
    def beta():
        order.append("beta")

    result = CliRunner().invoke(cli, ["b", "a", "beta"])
    assert result.exit_code == 0, result.output
    assert order == ["beta", "alpha", "beta"]
