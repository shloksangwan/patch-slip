"""Compatibility checks for the public CLI help layout in Click issue 1831."""
import unittest

import click
from click.testing import CliRunner


@click.command()
@click.option("--format", help="Select the output format for the report.")
@click.option("--quiet", is_flag=True, help="Suppress progress.")
def report(format, quiet):
    pass


def help_lines(width):
    result = CliRunner().invoke(report, ["--help"], terminal_width=width)
    if result.exit_code:
        raise AssertionError(result.exception)
    return result.output.splitlines()


class HelpLayout(unittest.TestCase):
    def test_wrapped_description_keeps_next_option_adjacent(self):
        lines = help_lines(43)
        start = next(i for i, line in enumerate(lines) if "--format" in line)
        end = next(i for i, line in enumerate(lines) if "--quiet" in line)
        self.assertGreater(end - start, 1, "description must wrap to exercise this case")
        self.assertNotIn("", lines[start:end], "extra blank row between options")

    def test_wide_help_retains_option_order(self):
        lines = help_lines(90)
        start = next(i for i, line in enumerate(lines) if "--format" in line)
        self.assertIn("--quiet", lines[start + 1])
        self.assertIn("the report.", lines[start])

    def test_description_is_complete(self):
        text = " ".join(" ".join(help_lines(43)).split())
        self.assertIn("Select the output format for the report.", text)
        self.assertIn("Suppress progress.", text)

    def test_section_separator_is_preserved(self):
        lines = help_lines(43)
        self.assertEqual(lines[lines.index("Options:") - 1], "")
