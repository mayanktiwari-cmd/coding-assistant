# Occurrence limit for multiple-value options

You are working in a checkout of `pallets/click` (version unknown) located at `/repo`, at commit `934813e4d421071a1b3db3973c02fe2721359a6e`. Implement the feature described below in the library source code.

## Background

Options declared with `multiple=True` accept an unbounded number of occurrences. Many tools need an upper bound (at most three `--tag` labels, at most two `--mirror` hosts). Click options should support declaring that bound and enforce it with a standard usage error.

## Public interface

```python
click.Option(param_decls, ..., multiple=True, max_count=None)
@click.option("--tag", multiple=True, max_count=3)
```
The limit is exposed as `option.max_count` (`None` when unlimited).

## Requirements

- **R1.** `click.Option` accepts a `max_count` keyword (default `None`), exposed as the `max_count` attribute. It is only valid together with `multiple=True`; otherwise construction raises `TypeError`. A value that is not an `int` (booleans included) or is smaller than 1 raises `ValueError`.
- **R2.** When the option is given at most `max_count` times the parsed value is exactly what it would be without the limit.
- **R3.** When it is given more often, parameter processing fails with a `BadParameter` whose message is `At most <max_count> values are allowed (got <n>).`; on the command line this is the usual `Invalid value for '<opt>': ...` usage error with exit code 2.
- **R4.** The limit counts occurrences of the option, not individual values: for an option with `nargs=2`, each `--pt X Y` counts once.
- **R5.** The limit applies to the final value no matter where it came from, including values read from an environment variable.
- **R6.** The limit is enforced before the option's `callback` runs; the callback is not called when the limit is exceeded.
- **R7.** Options without `max_count` keep their current unlimited behaviour; help output and `to_info_dict()` are unchanged.

## Out of scope

- A minimum count is not required.
- Showing the limit in `--help` is not required.

## Constraints

- All existing behaviour not mentioned above must stay the same; the existing test suite must keep passing.
- Do not modify or delete existing tests. Your change will be checked with additional hidden tests that exercise the requirements above.
- Use only the Python standard library and the project's existing dependencies.
