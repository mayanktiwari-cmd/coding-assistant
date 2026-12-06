"""Feature: IntRange(step=...) - values must lie on a grid (validation rule)."""

from taskgen.models import Edit, FeatureSpec, Mutant, Requirement

TYPES = "src/click/types.py"

ANCHOR = '''    name = "integer range"

    def _clamp(  # type: ignore
        self, bound: int, dir: "te.Literal[1, -1]", open: bool
    ) -> int:
        if not open:
            return bound

        return bound + dir
'''

SOLUTION = [
    Edit(TYPES, ANCHOR, '''    name = "integer range"

    def __init__(
        self,
        min: t.Optional[float] = None,
        max: t.Optional[float] = None,
        min_open: bool = False,
        max_open: bool = False,
        clamp: bool = False,
        step: t.Optional[int] = None,
    ) -> None:
        super().__init__(
            min=min, max=max, min_open=min_open, max_open=max_open, clamp=clamp
        )

        if step is not None and (
            isinstance(step, bool) or not isinstance(step, int) or step < 1
        ):
            raise ValueError("'step' must be a positive integer.")

        self.step = step

    def convert(
        self, value: t.Any, param: t.Optional["Parameter"], ctx: t.Optional["Context"]
    ) -> t.Any:
        number = IntParamType.convert(self, value, param, ctx)
        rv = super().convert(value, param, ctx)

        if self.step is None:
            return rv

        base = self.min if self.min is not None else 0
        offset = (rv - base) % self.step

        if not offset:
            return rv

        if rv != number:
            # The value was clamped onto a range boundary; move it to the
            # nearest grid value that is still inside the range.
            if number < rv:
                return rv + (self.step - offset)

            return rv - offset

        self.fail(
            _("{value} is not a valid step: expected {base} plus a multiple of {step}.").format(
                value=rv, base=base, step=self.step
            ),
            param,
            ctx,
        )

    def _clamp(  # type: ignore
        self, bound: int, dir: "te.Literal[1, -1]", open: bool
    ) -> int:
        if not open:
            return bound

        return bound + dir
'''),
]

ALT_SOLUTION = [
    Edit(TYPES, ANCHOR, '''    name = "integer range"

    def __init__(self, *args: t.Any, step: t.Any = None, **kwargs: t.Any) -> None:
        import numbers

        super().__init__(*args, **kwargs)
        ok = step is None or (
            isinstance(step, numbers.Integral) and type(step) is not bool and step > 0
        )
        if not ok:
            raise ValueError("invalid step")
        self.step = step

    def convert(
        self, value: t.Any, param: t.Optional["Parameter"], ctx: t.Optional["Context"]
    ) -> t.Any:
        raw = int(_NumberParamTypeBase.convert(self, value, param, ctx))
        rv = int(super().convert(value, param, ctx))
        if not self.step:
            return rv
        origin = 0 if self.min is None else int(self.min)
        k, rem = divmod(rv - origin, self.step)
        if rem == 0:
            return rv
        if raw > rv:  # clamped at the top: round down
            return origin + k * self.step
        if raw < rv:  # clamped at the bottom: round up
            return origin + (k + 1) * self.step
        self.fail(
            f"{rv} is not a valid step: expected {origin} plus a multiple of"
            f" {self.step}.",
            param,
            ctx,
        )

    def _clamp(  # type: ignore
        self, bound: int, dir: "te.Literal[1, -1]", open: bool
    ) -> int:
        if not open:
            return bound

        return bound + dir
'''),
]

MUTANTS = [
    Mutant("base_always_zero", "grid origin ignores min",
           [Edit(TYPES, "        base = self.min if self.min is not None else 0\n",
                 "        base = 0\n")]),
    Mutant("no_clamp_snapping", "clamped values are not moved onto the grid",
           [Edit(TYPES, '''        if rv != number:
            # The value''', '''        if False:
            # The value''')]),
    Mutant("high_clamp_rounds_up", "values clamped at max are rounded up (outside the range)",
           [Edit(TYPES, '''            return rv - offset
''', '''            return rv + (self.step - offset)
''')]),
    Mutant("no_step_validation", "invalid step values are accepted",
           [Edit(TYPES, '''            raise ValueError("'step' must be a positive integer.")''',
                 '''            pass''')]),
    Mutant("bool_step_accepted", "True is accepted as step=1",
           [Edit(TYPES, '''            isinstance(step, bool) or not isinstance(step, int) or step < 1''',
                 '''            not isinstance(step, int) or step < 1''')]),
    Mutant("clamp_hides_offgrid", "in-range off-grid values are silently snapped when clamp=True",
           [Edit(TYPES, '''        if rv != number:
            # The value''', '''        if self.clamp:
            # The value''')]),
    Mutant("generic_message", "error message lacks the grid description",
           [Edit(TYPES, '''            _("{value} is not a valid step: expected {base} plus a multiple of {step}.").format(''',
                 '''            _("{value} is not allowed.").format(''')]),
]

