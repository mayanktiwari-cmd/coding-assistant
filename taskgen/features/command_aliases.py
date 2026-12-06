"""Feature: subcommand aliases for click.Group (dispatch behaviour)."""

from taskgen.models import Edit, FeatureSpec, Mutant, Requirement

CORE = "src/click/core.py"

# --- hook points in the base commit -------------------------------------------------

INIT_ANCHOR = '''        #: The registered subcommands by their exported names.
        self.commands: t.MutableMapping[str, Command] = commands
'''

ADD_COMMAND_ANCHOR = '''    def add_command(self, cmd: Command, name: t.Optional[str] = None) -> None:
        """Registers another :class:`Command` with this group.  If the name
        is not provided, the name of the command is used.
        """
        name = name or cmd.name
        if name is None:
            raise TypeError("Command has no name.")
        _check_multicommand(self, name, cmd, register=True)
        self.commands[name] = cmd
'''

COMMAND_DECO_ANCHOR = '''        if self.command_class and kwargs.get("cls") is None:
            kwargs["cls"] = self.command_class

        def decorator(f: t.Callable[..., t.Any]) -> Command:
            cmd: Command = command(*args, **kwargs)(f)
            self.add_command(cmd)
            return cmd
'''

GET_COMMAND_ANCHOR = '''    def get_command(self, ctx: Context, cmd_name: str) -> t.Optional[Command]:
        return self.commands.get(cmd_name)

    def list_commands(self, ctx: Context) -> t.List[str]:
        return sorted(self.commands)
'''

# --- reference solution ------------------------------------------------------------

SOLUTION = [
    Edit(CORE, INIT_ANCHOR, INIT_ANCHOR + '''
        #: Maps alias names to the canonical names in :attr:`commands`.
        self._aliases: t.Dict[str, str] = {}
'''),
    Edit(CORE, ADD_COMMAND_ANCHOR, '''    def add_command(
        self,
        cmd: Command,
        name: t.Optional[str] = None,
        aliases: t.Optional[t.Sequence[str]] = None,
    ) -> None:
        """Registers another :class:`Command` with this group.  If the name
        is not provided, the name of the command is used.

        :param aliases: Alternative names that also invoke the command.

        .. versionchanged:: 8.2
            Added the ``aliases`` parameter.
        """
        name = name or cmd.name
        if name is None:
            raise TypeError("Command has no name.")
        _check_multicommand(self, name, cmd, register=True)

        if isinstance(aliases, str):
            aliases = [aliases]

        alias_list = list(aliases or ())

        if name in self._aliases:
            raise ValueError(
                f"Cannot register command {name!r}: the name is already used as"
                f" an alias of {self._aliases[name]!r}."
            )

        for alias in alias_list:
            if alias == name or alias in self.commands:
                raise ValueError(
                    f"Alias {alias!r} conflicts with an existing command name."
                )

            owner = self._aliases.get(alias)

            if owner is not None and owner != name:
                raise ValueError(
                    f"Alias {alias!r} is already used by command {owner!r}."
                )

        self.commands[name] = cmd

        for alias in alias_list:
            self._aliases[alias] = name
'''),
    Edit(CORE, COMMAND_DECO_ANCHOR, '''        if self.command_class and kwargs.get("cls") is None:
            kwargs["cls"] = self.command_class

        aliases = kwargs.pop("aliases", None)

        def decorator(f: t.Callable[..., t.Any]) -> Command:
            cmd: Command = command(*args, **kwargs)(f)
            self.add_command(cmd, aliases=aliases)
            return cmd
'''),
    Edit(CORE, GET_COMMAND_ANCHOR, '''    def get_command(self, ctx: Context, cmd_name: str) -> t.Optional[Command]:
        cmd = self.commands.get(cmd_name)

        if cmd is None and cmd_name in self._aliases:
            cmd = self.commands.get(self._aliases[cmd_name])

        return cmd

    def resolve_command(
        self, ctx: Context, args: t.List[str]
    ) -> t.Tuple[t.Optional[str], t.Optional[Command], t.List[str]]:
        cmd_name, cmd, rest = super().resolve_command(ctx, args)

        if (
            cmd_name is not None
            and cmd_name not in self.commands
            and cmd_name in self._aliases
        ):
            cmd_name = self._aliases[cmd_name]

        return cmd_name, cmd, rest

    def list_commands(self, ctx: Context) -> t.List[str]:
        return sorted(self.commands)
'''),
]

