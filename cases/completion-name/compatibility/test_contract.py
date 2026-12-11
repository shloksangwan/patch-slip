"""Existing completion-script behaviour, adapted from Click's test_shell_completion.py. See LICENSE-Click.txt."""
import unittest

import click
from click.shell_completion import BashComplete


class Contract(unittest.TestCase):
    def test_source_contains_function_name(self):
        comp = BashComplete(click.Command("cli"), {}, "my-tool", "_MY_TOOL_COMPLETE")
        variables = comp.source_vars()
        self.assertEqual(variables["complete_func"], "_my_tool_completion")
        self.assertEqual(variables["complete_var"], "_MY_TOOL_COMPLETE")

    def test_punctuation_removed(self):
        comp = BashComplete(click.Command("cli"), {}, "a.b+c", "_X")
        self.assertEqual(comp.func_name, "_abc_completion")
