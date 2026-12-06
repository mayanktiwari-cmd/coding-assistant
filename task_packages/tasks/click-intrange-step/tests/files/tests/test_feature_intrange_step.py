"""Feature tests: click.IntRange(step=...)."""

import pytest

import click
from click.testing import CliRunner


def _run(type_, *args):
    @click.command()
    @click.option("--n", type=type_)
    def cli(n):
        click.echo(repr(n))

    return CliRunner().invoke(cli, list(args))


def test_on_grid_values_accepted():
    """Covers: R1, R2"""
    t = click.IntRange(0, 100, step=5)
    assert t.step == 5
    for v in ("0", "5", "50", "100"):
        result = _run(t, "--n", v)
        assert result.exit_code == 0, result.output
        assert result.output == f"{int(v)}\n"


def test_off_grid_value_rejected():
    """Covers: R2, R3"""
    result = _run(click.IntRange(0, 100, step=5), "--n", "7")
    assert result.exit_code == 2
    assert "7 is not a valid step: expected 0 plus a multiple of 5." in result.output


def test_grid_origin_is_min():
    """Covers: R2"""
    t = click.IntRange(1, 9, step=2)
    assert _run(t, "--n", "3").output == "3\n"
    result = _run(t, "--n", "4")
    assert result.exit_code == 2
    assert "expected 1 plus a multiple of 2" in result.output


def test_grid_origin_zero_without_min():
    """Covers: R2"""
    t = click.IntRange(max=50, step=10)
    assert _run(t, "--n", "-20").output == "-20\n"
    result = _run(t, "--n", "-15")
    assert result.exit_code == 2
    assert "expected 0 plus a multiple of 10" in result.output


def test_range_checked_before_step():
    """Covers: R2"""
    result = _run(click.IntRange(0, 10, step=5), "--n", "15")
    assert result.exit_code == 2
    assert "15 is not in the range 0<=x<=10." in result.output


def test_clamp_snaps_into_range():
    """Covers: R4"""
    t = click.IntRange(0, 12, step=5, clamp=True)
    assert t.convert(13, None, None) == 10
    assert t.convert(500, None, None) == 10
    assert t.convert(-3, None, None) == 0


def test_clamp_with_open_bounds():
    """Covers: R4"""
    t = click.IntRange(0, 20, min_open=True, max_open=True, step=5, clamp=True)
    assert t.convert(-1, None, None) == 5
    assert t.convert(25, None, None) == 15


def test_clamp_does_not_hide_off_grid_values():
    """Covers: R4"""
    t = click.IntRange(0, 100, step=5, clamp=True)
    with pytest.raises(click.BadParameter):
        t.convert(7, None, None)


@pytest.mark.parametrize("bad", [0, -5, 2.5, True, "5"])
def test_invalid_step_rejected(bad):
    """Covers: R5"""
    with pytest.raises(ValueError):
        click.IntRange(0, 10, step=bad)


def test_step_none_keeps_behaviour():
    """Covers: R1, R6"""
    t = click.IntRange(0, 10, step=None)
    assert t.step is None
    assert t.convert(7, None, None) == 7
