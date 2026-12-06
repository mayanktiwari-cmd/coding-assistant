"""Feature: Option(multiple=True, max_count=N) (limit rule)."""

from taskgen.models import Edit, FeatureSpec, Mutant, Requirement

CORE = "src/click/core.py"

SIG_ANCHOR = '''        show_envvar: bool = False,
        **attrs: t.Any,
    ) -> None:
        if help:
            help = inspect.cleandoc(help)
'''

ATTRS_ANCHOR = '''        self.show_choices = show_choices
        self.show_envvar = show_envvar
'''

INFO_ANCHOR = '''    def to_info_dict(self) -> t.Dict[str, t.Any]:
        info_dict = super().to_info_dict()
        info_dict.update(
            help=self.help,
            prompt=self.prompt,
'''

SIG_NEW = '''        show_envvar: bool = False,
        max_count: t.Optional[int] = None,
        **attrs: t.Any,
    ) -> None:
        if help:
            help = inspect.cleandoc(help)
'''

SOLUTION = [
    Edit(CORE, SIG_ANCHOR, SIG_NEW),
    Edit(CORE, ATTRS_ANCHOR, ATTRS_ANCHOR + '''
        if max_count is not None:
            if not self.multiple:
                raise TypeError("'max_count' is only valid with 'multiple=True'.")

            if isinstance(max_count, bool) or not isinstance(max_count, int):
                raise ValueError("'max_count' must be an integer.")

            if max_count < 1:
                raise ValueError("'max_count' must be at least 1.")

        self.max_count: t.Optional[int] = max_count
'''),
    Edit(CORE, INFO_ANCHOR, '''    def type_cast_value(self, ctx: Context, value: t.Any) -> t.Any:
        value = super().type_cast_value(ctx, value)

        if (
            self.max_count is not None
            and value is not None
            and len(value) > self.max_count
        ):
            raise BadParameter(
                _("At most {max} values are allowed (got {count}).").format(
                    max=self.max_count, count=len(value)
                ),
                ctx=ctx,
                param=self,
            )

        return value

''' + INFO_ANCHOR),
]

# Independent implementation: wrap the user callback with a limit check.
ALT_SOLUTION = [
    Edit(CORE, SIG_ANCHOR, SIG_NEW),
    Edit(CORE, ATTRS_ANCHOR, ATTRS_ANCHOR + '''        self.max_count = max_count
        if max_count is not None:
            if not multiple:
                raise TypeError("max_count requires multiple=True")
            if max_count is True or max_count is False or not isinstance(
                max_count, int
            ) or max_count <= 0:
                raise ValueError("max_count must be a positive int")
            user_callback = self.callback

            def _enforce_limit(ctx: Context, param: Parameter, value: t.Any) -> t.Any:
                n = 0 if value is None else len(value)
                if n > max_count:
                    raise BadParameter(
                        f"At most {max_count} values are allowed (got {n}).",
                        ctx=ctx,
                        param=param,
                    )
                if user_callback is None:
                    return value
                return user_callback(ctx, param, value)

            self.callback = _enforce_limit
'''),
]

MUTANTS = [
    Mutant("off_by_one", "the limit itself is rejected (>= instead of >)",
           [Edit(CORE, "            and len(value) > self.max_count\n",
                 "            and len(value) >= self.max_count\n")]),
    Mutant("counts_flat_values", "nargs>1 options count individual values instead of occurrences",
           [Edit(CORE, "            and len(value) > self.max_count\n",
                 "            and sum(len(v) if isinstance(v, tuple) else 1 for v in value) > self.max_count\n")]),
    Mutant("checked_after_callback", "the limit is checked after the user callback ran",
           [Edit(CORE, '''    def type_cast_value(self, ctx: Context, value: t.Any) -> t.Any:
        value = super().type_cast_value(ctx, value)

        if (''', '''    def process_value(self, ctx: Context, value: t.Any) -> t.Any:
        value = super().process_value(ctx, value)

        if (''')]),
    Mutant("non_multiple_allowed", "max_count accepted on single-value options",
           [Edit(CORE, '''                raise TypeError("'max_count' is only valid with 'multiple=True'.")''',
                 '''                pass''')]),
    Mutant("zero_allowed", "max_count=0 accepted",
           [Edit(CORE, "            if max_count < 1:\n", "            if max_count < 0:\n")]),
    Mutant("commandline_only", "values from environment variables are not limited",
           [Edit(CORE, '''            self.max_count is not None
            and value is not None''', '''            self.max_count is not None
            and value is not None
            and ctx.get_parameter_source(self.name) == ParameterSource.COMMANDLINE''')]),
    Mutant("truncate_instead", "excess values are silently dropped",
           [Edit(CORE, '''            raise BadParameter(
                _("At most {max} values are allowed (got {count}).").format(
                    max=self.max_count, count=len(value)
                ),
                ctx=ctx,
                param=self,
            )''', '''            value = value[: self.max_count]''')]),
]

