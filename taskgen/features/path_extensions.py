"""Feature: click.Path(allowed_extensions=...) (new parameter + validation rule)."""

from taskgen.models import Edit, FeatureSpec, Mutant, Requirement

TYPES = "src/click/types.py"

SIG_ANCHOR = '''        path_type: t.Optional[t.Type[t.Any]] = None,
        executable: bool = False,
    ):
        self.exists = exists
'''

ATTR_ANCHOR = '''        self.allow_dash = allow_dash
        self.type = path_type
'''

CONVERT_ANCHOR = '''        is_dash = self.file_okay and self.allow_dash and rv in (b"-", "-")

        if not is_dash:
            if self.resolve_path:
'''

SIG_NEW = '''        path_type: t.Optional[t.Type[t.Any]] = None,
        executable: bool = False,
        allowed_extensions: t.Optional[t.Union[str, t.Sequence[str]]] = None,
    ):
        self.exists = exists
'''

SOLUTION = [
    Edit(TYPES, SIG_ANCHOR, SIG_NEW),
    Edit(TYPES, ATTR_ANCHOR, ATTR_ANCHOR + '''
        if isinstance(allowed_extensions, str):
            allowed_extensions = (allowed_extensions,)

        if allowed_extensions is not None:
            normalized = []

            for ext in allowed_extensions:
                if not isinstance(ext, str) or not ext.startswith(".") or ext == ".":
                    raise ValueError(
                        f"Invalid extension {ext!r}: extensions must start with '.'."
                    )

                normalized.append(ext.lower())

            if not normalized:
                raise ValueError("'allowed_extensions' must not be empty.")

            self.allowed_extensions: t.Optional[t.Tuple[str, ...]] = tuple(normalized)
        else:
            self.allowed_extensions = None
'''),
    Edit(TYPES, CONVERT_ANCHOR, '''        is_dash = self.file_okay and self.allow_dash and rv in (b"-", "-")

        if not is_dash:
            if self.allowed_extensions is not None and not os.path.isdir(rv):
                basename = os.path.basename(os.fsdecode(rv)).lower()

                if not any(
                    basename.endswith(ext) and len(basename) > len(ext)
                    for ext in self.allowed_extensions
                ):
                    self.fail(
                        _(
                            "{name} {filename!r} does not have an allowed"
                            " extension ({extensions})."
                        ).format(
                            name=self.name.title(),
                            filename=format_filename(value),
                            extensions=", ".join(self.allowed_extensions),
                        ),
                        param,
                        ctx,
                    )

            if self.resolve_path:
'''),
]

ALT_SOLUTION = [
    Edit(TYPES, SIG_ANCHOR, SIG_NEW),
    Edit(TYPES, ATTR_ANCHOR, ATTR_ANCHOR + '''        self.allowed_extensions = _normalize_extensions(allowed_extensions)
'''),
    Edit(TYPES, '''class Path(ParamType):
''', '''def _normalize_extensions(exts: t.Any) -> t.Optional[t.Tuple[str, ...]]:
    if exts is None:
        return None
    items = [exts] if isinstance(exts, str) else list(exts)
    bad = [e for e in items if not (isinstance(e, str) and len(e) > 1 and e[0] == ".")]
    if bad or not items:
        raise ValueError(f"bad allowed_extensions: {exts!r}")
    return tuple(e.lower() for e in items)


class Path(ParamType):
'''),
    Edit(TYPES, CONVERT_ANCHOR, '''        is_dash = self.file_okay and self.allow_dash and rv in (b"-", "-")

        if not is_dash and self.allowed_extensions:
            import pathlib

            p = pathlib.PurePath(os.fsdecode(rv))
            stem_ok = p.name.lower()
            hits = [e for e in self.allowed_extensions if stem_ok[: -len(e)] and stem_ok.endswith(e)]
            if not hits and not pathlib.Path(os.fsdecode(rv)).is_dir():
                self.fail(
                    "{} {!r} does not have an allowed extension ({}).".format(
                        self.name.title(),
                        format_filename(value),
                        ", ".join(self.allowed_extensions),
                    ),
                    param,
                    ctx,
                )

        if not is_dash:
            if self.resolve_path:
'''),
]

