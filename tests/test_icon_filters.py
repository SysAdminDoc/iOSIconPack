from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def load_validator():
    spec = importlib.util.spec_from_file_location(
        "validate_drawables_under_test",
        REPO_ROOT / "scripts" / "validate_drawables.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load scripts/validate_drawables.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ICON_PACK = """<?xml version="1.0" encoding="utf-8"?>
<resources>
    <string-array name="icon_filters">
        <item>social</item>
        <item>games</item>
    </string-array>
    <string-array name="social">
        <item>ios18_discord</item>
    </string-array>
    <string-array name="games">
    </string-array>
</resources>
"""


class IconFilterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.validator = load_validator()

    def check(self, text: str) -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "icon_pack.xml"
            path.write_text(text, encoding="utf-8")
            return self.validator.check_icon_filters(path, {"ios18_discord"})

    def test_empty_filter_fails(self) -> None:
        errors = self.check(ICON_PACK)

        self.assertEqual(len(errors), 1)
        self.assertIn("EMPTY FILTER", errors[0])
        self.assertIn("'games'", errors[0])

    def test_shipped_icon_pack_filters_are_all_filled(self) -> None:
        self.assertEqual(self.validator.check_icon_filters(), [])


if __name__ == "__main__":
    unittest.main()
