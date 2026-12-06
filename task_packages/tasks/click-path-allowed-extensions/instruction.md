# File extension allow-list for click.Path

You are working in a checkout of `pallets/click` (version unknown) located at `/repo`, at commit `934813e4d421071a1b3db3973c02fe2721359a6e`. Implement the feature described below in the library source code.

## Background

Commands that read or write specific file formats (CSV exports, JSON configs, tarballs) currently have to validate extensions in their own callbacks. `click.Path` should accept an allow-list of file extensions and reject other file names with a clear usage error.

## Public interface

```python
click.Path(..., executable=False, allowed_extensions=None)
```
`allowed_extensions` is `None`, a single extension string, or a sequence of extension strings such as
`[".csv", ".tsv"]` or `[".tar.gz"]`. The normalised tuple is exposed as `path_type.allowed_extensions`
(`None` when unset).

## Requirements

- **R1.** `click.Path` accepts a new keyword argument `allowed_extensions` (default `None`). The normalised value is available as the `allowed_extensions` attribute: `None`, or a tuple of lower-cased extensions in the order given. A single string counts as one extension.
- **R2.** A value is accepted when its final path component ends with one of the extensions, compared case-insensitively. Multi-part extensions such as `.tar.gz` work. A file name that consists only of the extension (e.g. `.env` for `[".env"]`) does not count as having that extension. `pathlib.Path` and other path-like inputs are supported, and `path_type` conversion still applies.
- **R3.** Other values fail with the parameter error `<Kind> '<value>' does not have an allowed extension (<ext1>, <ext2>, ...).` where `<Kind>` is the type's existing name in title case (`Path`, `File` or `Directory`) and the extensions are listed in normalised form, joined by `, `.
- **R4.** The check applies whether or not the path exists and regardless of the `exists` flag.
- **R5.** Paths that are existing directories, and `-` when `allow_dash=True`, are not subject to the extension check.
- **R6.** Invalid configuration raises `ValueError` at construction: an empty sequence, a non-string entry, or an entry that does not start with `.` or is just `.`.
- **R7.** With `allowed_extensions=None` all existing behaviour, messages and `to_info_dict()` output are unchanged.

## Out of scope

- Content sniffing / MIME detection is not required.
- Shell completion filtering by extension is not required.

## Constraints

- All existing behaviour not mentioned above must stay the same; the existing test suite must keep passing.
- Do not modify or delete existing tests. Your change will be checked with additional hidden tests that exercise the requirements above.
- Use only the Python standard library and the project's existing dependencies.
