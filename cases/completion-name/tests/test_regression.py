"""Shell completion function names, Click issue 2581. See LICENSE-Click.txt."""
import unittest

import click
from click.shell_completion import BashComplete, ZshComplete


class CompletionName(unittest.TestCase):
    def func_name(self, prog, cls=BashComplete):
        return cls(click.Command("cli"), {}, prog, "_X_COMPLETE").func_name

    def test_non_ascii_prog_name_gives_ascii_function(self):
        name = self.func_name("café-tool")
        self.assertTrue(name.isascii(), f"shell function name is not ASCII: {name!r}")
        self.assertEqual(name, "_caf_tool_completion")

    def test_zsh_uses_same_safe_name(self):
        self.assertTrue(self.func_name("naïve", ZshComplete).isascii())

    def test_ascii_names_unchanged(self):
        self.assertEqual(self.func_name("my-tool"), "_my_tool_completion")