FEATURE_TESTS = '''"""Feature tests: Option(multiple=True, max_count=N)."""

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
    assert runner.invoke(_cli(), []).output == "none\\n"
    result = runner.invoke(_cli(), ["--tag", "a", "--tag", "b", "--tag", "c"])
    assert result.exit_code == 0, result.output
    assert result.output == "a,b,c\\n"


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
    assert ok.output == "((1, 2), (3, 4), (5, 6))\\n"
    bad = runner.invoke(cli, ["--pt", "1", "2"] * 4)
    assert bad.exit_code == 2
    assert "At most 3 values are allowed (got 4)." in bad.output


def test_envvar_values_limited():
    """Covers: R5"""
    runner = CliRunner()
    ok = runner.invoke(_cli(), [], env={"TAGS": "x y"})
    assert ok.output == "x,y\\n"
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
    assert runner.invoke(cli, ["--tag", "a"]).output == "ran\\n"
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
'''

REGRESSION_TESTS = '''"""Regression tests: multiple options without max_count are unlimited."""

import click
from click.testing import CliRunner


def test_unlimited_multiple_option():
    @click.command()
    @click.option("--tag", multiple=True)
    def cli(tag):
        click.echo(len(tag))

    result = CliRunner().invoke(cli, ["--tag", "x"] * 50)
    assert result.exit_code == 0
    assert result.output == "50\\n"


def test_nargs_validation_message_unchanged():
    @click.command()
    @click.option("--pt", nargs=2, multiple=True)
    def cli(pt):
        pass

    result = CliRunner().invoke(cli, ["--pt", "1"])
    assert result.exit_code == 2
    assert "Option '--pt' requires 2 arguments." in result.output
'''

FEATURE = FeatureSpec(
    slug="option-max-count",
    title="Occurrence limit for multiple-value options",
    kind="limit_rule",
    difficulty="easy",
    summary=(
        "Options declared with `multiple=True` accept an unbounded number of "
        "occurrences. Many tools need an upper bound (at most three `--tag` "
        "labels, at most two `--mirror` hosts). Click options should support "
        "declaring that bound and enforce it with a standard usage error."
    ),
    interface='''```python
click.Option(param_decls, ..., multiple=True, max_count=None)
@click.option("--tag", multiple=True, max_count=3)
```
The limit is exposed as `option.max_count` (`None` when unlimited).''',
    requirements=[
        Requirement("R1", "`click.Option` accepts a `max_count` keyword (default `None`), exposed as the `max_count` attribute. It is only valid together with `multiple=True`; otherwise construction raises `TypeError`. A value that is not an `int` (booleans included) or is smaller than 1 raises `ValueError`."),
        Requirement("R2", "When the option is given at most `max_count` times the parsed value is exactly what it would be without the limit."),
        Requirement("R3", "When it is given more often, parameter processing fails with a `BadParameter` whose message is `At most <max_count> values are allowed (got <n>).`; on the command line this is the usual `Invalid value for '<opt>': ...` usage error with exit code 2."),
        Requirement("R4", "The limit counts occurrences of the option, not individual values: for an option with `nargs=2`, each `--pt X Y` counts once."),
        Requirement("R5", "The limit applies to the final value no matter where it came from, including values read from an environment variable."),
        Requirement("R6", "The limit is enforced before the option's `callback` runs; the callback is not called when the limit is exceeded."),
        Requirement("R7", "Options without `max_count` keep their current unlimited behaviour; help output and `to_info_dict()` are unchanged."),
    ],
    out_of_scope=[
        "A minimum count is not required.",
        "Showing the limit in `--help` is not required.",
    ],
    anchors=[Edit(CORE, a, "") for a in (SIG_ANCHOR, ATTRS_ANCHOR, INFO_ANCHOR)],
    absent_markers=[Edit(CORE, "max_count", "")],
    solution=SOLUTION,
    alt_solution=ALT_SOLUTION,
    mutants=MUTANTS,
    feature_tests=FEATURE_TESTS,
    regression_tests=REGRESSION_TESTS,
)
