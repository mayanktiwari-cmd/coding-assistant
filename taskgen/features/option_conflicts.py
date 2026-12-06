"""Feature: mutually exclusive options via Option(conflicts_with=...) (interaction rule)."""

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

PARSE_ANCHOR = '''        opts, args, param_order = parser.parse_args(args=args)

        for param in iter_params_for_processing(param_order, self.get_params(ctx)):
            value, args = param.handle_parse_result(ctx, opts, args)
'''

SIG_NEW = '''        show_envvar: bool = False,
        conflicts_with: t.Optional[t.Union[str, t.Sequence[str]]] = None,
        **attrs: t.Any,
    ) -> None:
        if help:
            help = inspect.cleandoc(help)
'''

SOLUTION = [
    Edit(CORE, SIG_ANCHOR, SIG_NEW),
    Edit(CORE, ATTRS_ANCHOR, ATTRS_ANCHOR + '''
        if conflicts_with is None:
            conflicts_with = ()
        elif isinstance(conflicts_with, str):
            conflicts_with = (conflicts_with,)

        self.conflicts_with: t.Tuple[str, ...] = tuple(conflicts_with)

        if self.name is not None and self.name in self.conflicts_with:
            raise ValueError(
                f"Option {self.name!r} cannot conflict with itself."
            )
'''),
    Edit(CORE, INFO_ANCHOR, '''    def handle_parse_result(
        self, ctx: Context, opts: t.Mapping[str, t.Any], args: t.List[str]
    ) -> t.Tuple[t.Any, t.List[str]]:
        if self.conflicts_with and self.name in opts and not ctx.resilient_parsing:
            for other_name in self.conflicts_with:
                if other_name not in opts:
                    continue

                other_label = other_name

                for param in ctx.command.get_params(ctx):
                    if param.name == other_name:
                        other_label = (
                            param.opts[0] if isinstance(param, Option) else
                            param.human_readable_name
                        )
                        break

                ctx.fail(
                    _("Option {name!r} cannot be used together with {other!r}.").format(
                        name=self.opts[0], other=other_label
                    )
                )

        return super().handle_parse_result(ctx, opts, args)

''' + INFO_ANCHOR),
]

# Independent implementation: validate after parsing, in Command.parse_args.
ALT_SOLUTION = [
    Edit(CORE, SIG_ANCHOR, SIG_NEW),
    Edit(CORE, ATTRS_ANCHOR, ATTRS_ANCHOR + '''        names = [conflicts_with] if isinstance(conflicts_with, str) else conflicts_with
        self.conflicts_with = list(names or [])
        if self.name in self.conflicts_with:
            raise ValueError("an option cannot conflict with itself")
'''),
    Edit(CORE, PARSE_ANCHOR, '''        opts, args, param_order = parser.parse_args(args=args)

        if not ctx.resilient_parsing:
            by_name = {p.name: p for p in self.get_params(ctx)}
            for p in param_order:
                for other in getattr(p, "conflicts_with", None) or []:
                    if other in opts and p.name in opts:
                        o = by_name.get(other)
                        label = o.opts[0] if isinstance(o, Option) else other
                        ctx.fail(
                            f"Option {p.opts[0]!r} cannot be used together"
                            f" with {label!r}."
                        )

        for param in iter_params_for_processing(param_order, self.get_params(ctx)):
            value, args = param.handle_parse_result(ctx, opts, args)
'''),
]

MUTANTS = [
    Mutant(
        "checks_ctx_params",
        "conflict detected via already-processed ctx.params (order dependent, counts defaults)",
        [Edit(CORE, '''                if other_name not in opts:
                    continue''', '''                if other_name not in ctx.params:
                    continue''')],
    ),
    Mutant(
        "ignores_own_presence",
        "raises even when the declaring option itself was not given",
        [Edit(CORE, '''        if self.conflicts_with and self.name in opts and not ctx.resilient_parsing:''',
              '''        if self.conflicts_with and not ctx.resilient_parsing:''')],
    ),
    Mutant(
        "string_split_into_chars",
        "a single string is iterated character by character",
        [Edit(CORE, '''        elif isinstance(conflicts_with, str):
            conflicts_with = (conflicts_with,)
''', "")],
    ),
    Mutant(
        "self_conflict_allowed",
        "no ValueError when an option lists itself",
        [Edit(CORE, '''        if self.name is not None and self.name in self.conflicts_with:''',
              '''        if False:''')],
    ),
    Mutant(
        "only_first_name_checked",
        "only the first entry of conflicts_with is enforced",
        [Edit(CORE, '''            for other_name in self.conflicts_with:
                if other_name not in opts:''', '''            for other_name in self.conflicts_with[:1]:
                if other_name not in opts:''')],
    ),
    Mutant(
        "message_without_other",
        "error message does not name the other option",
        [Edit(CORE, '''                        name=self.opts[0], other=other_label''',
              '''                        name=self.opts[0], other="another option"''')],
    ),
    Mutant(
        "warn_instead_of_fail",
        "conflict only prints a warning and continues",
        [Edit(CORE, '''                ctx.fail(
                    _("Option {name!r} cannot be used together with {other!r}.").format(
                        name=self.opts[0], other=other_label
                    )
                )''', '''                echo(
                    _("Option {name!r} cannot be used together with {other!r}.").format(
                        name=self.opts[0], other=other_label
                    ),
                    err=True,
                )''')],
    ),
]

