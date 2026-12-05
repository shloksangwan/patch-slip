"""Permission diagnostics for Click PR 2236, independent of host file mode."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import click


class PathDiagnostic(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.filename = str(Path(scratch.name) / "report.txt")
        Path(self.filename).write_text("quarterly report")

    def message(self, permission, **options):
        parameter = click.Path(**options)
        with patch("os.access", side_effect=lambda path, mode: mode != permission):
            with self.assertRaises(click.BadParameter) as caught:
                parameter.convert(self.filename, None, None)
        return str(caught.exception)

    def test_read_denial_explains_read_access(self):
        message = self.message(os.R_OK, readable=True)
        self.assertIn("is not readable", message)
        self.assertIn("report.txt", message)

    def test_execute_denial_explains_execute_access(self):
        self.assertIn("is not executable", self.message(os.X_OK, executable=True))

    def test_write_denial_explains_write_access(self):
        self.assertIn("is not writable", self.message(os.W_OK, writable=True))

    def test_existing_readable_file_converts(self):
        self.assertEqual(click.Path(exists=True).convert(self.filename, None, None), self.filename)