MUTANTS = [
    Mutant("case_sensitive", "extension comparison is case-sensitive",
           [Edit(TYPES, "                basename = os.path.basename(os.fsdecode(rv)).lower()\n",
                 "                basename = os.path.basename(os.fsdecode(rv))\n")]),
    Mutant("single_suffix_only", "multi-part extensions such as .tar.gz are not supported",
           [Edit(TYPES, "                    basename.endswith(ext) and len(basename) > len(ext)\n",
                 "                    os.path.splitext(basename)[1] == ext and len(basename) > len(ext)\n")]),
    Mutant("dotfile_counts", "a file named exactly like the extension is accepted",
           [Edit(TYPES, "                    basename.endswith(ext) and len(basename) > len(ext)\n",
                 "                    basename.endswith(ext)\n")]),
    Mutant("directories_checked", "existing directories are also required to have an extension",
           [Edit(TYPES, "            if self.allowed_extensions is not None and not os.path.isdir(rv):\n",
                 "            if self.allowed_extensions is not None:\n")]),
    Mutant("no_config_validation", "extensions without a leading dot are accepted",
           [Edit(TYPES, '''                if not isinstance(ext, str) or not ext.startswith(".") or ext == ".":''',
                 '''                if not isinstance(ext, str):''')]),
    Mutant("empty_list_allowed", "an empty extension list silently rejects everything",
           [Edit(TYPES, '''            if not normalized:
                raise ValueError("'allowed_extensions' must not be empty.")
''', "")]),
    Mutant("only_existing_files", "the check is skipped for paths that do not exist",
           [Edit(TYPES, "            if self.allowed_extensions is not None and not os.path.isdir(rv):\n",
                 "            if self.allowed_extensions is not None and os.path.isfile(rv):\n")]),
    Mutant("message_lists_nothing", "error message omits the allowed extensions",
           [Edit(TYPES, '''                            extensions=", ".join(self.allowed_extensions),''',
                 '''                            extensions="see docs",''')]),
]

FEATURE_TESTS = '''"""Feature tests: click.Path(allowed_extensions=...)."""

import os
import pathlib

import pytest

import click
from click.testing import CliRunner


def _cli(**path_kwargs):
    @click.command()
    @click.argument("target", type=click.Path(**path_kwargs))
    def cli(target):
        click.echo(f"got {os.fsdecode(target)}")

    return cli


def test_allowed_extension_accepted():
    """Covers: R1, R2"""
    result = CliRunner().invoke(_cli(allowed_extensions=[".csv", ".tsv"]), ["data.tsv"])
    assert result.exit_code == 0, result.output
    assert result.output == "got data.tsv\\n"


def test_disallowed_extension_rejected():
    """Covers: R3"""
    result = CliRunner().invoke(_cli(allowed_extensions=[".csv", ".tsv"]), ["data.txt"])
    assert result.exit_code == 2
    assert "Path 'data.txt' does not have an allowed extension (.csv, .tsv)." in result.output


def test_name_follows_path_kind():
    """Covers: R3"""
    result = CliRunner().invoke(
        _cli(allowed_extensions=".json", dir_okay=False), ["conf.yaml"]
    )
    assert result.exit_code == 2
    assert "File 'conf.yaml' does not have an allowed extension (.json)." in result.output


def test_case_insensitive_match():
    """Covers: R2"""
    t = click.Path(allowed_extensions=[".CSV"])
    assert t.allowed_extensions == (".csv",)
    assert t.convert("REPORT.Csv", None, None) == "REPORT.Csv"


def test_multi_part_extension():
    """Covers: R2"""
    t = click.Path(allowed_extensions=[".tar.gz"])
    assert t.convert("backup.tar.gz", None, None) == "backup.tar.gz"
    with pytest.raises(click.BadParameter):
        t.convert("backup.gz", None, None)


def test_bare_extension_name_rejected():
    """Covers: R2"""
    t = click.Path(allowed_extensions=[".env"])
    with pytest.raises(click.BadParameter):
        t.convert(".env", None, None)
    assert t.convert("prod.env", None, None) == "prod.env"


def test_checked_for_missing_and_existing_files(tmp_path):
    """Covers: R4"""
    existing = tmp_path / "notes.md"
    existing.write_text("x")
    t = click.Path(allowed_extensions=[".txt"])
    with pytest.raises(click.BadParameter):
        t.convert(str(existing), None, None)
    with pytest.raises(click.BadParameter):
        t.convert(str(tmp_path / "missing.md"), None, None)
    t_exists = click.Path(exists=True, allowed_extensions=[".md"])
    assert t_exists.convert(str(existing), None, None) == str(existing)


def test_directories_skip_extension_check(tmp_path):
    """Covers: R5"""
    t = click.Path(allowed_extensions=[".csv"])
    assert t.convert(str(tmp_path), None, None) == str(tmp_path)


def test_dash_skips_extension_check():
    """Covers: R5"""
    result = CliRunner().invoke(_cli(allowed_extensions=[".csv"], allow_dash=True), ["-"])
    assert result.exit_code == 0, result.output
    assert result.output == "got -\\n"


def test_path_type_and_pathlike_input():
    """Covers: R2"""
    t = click.Path(allowed_extensions=[".py"], path_type=pathlib.Path)
    assert t.convert(pathlib.Path("a/b/mod.py"), None, None) == pathlib.Path("a/b/mod.py")
    with pytest.raises(click.BadParameter):
        t.convert(pathlib.Path("a/b/mod.pyc"), None, None)


@pytest.mark.parametrize("bad", [["csv"], [], ["."], [".csv", 3]])
def test_invalid_configuration(bad):
    """Covers: R6"""
    with pytest.raises(ValueError):
        click.Path(allowed_extensions=bad)


def test_default_is_none():
    """Covers: R1, R7"""
    t = click.Path()
    assert t.allowed_extensions is None
    assert t.convert("anything.weird", None, None) == "anything.weird"
'''

