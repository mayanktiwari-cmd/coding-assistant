# Step (grid) constraint for click.IntRange

You are working in a checkout of `pallets/click` (version unknown) located at `/repo`, at commit `934813e4d421071a1b3db3973c02fe2721359a6e`. Implement the feature described below in the library source code.

## Background

Numeric options frequently only make sense on a grid: percentages in steps of 5, ports in blocks of 10, page sizes in multiples of 25. `click.IntRange` should support an optional `step` so that only values reachable from the lower bound in whole steps are accepted, and so that clamping lands on a valid grid value.

## Public interface

```python
click.IntRange(min=None, max=None, min_open=False, max_open=False, clamp=False, step=None)
```
The new `step` argument is keyword-compatible with the existing positional order; the value is stored on
the instance as `.step`.

## Requirements

- **R1.** `click.IntRange` accepts a `step` argument (default `None`) and exposes it as the `step` attribute. With `step=None` behaviour is unchanged.
- **R2.** With a step, a value is valid only if it passes the normal range check and `(value - origin)` is a multiple of `step`, where the origin is `min` when a minimum is set and `0` otherwise. The normal out-of-range error takes precedence over the step error.
- **R3.** An in-range value that is not on the grid fails with the parameter error message `<value> is not a valid step: expected <origin> plus a multiple of <step>.` (usage error, exit code 2 on the command line).
- **R4.** With `clamp=True`, a value outside the range is clamped to the nearest grid value that lies inside the range (honouring `min_open`/`max_open`): values below the range move up to the smallest valid value, values above move down to the largest valid value. Off-grid values that are already inside the range still fail as in R3.
- **R5.** `step` must be a positive `int`; `0`, negatives, floats, strings and booleans raise `ValueError` when the type is constructed.
- **R6.** `FloatRange`, `repr()`, help/metavar output and `to_info_dict()` are unchanged.

## Out of scope

- A step for `FloatRange` is not required.
- Ranges that contain no grid value at all need no special handling.

## Constraints

- All existing behaviour not mentioned above must stay the same; the existing test suite must keep passing.
- Do not modify or delete existing tests. Your change will be checked with additional hidden tests that exercise the requirements above.
- Use only the Python standard library and the project's existing dependencies.
