from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def load_validator():
    spec = importlib.util.spec_from_file_location(
        "validate_appfilter_under_test",
        REPO_ROOT / "scripts" / "validate_appfilter.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load scripts/validate_appfilter.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class DuplicateComponentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.validator = load_validator()

    def errors_for(self, items: list[tuple[str, str]]) -> list[str]:
        body = "\n".join(
            f'    <item component="ComponentInfo{{{component}}}" drawable="{drawable}" />'
            for component, drawable in items
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "appfilter.xml"
            path.write_text(f"<resources>\n{body}\n</resources>\n", encoding="utf-8")
            errors: list[str] = []
            self.validator._validate_appfilter(path, {"ios18_notes", "ios18_mail"}, errors)
        return [error for error in errors if "duplicate component" in error]

    def test_repeat_with_the_same_drawable_fails(self) -> None:
        errors = self.errors_for([
            ("md.obsidian/md.obsidian.MainActivity", "ios18_notes"),
            ("com.fsck.k9/com.fsck.k9.activity.MessageList", "ios18_mail"),
            ("md.obsidian/md.obsidian.MainActivity", "ios18_notes"),
        ])

        self.assertEqual(len(errors), 1)
        self.assertIn("md.obsidian/md.obsidian.MainActivity", errors[0])

    def test_unique_components_pass(self) -> None:
        errors = self.errors_for([
            ("md.obsidian/md.obsidian.MainActivity", "ios18_notes"),
            ("com.fsck.k9/com.fsck.k9.activity.MessageList", "ios18_mail"),
        ])

        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