# --- independent second implementation (rewrites argv before dispatch) ----------

ALT_SOLUTION = [
    Edit(CORE, INIT_ANCHOR, INIT_ANCHOR + '''        self.alias_table: t.Dict[str, str] = {}
'''),
    Edit(CORE, ADD_COMMAND_ANCHOR, '''    def add_command(
        self, cmd: Command, name: t.Optional[str] = None, aliases: t.Any = None
    ) -> None:
        name = name or cmd.name
        if name is None:
            raise TypeError("Command has no name.")
        _check_multicommand(self, name, cmd, register=True)
        new = [aliases] if isinstance(aliases, str) else list(aliases or [])
        taken = set(self.commands) | {name}
        problems = [a for a in new if a in taken]
        problems += [a for a in new if self.alias_table.get(a, name) != name]
        if name in self.alias_table or problems:
            raise ValueError("alias conflict: " + ", ".join(problems or [name]))
        self.commands[name] = cmd
        self.alias_table.update(dict.fromkeys(new, name))
'''),
    Edit(CORE, COMMAND_DECO_ANCHOR, '''        if self.command_class and kwargs.get("cls") is None:
            kwargs["cls"] = self.command_class

        alias_names = kwargs.pop("aliases", ())

        def decorator(f: t.Callable[..., t.Any]) -> Command:
            cmd: Command = command(*args, **kwargs)(f)
            self.add_command(cmd, None, alias_names)
            return cmd
'''),
    Edit(CORE, GET_COMMAND_ANCHOR, GET_COMMAND_ANCHOR + '''
    def resolve_command(
        self, ctx: Context, args: t.List[str]
    ) -> t.Tuple[t.Optional[str], t.Optional[Command], t.List[str]]:
        if args:
            first = make_str(args[0])
            target = self.alias_table.get(first)
            if target is None and ctx.token_normalize_func is not None:
                target = self.alias_table.get(ctx.token_normalize_func(first))
            if target is not None and first not in self.commands:
                args = [target, *args[1:]]
        return super().resolve_command(ctx, args)
'''),
]

# --- mutants (applied on top of the reference solution) ------------------------

MUTANTS = [
    Mutant(
        "alias_lookup_removed",
        "get_command ignores aliases",
        [Edit(CORE, '''        if cmd is None and cmd_name in self._aliases:
            cmd = self.commands.get(self._aliases[cmd_name])
''', "")],
    ),
    Mutant(
        "alias_name_leaks",
        "resolve_command reports the alias instead of the canonical name",
        [Edit(CORE, '''            cmd_name = self._aliases[cmd_name]

        return cmd_name, cmd, rest''', '''            pass

        return cmd_name, cmd, rest''')],
    ),
    Mutant(
        "no_conflict_check",
        "aliases that shadow command names are accepted",
        [Edit(CORE, '''            if alias == name or alias in self.commands:''',
              '''            if alias == name:''')],
    ),
    Mutant(
        "alias_stealing_allowed",
        "an alias can be re-assigned to a different command",
        [Edit(CORE, '''            if owner is not None and owner != name:''',
              '''            if False:''')],
    ),
    Mutant(
        "decorator_drops_aliases",
        "Group.command() ignores the aliases keyword",
        [Edit(CORE, '''            self.add_command(cmd, aliases=aliases)''',
              '''            self.add_command(cmd)''')],
    ),
    Mutant(
        "aliases_listed",
        "aliases are reported by list_commands / help",
        [Edit(CORE, '''    def list_commands(self, ctx: Context) -> t.List[str]:
        return sorted(self.commands)


class CommandCollection''', '''    def list_commands(self, ctx: Context) -> t.List[str]:
        return sorted([*self.commands, *self._aliases])


class CommandCollection''')],
    ),
    Mutant(
        "string_alias_split",
        "a plain string is treated as a sequence of one-letter aliases",
        [Edit(CORE, '''        if isinstance(aliases, str):
            aliases = [aliases]
''', "")],
    ),
]

