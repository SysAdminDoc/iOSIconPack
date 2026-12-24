from __future__ import annotations

import colorsys
import importlib.util
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image, ImageStat


REPO_ROOT = Path(__file__).resolve().parents[1]
PNG_DIR = REPO_ROOT / "app" / "src" / "main" / "res" / "drawable-xxxhdpi"
ERA_PREFIXES = ("ios14", "ios15", "ios16", "ios17", "ios18", "ios26_lg", "ios27")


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


class FakeResponse:
    def __init__(self, body: bytes, url: str, fail_after: int | None = None) -> None:
        self.body = body
        self.url = url
        self.offset = 0
        self.fail_after = fail_after
        self.headers: dict[str, str] = {}

    def geturl(self) -> str:
        return self.url

    def read(self, size: int = -1) -> bytes:
        if self.fail_after is not None and self.offset >= self.fail_after:
            raise TimeoutError("read timed out")
        chunk = self.body[self.offset:self.offset + size]
        self.offset += len(chunk)
        return chunk

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        return None


class DownloadHardeningTest(unittest.TestCase):
    CDN = "https://is3-ssl.mzstatic.com/image/thumb/x/1024x1024bb.jpg"
    JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64

    @classmethod
    def setUpClass(cls) -> None:
        cls.fetch = load_fetch_icons()

    def download(self, url: str, response: FakeResponse | Exception) -> tuple[bool, Path, list[Path]]:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        dst = Path(tmp.name) / "app_1024.png"
        effect = response if isinstance(response, Exception) else None
        with mock.patch.object(self.fetch, "urlopen", return_value=response, side_effect=effect), \
                mock.patch("sys.stderr"):
            ok = self.fetch._download(url, dst)
        return ok, dst, sorted(Path(tmp.name).iterdir())

    def test_cdn_jpeg_is_saved(self) -> None:
        ok, dst, files = self.download(self.CDN, FakeResponse(self.JPEG, self.CDN))
        self.assertTrue(ok)
        self.assertEqual(files, [dst])
        self.assertEqual(dst.read_bytes(), self.JPEG)

    def test_refusals_and_errors_leave_no_file_behind(self) -> None:
        big = self.JPEG + b"\x00" * self.fetch.MAX_ARTWORK_BYTES
        cases = {
            "other host": ("https://example.com/icon.jpg", FakeResponse(self.JPEG, "https://example.com/icon.jpg")),
            "plain http": (self.CDN.replace("https", "http"), FakeResponse(self.JPEG, self.CDN)),
            "redirected off the CDN": (self.CDN, FakeResponse(self.JPEG, "https://evil.example/icon.jpg")),
            "over the byte cap": (self.CDN, FakeResponse(big, self.CDN)),
            "not an image": (self.CDN, FakeResponse(b"<html>nope</html>", self.CDN)),
            "read timeout": (self.CDN, FakeResponse(self.JPEG, self.CDN, fail_after=4)),
            "connection error": (self.CDN, OSError("connection reset")),
        }
        for label, (url, response) in cases.items():
            with self.subTest(label):
                ok, _, files = self.download(url, response)
                self.assertFalse(ok)
                self.assertEqual(files, [])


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

    def test_convert_png_keeps_every_pixel_and_drops_the_png(self) -> None:
        image = Image.new("RGBA", (192, 192), (200, 10, 90, 0))  # color under alpha 0
        image.paste((0, 122, 255, 128), (30, 30, 160, 160))
        with tempfile.TemporaryDirectory() as tmp:
            png = Path(tmp) / "ios18_test.png"
            image.save(png)
            webp = self.fetch._convert_png(png)
            self.assertIsNotNone(webp)
            self.assertFalse(png.exists())
            with Image.open(webp) as out:
                self.assertEqual(out.format, "WEBP")
                self.assertEqual(out.convert("RGBA").tobytes(), image.tobytes())

    def test_shipped_settings_icons_are_the_gray_gear(self) -> None:
        # Every era shipped Apple's purple Shortcuts art under the Settings name.
        for era in ERA_PREFIXES:
            path = PNG_DIR / f"{era}_settings.webp"
            with self.subTest(icon=path.name):
                self.assertLess(mean_saturation(Image.open(path)), 0.12)


class Ios27GlassTest(unittest.TestCase):
    """WWDC26: a darkened edge, brighter specular highlights, more diffusion."""

    @classmethod
    def setUpClass(cls) -> None:
        fetch = load_fetch_icons()
        # Blue art on a white App Store square, with a sharp white stripe.
        art = Image.new("RGBA", (512, 512), (255, 255, 255, 255))
        tile = Image.new("RGBA", (512, 512), (40, 110, 220, 255))
        art.paste(tile, mask=fetch._squircle_mask(512))
        art.paste((255, 255, 255, 255), (240, 96, 272, 416))
        cls.glass = fetch._liquid_glass_transform(art, 192)
        cls.ios27 = fetch._ios27_glass_transform(art, 192)

    @staticmethod
    def luma(img: Image.Image, box: tuple[int, int, int, int]) -> float:
        return sum(ImageStat.Stat(img.convert("RGB").crop(box)).mean) / 3

    def test_edge_is_darker_and_the_rim_brighter_than_liquid_glass(self) -> None:
        center = (60, 60, 80, 80)
        inside_top_rim = (60, 6, 132, 10)
        for img, limit in ((self.glass, 1.0), (self.ios27, 0.8)):
            ratio = self.luma(img, inside_top_rim) / self.luma(img, center)
            (self.assertGreater if img is self.glass else self.assertLess)(ratio, limit)
        # Specular highlights where the light lands, top left and bottom right.
        for corner in ((13, 13, 17, 17), (175, 175, 179, 179)):
            self.assertGreater(self.luma(self.ios27, corner), self.luma(self.glass, corner) + 20)
        self.assertEqual(self.ios27.getpixel((0, 0))[3], 0)
        self.assertEqual(self.ios27.getpixel((96, 96))[3], 255)

    def test_art_behind_the_glass_is_more_diffused(self) -> None:
        # The stripe's hard edge bleeds further into its surroundings.
        beside = (82, 60, 88, 120)
        stripe = (92, 60, 100, 120)
        spread = self.luma(self.ios27, beside) / self.luma(self.ios27, stripe)
        self.assertGreater(spread, self.luma(self.glass, beside) / self.luma(self.glass, stripe))


class PixelArithmeticTest(unittest.TestCase):
    """The glass and clock passes divide and shift bands without PIL.ImageMath."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.fetch = load_fetch_icons()

    @staticmethod
    def band(values: list[int]) -> Image.Image:
        return Image.frombytes("L", (len(values), 1), bytes(values))

    def test_normalized_divides_rounds_down_and_caps(self) -> None:
        spread = self.band([128, 10, 0, 100, 255])
        weight = self.band([255, 0, 0, 200, 254])

        out = self.fetch._normalized(spread, weight)

        self.assertEqual(list(out.tobytes()), [128, 255, 0, 127, 255])

    def test_shifted_clips_only_the_sum(self) -> None:
        src = Image.merge("RGB", [self.band([10, 250, 100])] * 3)
        from_shade = [self.band([50, 10, 100])] * 3
        to_shade = [self.band([60, 30, 0])] * 3

        out = self.fetch._shifted(src, from_shade, to_shade)

        # 10-50+60 = 20 (an early clip at 0 would give 60), 250-10+30 = 270 -> 255, 100-100+0 = 0
        self.assertEqual(list(out.getchannel("R").tobytes()), [20, 255, 0])


if __name__ == "__main__":
    unittest.main()
