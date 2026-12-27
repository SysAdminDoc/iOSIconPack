from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parents[1]


def load_icontool():
    spec = importlib.util.spec_from_file_location(
        "icontool_about_credits_under_test",
        REPO_ROOT / "scripts" / "icontool.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load scripts/icontool.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Like the about_setup.xml that shipped through v1.2.7: no credits_buttons, empty photos.
MISMATCHED = """<?xml version="1.0" encoding="utf-8"?>
<resources>
    <string-array name="credits_photos"></string-array>
    <string-array name="credits_titles"><item>SysAdminDoc</item><item>Blueprint Dashboard</item></string-array>
    <string-array name="credits_descriptions"><item>Creator</item><item>Dashboard</item></string-array>
    <string-array name="credits_links"><item>https://github.com/SysAdminDoc</item><item>https://github.com/jahirfiquitiva/Blueprint</item></string-array>
</resources>
"""


class AboutCreditsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        icontool = load_icontool()
        cls.audits = sys.modules[icontool._about_credits_errors.__module__]

    def test_shipped_credits_line_up(self) -> None:
        self.assertEqual(self.audits._about_credits_errors(), [])

    def test_mismatched_arrays_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            about = Path(tmp) / "about_setup.xml"
            about.write_text(MISMATCHED, encoding="utf-8")
            with mock.patch.object(self.audits, "ABOUT_SETUP_XML", about):
                errors = self.audits._about_credits_errors()
        self.assertEqual(len(errors), 1)
        self.assertIn("'credits_buttons': 0", errors[0])


if __name__ == "__main__":
    unittest.main()
