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


CAL = "ComponentInfo{com.android.calendar/com.android.calendar.AllInOneActivity}"
GCAL = "ComponentInfo{com.google.android.calendar/com.android.calendar.AllInOneActivity}"
APPFILTER = f"""<resources>
    <item component="{CAL}" drawable="ios18_calendar" />
    <item component="{GCAL}" drawable="ios18_google_calendar" />
</resources>
"""


class DynamicCalendarTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.validator = load_script("validate_drawables")
        cls.icontool = load_script("icontool")

    def test_generator_tags_only_calendars_with_day_art(self) -> None:
        generated = self.icontool._with_dynamic_entries(APPFILTER)
        self.assertIn(f'<calendar component="{CAL}" prefix="ios18_calendar_" />', generated)
        # Google Calendar keeps its own static art; Apple day art is not Google's icon.
        self.assertNotIn(f'<calendar component="{GCAL}"', generated)
        self.assertIn(f'<item component="{CAL}" drawable="ios18_calendar" />', generated)
        self.assertEqual(self.icontool._with_dynamic_entries(generated), generated)
        self.assertTrue(generated.rstrip().endswith("</resources>"))

    def _fixture(self, tmp: Path, appfilter: str, days: range, picker: str = "") -> tuple[Path, Path, Path, Path]:
        hdpi = tmp / "drawable-xxxhdpi"
        vec = tmp / "drawable"
        hdpi.mkdir()
        vec.mkdir()
        for name in ["ios18_calendar", *(f"ios18_calendar_{day}" for day in days)]:
            (hdpi / f"{name}.webp").write_bytes(b"RIFF")
        af = tmp / "appfilter.xml"
        af.write_text(appfilter, encoding="utf-8")
        dw = tmp / "drawable.xml"
        dw.write_text(f'<resources><item drawable="ios18_calendar" />{picker}</resources>', encoding="utf-8")
        return af, dw, hdpi, vec

    def test_validator_accepts_generated_tags_and_rejects_each_break(self) -> None:
        tag = f'    <calendar component="{CAL}" prefix="ios18_calendar_" />\n'
        good = APPFILTER.replace("</resources>", tag + "</resources>")
        orphan = good.replace(f'    <item component="{CAL}" drawable="ios18_calendar" />\n', "")
        cases = {
            "good": (good, range(1, 32), "", 0),
            "day 31 missing": (good, range(1, 31), "", 1),
            "no static item": (orphan, range(1, 32), "", 1),
            "day art in picker": (good, range(1, 32), '<item drawable="ios18_calendar_5" />', 1),
        }
        for label, (appfilter, days, picker, expected) in cases.items():
            with self.subTest(label), tempfile.TemporaryDirectory() as raw:
                errors, count = self.validator.check_dynamic_icons(*self._fixture(Path(raw), appfilter, days, picker))
                self.assertEqual(len(errors), expected, errors)
                self.assertEqual(count, 1)


if __name__ == "__main__":
    unittest.main()