REGRESSION_TESTS = '''"""Regression tests: Path without allowed_extensions behaves as before."""

import click
from click.testing import CliRunner


def test_path_without_extensions_unchanged(tmp_path):
    t = click.Path(exists=True, dir_okay=False)
    f = tmp_path / "x.bin"
    f.write_bytes(b"1")
    assert t.convert(str(f), None, None) == str(f)


def test_missing_file_message_unchanged():
    @click.command()
    @click.argument("p", type=click.Path(exists=True))
    def cli(p):
        pass

    result = CliRunner().invoke(cli, ["does-not-exist.txt"])
    assert result.exit_code == 2
    assert "Path 'does-not-exist.txt' does not exist." in result.output
'''

FEATURE = FeatureSpec(
    slug="path-allowed-extensions",
    title="File extension allow-list for click.Path",
    kind="new_parameter",
    difficulty="easy",
    summary=(
        "Commands that read or write specific file formats (CSV exports, "
        "JSON configs, tarballs) currently have to validate extensions in "
        "their own callbacks. `click.Path` should accept an allow-list of "
        "file extensions and reject other file names with a clear usage "
        "error."
    ),
    interface='''```python
click.Path(..., executable=False, allowed_extensions=None)
```
`allowed_extensions` is `None`, a single extension string, or a sequence of extension strings such as
`[".csv", ".tsv"]` or `[".tar.gz"]`. The normalised tuple is exposed as `path_type.allowed_extensions`
(`None` when unset).''',
    requirements=[
        Requirement("R1", "`click.Path` accepts a new keyword argument `allowed_extensions` (default `None`). The normalised value is available as the `allowed_extensions` attribute: `None`, or a tuple of lower-cased extensions in the order given. A single string counts as one extension."),
        Requirement("R2", "A value is accepted when its final path component ends with one of the extensions, compared case-insensitively. Multi-part extensions such as `.tar.gz` work. A file name that consists only of the extension (e.g. `.env` for `[\".env\"]`) does not count as having that extension. `pathlib.Path` and other path-like inputs are supported, and `path_type` conversion still applies."),
        Requirement("R3", "Other values fail with the parameter error `<Kind> '<value>' does not have an allowed extension (<ext1>, <ext2>, ...).` where `<Kind>` is the type's existing name in title case (`Path`, `File` or `Directory`) and the extensions are listed in normalised form, joined by `, `."),
        Requirement("R4", "The check applies whether or not the path exists and regardless of the `exists` flag."),
        Requirement("R5", "Paths that are existing directories, and `-` when `allow_dash=True`, are not subject to the extension check."),
        Requirement("R6", "Invalid configuration raises `ValueError` at construction: an empty sequence, a non-string entry, or an entry that does not start with `.` or is just `.`."),
        Requirement("R7", "With `allowed_extensions=None` all existing behaviour, messages and `to_info_dict()` output are unchanged."),
    ],
    out_of_scope=[
        "Content sniffing / MIME detection is not required.",
        "Shell completion filtering by extension is not required.",
    ],
    anchors=[Edit(TYPES, a, "") for a in (SIG_ANCHOR, ATTR_ANCHOR, CONVERT_ANCHOR)],
    absent_markers=[Edit(TYPES, "allowed_extensions", "")],
    solution=SOLUTION,
    alt_solution=ALT_SOLUTION,
    mutants=MUTANTS,
    feature_tests=FEATURE_TESTS,
    regression_tests=REGRESSION_TESTS,
)
