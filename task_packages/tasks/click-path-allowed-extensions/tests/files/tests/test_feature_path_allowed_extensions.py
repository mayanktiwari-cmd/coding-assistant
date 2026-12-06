"""Feature tests: click.Path(allowed_extensions=...)."""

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
    assert result.output == "got data.tsv\n"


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
    assert result.output == "got -\n"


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
