"""Click's pinned test_formatting_usage_multiline_option_padding, adapted to unittest.
The original test was introduced in the case's base commit. See LICENSE-Click.txt.
"""
import unittest
import click
from click.testing import CliRunner


class Contract(unittest.TestCase):
    def test_formatting_usage_multiline_option_padding(self):
        @click.command('foo')
        @click.option('--bar', help='This help message will be padded if it wraps.')
        def cli():
            pass

        result = CliRunner().invoke(cli, '--help', terminal_width=45)
        self.assertIsNone(result.exception)
        self.assertEqual(result.output.splitlines(), [
            'Usage: foo [OPTIONS]', '',
            'Options:',
            '  --bar TEXT  This help message will be',
            '              padded if it wraps.', '',
            '  --help      Show this message and exit.'
        ])
