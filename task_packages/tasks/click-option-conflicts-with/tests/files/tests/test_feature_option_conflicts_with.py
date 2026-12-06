"""Feature tests: Option(conflicts_with=...)."""

import pytest

import click
from click.testing import CliRunner


def _make_cli():
    @click.command()
    @click.option("--json", "as_json", is_flag=True, conflicts_with=["as_csv", "fmt"])
    @click.option("--csv", "as_csv", is_flag=True)
    @click.option("--format", "fmt", default="text", envvar="REPORT_FORMAT")
    @click.option("--verbose", is_flag=True)
    def cli(as_json, as_csv, fmt, verbose):
        click.echo(f"json={as_json} csv={as_csv} fmt={fmt} verbose={verbose}")

    return cli


def test_conflicting_options_fail():
    """Covers: R2"""
    result = CliRunner().invoke(_make_cli(), ["--json", "--csv"])
    assert result.exit_code == 2
    assert "Option '--json' cannot be used together with '--csv'." in result.output


def test_conflict_detected_in_either_order():
    """Covers: R3"""
    result = CliRunner().invoke(_make_cli(), ["--csv", "--json"])
    assert result.exit_code == 2
    assert "cannot be used together with" in result.output
    assert "--json" in result.output and "--csv" in result.output


def test_any_listed_name_conflicts():
    """Covers: R7"""
    result = CliRunner().invoke(_make_cli(), ["--format", "yaml", "--json"])
    assert result.exit_code == 2
    assert "'--format'" in result.output


def test_single_option_is_fine():
    """Covers: R5"""
    runner = CliRunner()
    result = runner.invoke(_make_cli(), ["--json", "--verbose"])
    assert result.exit_code == 0, result.output
    assert result.output == "json=True csv=False fmt=text verbose=True\n"
    result = runner.invoke(_make_cli(), ["--csv", "--format", "x"])
    assert result.exit_code == 0, result.output
    assert result.output == "json=False csv=True fmt=x verbose=False\n"


def test_defaults_and_envvars_do_not_conflict():
    """Covers: R4"""
    result = CliRunner().invoke(
        _make_cli(), ["--json"], env={"REPORT_FORMAT": "yaml"}
    )
    assert result.exit_code == 0, result.output
    assert result.output == "json=True csv=False fmt=yaml verbose=False\n"


def test_default_map_does_not_conflict():
    """Covers: R4"""
    result = CliRunner().invoke(
        _make_cli(), ["--json"], default_map={"as_csv": True}
    )
    assert result.exit_code == 0, result.output


def test_single_string_accepted():
    """Covers: R1"""

    @click.command()
    @click.option("--quiet", is_flag=True, conflicts_with="loud")
    @click.option("--loud", is_flag=True)
    def cli(quiet, loud):
        click.echo("ran")

    runner = CliRunner()
    assert runner.invoke(cli, ["--quiet"]).exit_code == 0
    result = runner.invoke(cli, ["--loud", "--quiet"])
    assert result.exit_code == 2
    assert "Option '--quiet' cannot be used together with '--loud'." in result.output


def test_attribute_exposed_as_tuple():
    """Covers: R1"""
    opt = click.Option(["--a"], conflicts_with="b")
    assert tuple(opt.conflicts_with) == ("b",)
    assert tuple(click.Option(["--c"]).conflicts_with) == ()


def test_self_conflict_rejected():
    """Covers: R6"""
    with pytest.raises(ValueError):
        click.Option(["--debug"], is_flag=True, conflicts_with=["debug"])


def test_callback_not_run_on_conflict():
    """Covers: R2"""
    calls = []

    @click.command()
    @click.option("--a", is_flag=True, conflicts_with="b")
    @click.option("--b", is_flag=True)
    def cli(a, b):
        calls.append((a, b))

    result = CliRunner().invoke(cli, ["--a", "--b"])
    assert result.exit_code == 2
    assert calls == []
