# Subcommand aliases for click groups

You are working in a checkout of `pallets/click` (version unknown) located at `/repo`, at commit `934813e4d421071a1b3db3973c02fe2721359a6e`. Implement the feature described below in the library source code.

## Background

CLI users often want short alternative names for frequently used subcommands (for example `ls` for `list-items`). Click groups should let developers register aliases for a subcommand so that invoking any alias runs the same command, while help output, the invoked subcommand name and introspection keep using the canonical name.

## Public interface

```python
@group.command(aliases=["ls", "l"])          # new keyword on Group.command()
def list_items(): ...

group.add_command(cmd, name=None, aliases=None)  # new keyword-capable parameter
```
`aliases` is a sequence of strings; a single plain string is treated as one alias.

## Requirements

- **R1.** `Group.command()` accepts an `aliases` keyword. Invoking the group with any alias runs the same command as its canonical name, including in `chain=True` groups.
- **R2.** `Group.add_command(cmd, name=None, aliases=None)` accepts aliases too. A plain string passed as `aliases` is one alias (it is not split into characters). Registering the same command object under several names, each with its own aliases, works.
- **R3.** When a command is invoked through an alias, the canonical (registered) name is used everywhere downstream: `ctx.invoked_subcommand` on the parent, `info_name` of the sub-context and therefore the usage line in the subcommand's `--help`.
- **R4.** Aliases are not commands of their own: `Group.list_commands()` returns only canonical names and the group's help listing does not show aliases as separate entries.
- **R5.** Conflicts raise `ValueError` at registration time: an alias equal to the command's own name, an alias equal to an existing command name, an alias already assigned to a different command, or registering a command whose name is already used as an alias.
- **R6.** Alias lookup honours the context's `token_normalize_func` the same way command names do (e.g. a lower-casing normaliser makes `LS` resolve the `ls` alias).
- **R7.** Names that are neither commands nor aliases still fail with the existing `No such command '<name>'.` usage error (exit code 2).

## Out of scope

- Aliases for `Group.group()` sub-groups and for `CommandCollection` are not required.
- Showing aliases inside the help text is not required.
- Shell completion of aliases is not required.

## Constraints

- All existing behaviour not mentioned above must stay the same; the existing test suite must keep passing.
- Do not modify or delete existing tests. Your change will be checked with additional hidden tests that exercise the requirements above.
- Use only the Python standard library and the project's existing dependencies.
