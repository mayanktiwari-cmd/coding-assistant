"""Regression tests: Path without allowed_extensions behaves as before."""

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
