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



def load_icontool():
    spec = importlib.util.spec_from_file_location("icontool_under_test", REPO_ROOT / "scripts" / "icontool.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load scripts/icontool.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class KeywordComponentTest(unittest.TestCase):
    APPFILTER = (
        "<resources>\n"
        '    <item component=":PHONE" drawable="ios18_phone" />\n'
        '    <item component=":CALENDAR" drawable="ios18_calendar" />\n'
        '    <item component="ComponentInfo{com.android.dialer/com.android.dialer.DialtactsActivity}" drawable="ios18_phone" />\n'
        "</resources>\n"
    )

    @classmethod
    def setUpClass(cls) -> None:
        cls.validator = load_validator()
        cls.icontool = load_icontool()

    def errors_for(self, component: str) -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "appfilter.xml"
            path.write_text(
                f'<resources>\n    <item component="{component}" drawable="ios18_phone" />\n</resources>\n',
                encoding="utf-8",
            )
            errors: list[str] = []
            self.validator._validate_appfilter(path, {"ios18_phone"}, errors)
        return [error for error in errors if "keyword" in error]

    def test_known_keywords_pass_and_unknown_ones_fail(self) -> None:
        for keyword in sorted(self.validator.NOVA_KEYWORD_COMPONENTS):
            with self.subTest(keyword=keyword):
                self.assertEqual(self.errors_for(keyword), [])
        errors = self.errors_for(":DIALER")
        self.assertEqual(len(errors), 1)
        self.assertIn(":DIALER", errors[0])

    def test_keywords_stay_out_of_counts_calendar_tags_and_the_themed_map(self) -> None:
        by_component, by_package = self.icontool._af_component_index(self.APPFILTER)
        self.assertEqual(list(by_component), ["ComponentInfo{com.android.dialer/com.android.dialer.DialtactsActivity}"])
        self.assertEqual(list(by_package), ["com.android.dialer"])
        self.assertNotIn(":CALENDAR", self.icontool._calendar_prefixes(self.APPFILTER))
        entries = self.icontool._grayscale_icon_map_entries(self.APPFILTER, mono_names={"ios18_phone_mono"})
        self.assertEqual(entries, [("com.android.dialer", "ios18_phone_mono")])

    def test_shipped_appfilter_maps_every_keyword(self) -> None:
        text = (REPO_ROOT / "app/src/main/res/xml/appfilter.xml").read_text(encoding="utf-8")
        for keyword in sorted(self.validator.NOVA_KEYWORD_COMPONENTS):
            with self.subTest(keyword=keyword):
                self.assertIn(f'<item component="{keyword}" drawable="ios18_', text)
        spec = importlib.util.spec_from_file_location("gen_gallery_under_test", REPO_ROOT / "scripts" / "gen_gallery.py")
        gallery = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gallery)
        # The gallery and `icontool.py stats` publish the same mapping count, without keywords.
        self.assertEqual(sum(gallery._parse_component_counts().values()), len(self.icontool._af_component_index(text)[0]))

class FallbackTagTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.validator = load_validator()

    def errors_for(self, tags: str) -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "appfilter.xml"
            path.write_text(f"<resources>\n{tags}\n</resources>\n", encoding="utf-8")
            errors: list[str] = []
            self.validator._validate_appfilter(path, {"iconback_tile", "iconmask_squircle"}, errors)
        return [error for error in errors if "<icon" in error or "<scale" in error or "scale>" in error]

    def test_shipped_tags_pass(self) -> None:
        errors = self.errors_for(
            '<iconback img1="iconback_tile" />\n'
            '<iconmask img1="iconmask_squircle" />\n'
            '<scale factor="0.75" />'
        )

        self.assertEqual(errors, [])

    def test_missing_image_fails(self) -> None:
        errors = self.errors_for('<iconback img1="iconback_tile" img2="iconback_gone" />')

        self.assertEqual(len(errors), 1)
        self.assertIn("iconback_gone", errors[0])

    def test_tag_without_an_image_fails(self) -> None:
        self.assertEqual(len(self.errors_for("<iconupon />")), 1)

    def test_scale_out_of_range_fails(self) -> None:
        for factor in ("0", "1.5", "big"):
            with self.subTest(factor=factor):
                self.assertEqual(len(self.errors_for(f'<scale factor="{factor}" />')), 1)

    def test_second_scale_fails(self) -> None:
        errors = self.errors_for('<scale factor="0.75" />\n<scale factor="0.8" />')

        self.assertEqual(len(errors), 1)


if __name__ == "__main__":
    unittest.main()
