from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def load_icontool():
    spec = importlib.util.spec_from_file_location(
        "icontool_categories_under_test",
        REPO_ROOT / "scripts" / "icontool.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load scripts/icontool.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


BEFORE = """<resources>
    <category title="iOS 18" />
    <item drawable="ios18_safari" />

    <category title="Glyph" />
    <item drawable="glyph_ios18_safari" />
</resources>
"""

AFTER = """<resources>
    <category title="iOS 18" />
    <item drawable="ios18_safari" />

    <category title="iOS 27" />
    <item drawable="ios27_safari" />
    <item drawable="ios27_notes" />

    <category title="Glyph" />
    <item drawable="glyph_ios18_safari" />
</resources>
"""


class DrawableCategoryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.icontool = load_icontool()

    def test_new_category_goes_in_era_order_and_keeps_the_layout(self) -> None:
        content = self.icontool._dw_insert(BEFORE, "ios27_safari")
        content = self.icontool._dw_insert(content, "ios27_notes")

        self.assertEqual(content, AFTER)

    def test_shipped_drawable_xml_keeps_its_layout(self) -> None:
        for path in (
            REPO_ROOT / "app" / "src" / "main" / "res" / "xml" / "drawable.xml",
            REPO_ROOT / "app" / "src" / "main" / "assets" / "drawable.xml",
        ):
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                with self.subTest(file=path.parent.name, line=number):
                    self.assertEqual(line, line.rstrip(), "trailing whitespace")
                    if line.lstrip().startswith(("<category", "<item")):
                        self.assertTrue(line.startswith("    <"), f"not indented: {line!r}")


if __name__ == "__main__":
    unittest.main()
