"""Regression tests: ranges without step behave as before."""

import click


def test_intrange_without_step_unchanged():
    t = click.IntRange(0, 10, clamp=True)
    assert t.convert(7, None, None) == 7
    assert t.convert(11, None, None) == 10
    assert repr(t) == "<IntRange 0<=x<=10 clamped>"


def test_count_option_still_works():
    from click.testing import CliRunner

    @click.command()
    @click.option("-v", count=True)
    def cli(v):
        click.echo(v)

    assert CliRunner().invoke(cli, ["-vvv"]).output == "3\n"


def test_floatrange_unchanged():
    t = click.FloatRange(0, 1)
    assert t.convert("0.25", None, None) == 0.25
