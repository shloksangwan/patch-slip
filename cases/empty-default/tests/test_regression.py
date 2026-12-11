"""Help output for an empty-string default, Click issue 2500. See LICENSE-Click.txt."""
import unittest

import click
from click.testing import CliRunner


class EmptyDefault(unittest.TestCase):
    def help_text(self, **kwargs):
        opt = click.Option(["--sep"], show_default=True, **kwargs)
        return opt.get_help_record(click.Context(click.Command("cli")))[1]

    def test_empty_string_default_is_visible(self):
        self.assertIn('[default: ""]', self.help_text(default=""))

    def test_empty_default_in_full_help(self):
        @click.command()
        @click.option("--sep", default="", show_default=True, help="Separator.")
        def cli(sep):
            pass
        out = CliRunner().invoke(cli, ["--help"]).output
        self.assertIn('[default: ""]', out)

    def test_value_still_passes_through(self):
        @click.command()
        @click.option("--sep", default="", show_default=True)
        def cli(sep):
            click.echo(repr(sep))
        self.assertEqual(CliRunner().invoke(cli).output.strip(), "''")
