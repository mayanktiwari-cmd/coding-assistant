# Mutually exclusive options with conflicts_with

You are working in a checkout of `pallets/click` (version unknown) located at `/repo`, at commit `934813e4d421071a1b3db3973c02fe2721359a6e`. Implement the feature described below in the library source code.

## Background

Many CLIs have options that must not be combined, such as `--json` and `--csv` output modes. Today every Click user writes ad-hoc callbacks for this. Click options should be able to declare which other parameters they cannot be combined with, and Click should reject such invocations with a clear usage error.

## Public interface

```python
click.Option(param_decls, ..., conflicts_with=None)
@click.option("--json", "as_json", is_flag=True, conflicts_with=["as_csv"])
```
`conflicts_with` names other parameters by their Python parameter name (`param.name`), either as a
single string or a sequence of strings. The normalised value is available as `option.conflicts_with`
(a tuple-like sequence of names, empty when not set).

## Requirements

- **R1.** `click.Option` (and therefore `@click.option`) accepts a `conflicts_with` keyword: `None` (default), a single parameter name, or a sequence of names. The option exposes the names as `option.conflicts_with`, a sequence that is empty when nothing was declared.
- **R2.** If an option and any parameter it conflicts with are both given on the command line, the command fails with a usage error (exit code 2) and the message `Option '<this option>' cannot be used together with '<other option>'.`, where each option is shown by its first declared flag (e.g. `--json`). The command callback is not invoked.
- **R3.** A conflict declared on only one of the two options is enforced regardless of the order in which they appear on the command line.
- **R4.** Only explicit command-line usage counts. Values that come from defaults, `default_map` or environment variables never trigger a conflict.
- **R5.** Using only one of the conflicting options (or none) behaves exactly as before; parsed values are unchanged.
- **R6.** Declaring an option as conflicting with its own name raises `ValueError` when the option is constructed.
- **R7.** When several names are listed, combining the option with any one of them is a conflict.

## Out of scope

- Validating that the listed names exist on the command is not required (unknown names are simply never present).
- Showing conflicts in `--help` output is not required.
- `to_info_dict()` output must not change.

## Constraints

- All existing behaviour not mentioned above must stay the same; the existing test suite must keep passing.
- Do not modify or delete existing tests. Your change will be checked with additional hidden tests that exercise the requirements above.
- Use only the Python standard library and the project's existing dependencies.