FEATURE_TESTS = '''"""Feature tests: Option(conflicts_with=...)."""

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
    assert result.output == "json=True csv=False fmt=text verbose=True\\n"
    result = runner.invoke(_make_cli(), ["--csv", "--format", "x"])
    assert result.exit_code == 0, result.output
    assert result.output == "json=False csv=True fmt=x verbose=False\\n"


def test_defaults_and_envvars_do_not_conflict():
    """Covers: R4"""
    result = CliRunner().invoke(
        _make_cli(), ["--json"], env={"REPORT_FORMAT": "yaml"}
    )
    assert result.exit_code == 0, result.output
    assert result.output == "json=True csv=False fmt=yaml verbose=False\\n"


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
'''

REGRESSION_TESTS = '''"""Regression tests: options without conflicts_with behave as before."""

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
    assert result.output == "True True\\n"


def test_unknown_option_kwarg_still_rejected():
    import pytest

    with pytest.raises(TypeError):
        click.Option(["--x"], not_a_real_parameter=True)
'''

FEATURE = FeatureSpec(
    slug="option-conflicts-with",
    title="Mutually exclusive options with conflicts_with",
    kind="interaction",
    difficulty="medium",
    summary=(
        "Many CLIs have options that must not be combined, such as `--json` "
        "and `--csv` output modes. Today every Click user writes ad-hoc "
        "callbacks for this. Click options should be able to declare which "
        "other parameters they cannot be combined with, and Click should "
        "reject such invocations with a clear usage error."
    ),
    interface='''```python
click.Option(param_decls, ..., conflicts_with=None)
@click.option("--json", "as_json", is_flag=True, conflicts_with=["as_csv"])
```
`conflicts_with` names other parameters by their Python parameter name (`param.name`), either as a
single string or a sequence of strings. The normalised value is available as `option.conflicts_with`
(a tuple-like sequence of names, empty when not set).''',
    requirements=[
        Requirement("R1", "`click.Option` (and therefore `@click.option`) accepts a `conflicts_with` keyword: `None` (default), a single parameter name, or a sequence of names. The option exposes the names as `option.conflicts_with`, a sequence that is empty when nothing was declared."),
        Requirement("R2", "If an option and any parameter it conflicts with are both given on the command line, the command fails with a usage error (exit code 2) and the message `Option '<this option>' cannot be used together with '<other option>'.`, where each option is shown by its first declared flag (e.g. `--json`). The command callback is not invoked."),
        Requirement("R3", "A conflict declared on only one of the two options is enforced regardless of the order in which they appear on the command line."),
        Requirement("R4", "Only explicit command-line usage counts. Values that come from defaults, `default_map` or environment variables never trigger a conflict."),
        Requirement("R5", "Using only one of the conflicting options (or none) behaves exactly as before; parsed values are unchanged."),
        Requirement("R6", "Declaring an option as conflicting with its own name raises `ValueError` when the option is constructed."),
        Requirement("R7", "When several names are listed, combining the option with any one of them is a conflict."),
    ],
    out_of_scope=[
        "Validating that the listed names exist on the command is not required (unknown names are simply never present).",
        "Showing conflicts in `--help` output is not required.",
        "`to_info_dict()` output must not change.",
    ],
    anchors=[Edit(CORE, a, "") for a in (SIG_ANCHOR, ATTRS_ANCHOR, INFO_ANCHOR, PARSE_ANCHOR)],
    absent_markers=[Edit(CORE, "conflicts_with", "")],
    solution=SOLUTION,
    alt_solution=ALT_SOLUTION,
    mutants=MUTANTS,
    feature_tests=FEATURE_TESTS,
    regression_tests=REGRESSION_TESTS,
)
