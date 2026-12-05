"""Option metadata and input semantics for Click issue 1925."""
import unittest

import click
from click.testing import CliRunner


class BooleanOption(unittest.TestCase):
    def test_option_with_boolean_value_is_not_a_switch(self):
        for kwargs in ({"type": bool}, {"default": True}, {"default": False}):
            with self.subTest(kwargs=kwargs):
                param = click.Option(["--notify"], **kwargs)
                self.assertFalse(param.is_flag)
                self.assertFalse(param.is_bool_flag, "a value-taking option is marked as a boolean switch")

    def test_real_boolean_flags_remain_switches(self):
        for option in (click.Option(["--quiet"], is_flag=True), click.Option(["--color/--no-color"])):
            self.assertTrue(option.is_bool_flag)

    def test_integer_flag_infers_int_from_flag_value(self):
        param = click.Option(["--level"], flag_value=8)
        self.assertIs(param.type, click.INT)
        self.assertFalse(param.is_bool_flag)

    def test_explicit_false_value_reaches_command(self):
        @click.command()
        @click.option("--notify", type=bool)
        def record(notify):
            click.echo(str(notify))
        result = CliRunner().invoke(record, ["--notify", "false"])
        self.assertEqual((result.exit_code, result.output.strip()), (0, "False"))
