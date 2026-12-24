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


if __name__ == "__main__":
    unittest.main()
