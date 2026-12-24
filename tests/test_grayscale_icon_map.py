from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def load_script(name: str):
    spec = importlib.util.spec_from_file_location(f"{name}_under_test", REPO_ROOT / "scripts" / f"{name}.py")
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load scripts/{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


APPFILTER = """<resources>
    <item component="ComponentInfo{com.android.chrome/com.google.android.apps.chrome.Main}" drawable="ios18_chrome" />
    <item component="ComponentInfo{com.android.chrome/org.chromium.chrome.browser.Launcher}" drawable="ios18_chrome" />
    <item component="ComponentInfo{com.android.chrome/com.example.Other}" drawable="ios18_safari" />
    <item component="ComponentInfo{com.example.ph/com.example.ph.Main}" drawable="ph_example" />
</resources>
"""


class GrayscaleIconMapTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.validator = load_script("validate_drawables")
        cls.icontool = load_script("icontool")

    def _fixture(self, tmp: Path, map_body: str) -> tuple[Path, Path, Path]:
        vec = tmp / "drawable"
        vec.mkdir()
        (vec / "ios18_chrome_mono.xml").write_text("<vector />", encoding="utf-8")
        appfilter = tmp / "appfilter.xml"
        appfilter.write_text(APPFILTER, encoding="utf-8")
        grayscale = tmp / "grayscale_icon_map.xml"
        grayscale.write_text(f"<icons>\n{map_body}\n</icons>\n", encoding="utf-8")
        return grayscale, appfilter, vec

    def test_generated_map_passes_and_each_broken_rule_fails(self) -> None:
        entries = self.icontool._grayscale_icon_map_entries(
            APPFILTER, mono_names={"ios18_chrome_mono", "ios18_safari_mono"}
        )
        # Most components win, and the ph_ placeholder (no mono layer) is left out.
        self.assertEqual(entries, [("com.android.chrome", "ios18_chrome_mono")])
        generated = self.icontool._grayscale_icon_map_xml(entries)
        self.assertIn('<icon package="com.android.chrome" drawable="@drawable/ios18_chrome_mono" />', generated)

        cases = {
            "good": ('<icon package="com.android.chrome" drawable="@drawable/ios18_chrome_mono" />', 0),
            "missing mono": ('<icon package="com.android.chrome" drawable="@drawable/ios18_maps_mono" />', 1),
            "not in appfilter": ('<icon package="org.unmapped" drawable="@drawable/ios18_chrome_mono" />', 1),
            "plain name": ('<icon package="com.android.chrome" drawable="ios18_chrome_mono" />', 1),
        }
        for label, (body, expected_errors) in cases.items():
            with self.subTest(case=label), tempfile.TemporaryDirectory() as tmp:
                errors, count = self.validator.check_grayscale_icon_map(*self._fixture(Path(tmp), body))
                self.assertEqual(count, 1)
                self.assertEqual(len(errors), expected_errors, errors)

    def test_shipped_map_matches_appfilter(self) -> None:
        errors, count = self.validator.check_grayscale_icon_map()
        self.assertEqual(errors, [])
        appfilter = self.icontool._read(self.icontool.APPFILTER_RES)
        expected = self.icontool._grayscale_icon_map_xml(self.icontool._grayscale_icon_map_entries(appfilter))
        self.assertEqual(self.icontool._read(self.icontool.GRAYSCALE_ICON_MAP_XML), expected)
        self.assertGreater(count, 400)


if __name__ == "__main__":
    unittest.main()
