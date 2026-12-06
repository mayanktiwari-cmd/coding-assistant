"""Feature tests: Option(multiple=True, max_count=N)."""

import pytest

import click
from click.testing import CliRunner


def _cli(**opt_kwargs):
    @click.command()
    @click.option("--tag", multiple=True, max_count=3, envvar="TAGS", **opt_kwargs)
    def cli(tag):
        click.echo(",".join(tag) or "none")

    return cli


def test_up_to_limit_accepted():
    """Covers: R1, R2"""
    runner = CliRunner()
    assert runner.invoke(_cli(), []).output == "none\n"
    result = runner.invoke(_cli(), ["--tag", "a", "--tag", "b", "--tag", "c"])
    assert result.exit_code == 0, result.output
    assert result.output == "a,b,c\n"


def test_over_limit_rejected():
    """Covers: R3"""
    args = ["--tag", "a", "--tag", "b", "--tag", "c", "--tag", "d"]
    result = CliRunner().invoke(_cli(), args)
    assert result.exit_code == 2
    assert "Invalid value for '--tag': At most 3 values are allowed (got 4)." in result.output


def test_counts_occurrences_for_nargs():
    """Covers: R4"""

    @click.command()
    @click.option("--pt", nargs=2, type=int, multiple=True, max_count=3)
    def cli(pt):
        click.echo(repr(pt))

    runner = CliRunner()
    ok = runner.invoke(cli, ["--pt", "1", "2", "--pt", "3", "4", "--pt", "5", "6"])
    assert ok.exit_code == 0, ok.output
    assert ok.output == "((1, 2), (3, 4), (5, 6))\n"
    bad = runner.invoke(cli, ["--pt", "1", "2"] * 4)
    assert bad.exit_code == 2
    assert "At most 3 values are allowed (got 4)." in bad.output


def test_envvar_values_limited():
    """Covers: R5"""
    runner = CliRunner()
    ok = runner.invoke(_cli(), [], env={"TAGS": "x y"})
    assert ok.output == "x,y\n"
    bad = runner.invoke(_cli(), [], env={"TAGS": "a b c d e"})
    assert bad.exit_code == 2
    assert "(got 5)" in bad.output


def test_checked_before_callback():
    """Covers: R6"""
    seen = []

    def cb(ctx, param, value):
        seen.append(value)
        return value

    @click.command()
    @click.option("--tag", multiple=True, max_count=1, callback=cb)
    def cli(tag):
        click.echo("ran")

    runner = CliRunner()
    assert runner.invoke(cli, ["--tag", "a"]).output == "ran\n"
    assert seen == [("a",)]
    result = runner.invoke(cli, ["--tag", "a", "--tag", "b"])
    assert result.exit_code == 2
    assert seen == [("a",)]


def test_requires_multiple():
    """Covers: R1"""
    # Accepted together with multiple=True ...
    assert click.Option(["--tag"], multiple=True, max_count=2).max_count == 2
    # ... but rejected on a single-value option.
    with pytest.raises(TypeError):
        click.Option(["--tag"], max_count=2)


@pytest.mark.parametrize("bad", [0, -1, 1.5, True])
def test_invalid_max_count(bad):
    """Covers: R1"""
    with pytest.raises(ValueError):
        click.Option(["--tag"], multiple=True, max_count=bad)


def test_attribute_and_default():
    """Covers: R1, R7"""
    assert click.Option(["--tag"], multiple=True, max_count=2).max_count == 2
    opt = click.Option(["--tag"], multiple=True)
    assert opt.max_count is None