FEATURE_TESTS = '''"""Feature tests: click.IntRange(step=...)."""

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
        assert result.output == f"{int(v)}\\n"


def test_off_grid_value_rejected():
    """Covers: R2, R3"""
    result = _run(click.IntRange(0, 100, step=5), "--n", "7")
    assert result.exit_code == 2
    assert "7 is not a valid step: expected 0 plus a multiple of 5." in result.output


def test_grid_origin_is_min():
    """Covers: R2"""
    t = click.IntRange(1, 9, step=2)
    assert _run(t, "--n", "3").output == "3\\n"
    result = _run(t, "--n", "4")
    assert result.exit_code == 2
    assert "expected 1 plus a multiple of 2" in result.output


def test_grid_origin_zero_without_min():
    """Covers: R2"""
    t = click.IntRange(max=50, step=10)
    assert _run(t, "--n", "-20").output == "-20\\n"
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
'''

REGRESSION_TESTS = '''"""Regression tests: ranges without step behave as before."""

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

    assert CliRunner().invoke(cli, ["-vvv"]).output == "3\\n"


def test_floatrange_unchanged():
    t = click.FloatRange(0, 1)
    assert t.convert("0.25", None, None) == 0.25
'''

FEATURE = FeatureSpec(
    slug="intrange-step",
    title="Step (grid) constraint for click.IntRange",
    kind="validation_rule",
    difficulty="medium",
    summary=(
        "Numeric options frequently only make sense on a grid: percentages in "
        "steps of 5, ports in blocks of 10, page sizes in multiples of 25. "
        "`click.IntRange` should support an optional `step` so that only "
        "values reachable from the lower bound in whole steps are accepted, "
        "and so that clamping lands on a valid grid value."
    ),
    interface='''```python
click.IntRange(min=None, max=None, min_open=False, max_open=False, clamp=False, step=None)
```
The new `step` argument is keyword-compatible with the existing positional order; the value is stored on
the instance as `.step`.''',
    requirements=[
        Requirement("R1", "`click.IntRange` accepts a `step` argument (default `None`) and exposes it as the `step` attribute. With `step=None` behaviour is unchanged."),
        Requirement("R2", "With a step, a value is valid only if it passes the normal range check and `(value - origin)` is a multiple of `step`, where the origin is `min` when a minimum is set and `0` otherwise. The normal out-of-range error takes precedence over the step error."),
        Requirement("R3", "An in-range value that is not on the grid fails with the parameter error message `<value> is not a valid step: expected <origin> plus a multiple of <step>.` (usage error, exit code 2 on the command line)."),
        Requirement("R4", "With `clamp=True`, a value outside the range is clamped to the nearest grid value that lies inside the range (honouring `min_open`/`max_open`): values below the range move up to the smallest valid value, values above move down to the largest valid value. Off-grid values that are already inside the range still fail as in R3."),
        Requirement("R5", "`step` must be a positive `int`; `0`, negatives, floats, strings and booleans raise `ValueError` when the type is constructed."),
        Requirement("R6", "`FloatRange`, `repr()`, help/metavar output and `to_info_dict()` are unchanged."),
    ],
    out_of_scope=[
        "A step for `FloatRange` is not required.",
        "Ranges that contain no grid value at all need no special handling.",
    ],
    anchors=[Edit(TYPES, ANCHOR, "")],
    absent_markers=[Edit(TYPES, "self.step", "")],
    solution=SOLUTION,
    alt_solution=ALT_SOLUTION,
    mutants=MUTANTS,
    feature_tests=FEATURE_TESTS,
    regression_tests=REGRESSION_TESTS,
)
