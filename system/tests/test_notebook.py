import os
import unittest
from datetime import UTC, datetime
from unittest.mock import patch

from system.scripts import notebook


class NotebookTest(unittest.TestCase):
    def test_origin_formats(self):
        with patch.object(notebook.subprocess, "run") as run:
            run.return_value.returncode = 0
            for prefix in (
                "git@github.com:",
                "ssh://git@github.com/",
                "https://github.com/",
            ):
                for suffix in (".git", "", "/"):
                    run.return_value.stdout = f"{prefix}example/my.notes{suffix}\n"
                    self.assertEqual(
                        notebook.github_url(), "https://github.com/example/my.notes"
                    )
            for url in (
                "https://user:password@github.com/example/repo",
                "https://github.com.invalid/example/repo",
                "/tmp/local",
            ):
                run.return_value.stdout = url
                with self.assertRaises(SystemExit):
                    notebook.github_url()

    def test_clock(self):
        winter = datetime(2025, 1, 1, tzinfo=UTC)
        summer = datetime(2025, 7, 1, tzinfo=UTC)
        with patch.dict(os.environ, BUDDY_TIMEZONE=""):
            self.assertEqual(
                notebook.notebook_time(winter).isoformat(),
                winter.astimezone().isoformat(),
            )
        with patch.dict(os.environ, BUDDY_TIMEZONE="America/New_York"):
            self.assertEqual(
                notebook.notebook_time(winter).isoformat(), "2024-12-31T19:00:00-05:00"
            )
            self.assertEqual(
                notebook.notebook_time(summer).isoformat(), "2025-06-30T20:00:00-04:00"
            )
        with (
            patch.dict(os.environ, BUDDY_TIMEZONE="Invalid/Zone"),
            self.assertRaisesRegex(SystemExit, "BUDDY_TIMEZONE"),
        ):
            notebook.notebook_time()
