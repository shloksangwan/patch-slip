"""Existing show_default behaviour from Click's test_options.py, adapted to unittest. See LICENSE-Click.txt."""
import unittest

import click


def help_text(**kwargs):
    opt = click.Option(["--limit"], **kwargs)
    return opt.get_help_record(click.Context(click.Command("cli")))[1]


class Contract(unittest.TestCase):
    def test_show_default_string(self):
        self.assertIn("[default: (unlimited)]", help_text(show_default="unlimited"))

    def test_do_not_show_no_default(self):
        self.assertNotIn("[default: None]", help_text(show_default=True))

    def test_regular_default_shown(self):
        self.assertIn("[default: 5]", help_text(default=5, show_default=True))

    def test_false_bool_flag_shows_nothing(self):
        opt = click.Option(["--cache"], is_flag=True, show_default=True, default=False)
        record = opt.get_help_record(click.Context(click.Command("cli")))[1]
        self.assertNotIn("default", record)
