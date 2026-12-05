"""Click's test_path_type adapted to unittest. See LICENSE-Click.txt."""
import unittest
from pathlib import Path
import click
from click.testing import CliRunner


class Contract(unittest.TestCase):
    def test_path_type(self):
        for kind in (str, Path):
            with self.subTest(kind=kind):
                command = click.Command("cli", params=[click.Argument(["p"], type=click.Path(path_type=kind))],
                                        callback=lambda p: p)
                result = CliRunner().invoke(command, ["a/b/c.txt"], standalone_mode=False)
                self.assertIsNone(result.exception)
                self.assertEqual(result.return_value, kind("a/b/c.txt"))
