from __future__ import annotations

import colorsys
import importlib.util
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image


REPO_ROOT = Path(__file__).resolve().parents[1]
PNG_DIR = REPO_ROOT / "app" / "src" / "main" / "res" / "drawable-xxxhdpi"
ERA_PREFIXES = ("ios14", "ios15", "ios16", "ios17", "ios18", "ios26_lg")


def load_fetch_icons():
    spec = importlib.util.spec_from_file_location("fetch_icons_under_test", REPO_ROOT / "fetch_icons.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load fetch_icons.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def mean_saturation(img: Image.Image) -> float:
    data = img.convert("RGBA").resize((48, 48)).tobytes()
    total = 0.0
    count = 0
    for i in range(0, len(data), 4):
        r, g, b, a = data[i:i + 4]
        if a < 128:
            continue
        total += colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)[1]
        count += 1
    return total / max(1, count)


def lookup_payload(bundle_id: str, art: str = "https://is1-ssl.mzstatic.com/x/512x512bb.jpg") -> dict:
    return {"resultCount": 1, "results": [{"bundleId": bundle_id, "artworkUrl512": art}]}


class SourceLookupTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fetch = load_fetch_icons()

    def test_bundle_lookup_returns_the_requested_app(self) -> None:
        with mock.patch.object(self.fetch, "_fetch_json", return_value=lookup_payload("com.google.Gmail")):
            url = self.fetch._icon_by_bundle("com.google.Gmail")
        self.assertEqual(url, "https://is1-ssl.mzstatic.com/x/1024x1024bb.jpg")

    def test_bundle_lookup_rejects_a_different_app(self) -> None:
        # The old search picked Apple Mail for "Gmail Google".
        with mock.patch.object(self.fetch, "_fetch_json", return_value=lookup_payload("com.apple.mobilemail")):
            self.assertIsNone(self.fetch._icon_by_bundle("com.google.Gmail"))

    def test_bundle_lookup_handles_no_result(self) -> None:
        for payload in ({"resultCount": 0, "results": []}, None):
            with mock.patch.object(self.fetch, "_fetch_json", return_value=payload):
                self.assertIsNone(self.fetch._icon_by_bundle("com.google.Gmail"))

    def test_third_party_sources_never_point_at_apple_apps(self) -> None:
        for name, bundle_id in self.fetch.ERA_APP_VARIANTS.items():
            with self.subTest(name=name):
                self.assertRegex(bundle_id, r"^[A-Za-z0-9.\-]+$")
                self.assertFalse(bundle_id.lower().startswith("com.apple."), bundle_id)

    def test_settings_is_not_sourced_from_the_app_store(self) -> None:
        self.assertNotIn("settings", self.fetch.APPLE_APP_IDS)
        self.assertNotIn("settings", self.fetch.ERA_APP_VARIANTS)
        self.assertIn("settings", self.fetch.GENERATED_ICONS)

    def test_raw_is_refetched_when_its_source_changes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "gmail_1024.png"
            raw.write_bytes(b"old")
            cache: dict[str, str] = {}
            self.assertFalse(self.fetch._raw_is_current(raw, "https://a/gmail.png", cache))
            self.fetch._remember_source(raw, "https://a/gmail.png", cache)
            self.assertTrue(self.fetch._raw_is_current(raw, "https://a/gmail.png", cache))
            self.assertFalse(self.fetch._raw_is_current(raw, "https://a/mail.png", cache))
            raw.unlink()
            self.assertFalse(self.fetch._raw_is_current(raw, "https://a/gmail.png", cache))


class SettingsArtTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fetch = load_fetch_icons()

    def test_generated_settings_art_is_an_opaque_gray_gear(self) -> None:
        size = 512
        img = self.fetch._render_settings_art(size)
        self.assertEqual(img.size, (size, size))
        self.assertEqual(img.getchannel("A").getextrema(), (255, 255))
        self.assertLess(mean_saturation(img), 0.08)

        # Walk a circle through the tooth band: every tooth is a dark run
        # between two lighter gaps, so the run count equals the tooth count.
        lum = img.convert("L")
        radius = size * (self.fetch.SETTINGS_GEAR_ROOT + self.fetch.SETTINGS_GEAR_TIP) / 2
        samples = []
        steps = 2048
        for i in range(steps):
            angle = 2 * math.pi * i / steps
            x = size / 2 + radius * math.cos(angle)
            y = size / 2 + radius * math.sin(angle)
            samples.append(lum.getpixel((int(x), int(y))) < 100)
        runs = sum(1 for i in range(steps) if samples[i] and not samples[i - 1])
        self.assertEqual(runs, self.fetch.SETTINGS_GEAR_TEETH)

    def test_shipped_settings_icons_are_the_gray_gear(self) -> None:
        # Every era shipped Apple's purple Shortcuts art under the Settings name.
        for era in ERA_PREFIXES:
            path = PNG_DIR / f"{era}_settings.png"
            with self.subTest(icon=path.name):
                self.assertLess(mean_saturation(Image.open(path)), 0.12)


if __name__ == "__main__":
    unittest.main()
