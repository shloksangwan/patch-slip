"""Click's test_bool_flag_with_type adapted to unittest. See LICENSE-Click.txt."""
import unittest
import click
from click.testing import CliRunner


class Contract(unittest.TestCase):
    def test_bool_flag_with_type(self):
        @click.command()
        @click.option("--shout/--no-shout", default=False, type=bool)
        def cmd(shout):
            pass
        self.assertIsNone(CliRunner().invoke(cmd).exception)
