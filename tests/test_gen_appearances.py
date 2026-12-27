from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def load_generator():
    spec = importlib.util.spec_from_file_location(
        "gen_appearances_under_test",
        REPO_ROOT / "scripts" / "gen_appearances.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load scripts/gen_appearances.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def square(left: float, top: float, size: float, clockwise: bool = True) -> list[tuple[float, float]]:
    points = [(left, top), (left + size, top), (left + size, top + size), (left, top + size)]
    return points if clockwise else points[::-1]


class WindingFillTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.gen = load_generator()

    def fill(self, rings: list[list[tuple[float, float]]], even_odd: bool):
        return self.gen._fill_coverage([(ring, True) for ring in rings], 40, 1.0, even_odd)

    def test_nested_rings_wound_the_same_way(self) -> None:
        rings = [square(4, 4, 32), square(14, 14, 12)]

        nonzero = self.fill(rings, even_odd=False)
        even_odd = self.fill(rings, even_odd=True)

        self.assertEqual(nonzero.getpixel((20, 20)), 255)
        self.assertEqual(even_odd.getpixel((20, 20)), 0)
        self.assertEqual(even_odd.getpixel((8, 8)), 255)
        self.assertEqual(nonzero.getpixel((1, 1)), 0)

    def test_a_ring_wound_the_other_way_cuts_a_hole(self) -> None:
        rings = [square(4, 4, 32), square(14, 14, 12, clockwise=False)]

        nonzero = self.fill(rings, even_odd=False)

        self.assertEqual(nonzero.getpixel((20, 20)), 0)
        self.assertEqual(nonzero.getpixel((8, 8)), 255)

    def test_more_rings_than_the_count_holds_are_refused(self) -> None:
        rings = [square(1, 1, 30)] * 128

        with self.assertRaises(ValueError):
            self.fill(rings, even_odd=False)

    def test_every_ios18_app_has_both_appearances(self) -> None:
        apps = self.gen.base_apps()

        self.assertEqual(len(apps), 57)
        for set_name in self.gen.RENDERERS:
            for app in apps:
                with self.subTest(icon=f"{set_name}_{app}"):
                    self.assertTrue((self.gen.PACK_DIR / f"{set_name}_{app}.webp").exists())



def _linear(value: int) -> float:
    c = value / 255
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


LINEAR = [_linear(value) for value in range(256)]


def mean_luminance(rgb, selection) -> float:
    """WCAG relative luminance averaged over the pixels `selection` marks."""
    channels = []
    for band in rgb.split():
        counts = band.histogram(selection)
        channels.append(sum(n * LINEAR[v] for v, n in enumerate(counts)) / sum(counts))
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast(a: float, b: float) -> float:
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


class ClearGlyphLegibilityTest(unittest.TestCase):
    def test_clear_glyphs_read_on_white_and_dark_wallpapers(self) -> None:
        from PIL import Image, ImageChops, ImageFilter

        gen = load_generator()
        apps = sorted(p.name.removeprefix("ios26clear_").removesuffix(".webp")
                      for p in gen.PACK_DIR.glob("ios26clear_*.webp"))
        self.assertTrue(apps)
        full_mask = gen.fetch_icons._squircle_mask(gen.SIZE).point(lambda v: 255 if v == 255 else 0)
        for app in apps:
            icon = gen.render_ios26_clear(app)
            coverage = gen.vector_coverage(gen.DRAWABLE_DIR / f"ios26_lg_{app}_mono.xml")
            glyph = coverage.point(lambda v: 255 if v >= 250 else 0)
            touched = coverage.point(lambda v: 255 if v else 0)
            # The pixels up to 2 px outside the glyph, and the glass 9 px or more away from it.
            ring = ImageChops.multiply(
                ImageChops.subtract(coverage.filter(ImageFilter.MaxFilter(5)).point(lambda v: 255 if v >= 128 else 0), touched),
                full_mask,
            )
            glass = ImageChops.multiply(coverage.filter(ImageFilter.MaxFilter(19)).point(lambda v: 0 if v else 255), full_mask)
            on = {}
            for name, wallpaper in (("white", (255, 255, 255)), ("dark", (13, 17, 23))):
                base = Image.new("RGBA", icon.size, wallpaper + (255,))
                base.alpha_composite(icon)
                on[name] = base.convert("RGB")
            with self.subTest(app=app):
                white_glyph = mean_luminance(on["white"], glyph)
                self.assertGreaterEqual(contrast(white_glyph, mean_luminance(on["white"], ring)), 3.0)
                behind = glass if glass.getbbox() else ring
                dark_glyph = mean_luminance(on["dark"], glyph)
                self.assertGreaterEqual(contrast(dark_glyph, mean_luminance(on["dark"], behind)), 3.0)


if __name__ == "__main__":
    unittest.main()