FEATURE_TESTS = '''"""Feature tests: subcommand aliases for click.Group."""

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
        assert result.output == "listing\\n"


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
        assert result.output == "ok\\n"


def test_string_alias_is_single_name():
    """Covers: R2"""

    @click.group()
    def cli():
        pass

    @cli.command(aliases="go")
    def start():
        click.echo("started")

    runner = CliRunner()
    assert runner.invoke(cli, ["go"]).output == "started\\n"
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
    assert result.output == "listing\\n"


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
'''

REGRESSION_TESTS = '''"""Regression tests: groups without aliases behave exactly as before."""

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
    assert runner.invoke(cli, ["hello"]).output == "hi\\n"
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
    assert CliRunner().invoke(cli, ["greet"]).output == "hi\\n"
    with click.Context(cli) as ctx:
        assert cli.list_commands(ctx) == ["greet"]
'''

FEATURE = FeatureSpec(
    slug="group-command-aliases",
    title="Subcommand aliases for click groups",
    kind="dispatch",
    difficulty="medium",
    summary=(
        "CLI users often want short alternative names for frequently used "
        "subcommands (for example `ls` for `list-items`). Click groups should "
        "let developers register aliases for a subcommand so that invoking any "
        "alias runs the same command, while help output, the invoked "
        "subcommand name and introspection keep using the canonical name."
    ),
    interface='''```python
@group.command(aliases=["ls", "l"])          # new keyword on Group.command()
def list_items(): ...

group.add_command(cmd, name=None, aliases=None)  # new keyword-capable parameter
```
`aliases` is a sequence of strings; a single plain string is treated as one alias.''',
    requirements=[
        Requirement("R1", "`Group.command()` accepts an `aliases` keyword. Invoking the group with any alias runs the same command as its canonical name, including in `chain=True` groups."),
        Requirement("R2", "`Group.add_command(cmd, name=None, aliases=None)` accepts aliases too. A plain string passed as `aliases` is one alias (it is not split into characters). Registering the same command object under several names, each with its own aliases, works."),
        Requirement("R3", "When a command is invoked through an alias, the canonical (registered) name is used everywhere downstream: `ctx.invoked_subcommand` on the parent, `info_name` of the sub-context and therefore the usage line in the subcommand's `--help`."),
        Requirement("R4", "Aliases are not commands of their own: `Group.list_commands()` returns only canonical names and the group's help listing does not show aliases as separate entries."),
        Requirement("R5", "Conflicts raise `ValueError` at registration time: an alias equal to the command's own name, an alias equal to an existing command name, an alias already assigned to a different command, or registering a command whose name is already used as an alias."),
        Requirement("R6", "Alias lookup honours the context's `token_normalize_func` the same way command names do (e.g. a lower-casing normaliser makes `LS` resolve the `ls` alias)."),
        Requirement("R7", "Names that are neither commands nor aliases still fail with the existing `No such command '<name>'.` usage error (exit code 2)."),
    ],
    out_of_scope=[
        "Aliases for `Group.group()` sub-groups and for `CommandCollection` are not required.",
        "Showing aliases inside the help text is not required.",
        "Shell completion of aliases is not required.",
    ],
    anchors=[Edit(CORE, a, "") for a in (INIT_ANCHOR, ADD_COMMAND_ANCHOR, COMMAND_DECO_ANCHOR, GET_COMMAND_ANCHOR)],
    absent_markers=[Edit(CORE, "aliases", "")],
    solution=SOLUTION,
    alt_solution=ALT_SOLUTION,
    mutants=MUTANTS,
    feature_tests=FEATURE_TESTS,
    regression_tests=REGRESSION_TESTS,
)
