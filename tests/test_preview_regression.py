from __future__ import annotations

import copy
import importlib.util
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def load_icontool():
    spec = importlib.util.spec_from_file_location(
        "icontool_under_test",
        REPO_ROOT / "scripts" / "icontool.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load scripts/icontool.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PreviewRegressionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.icontool = load_icontool()

    def test_manifest_renders_all_preview_masks(self) -> None:
        Image, _, ImageDraw = self.icontool._preview_pillow_modules()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ios18_test.png"
            image = Image.new("RGBA", (192, 192), (0, 0, 0, 0))
            draw = ImageDraw.Draw(image)
            draw.rounded_rectangle((18, 18, 174, 174), radius=40, fill=(0, 122, 255, 255))
            image.save(path)

            manifest = self.icontool._preview_regression_manifest(Path(tmp))

        self.assertEqual(manifest["entry_count"], 1)
        entry = manifest["entries"]["ios18_test"]
        self.assertEqual(set(entry["renders"]), set(self.icontool.PREVIEW_MASKS))
        self.assertEqual(entry["alpha_bounds"], [18, 18, 175, 175])

    def test_era_delta_report_measures_each_era_pair(self) -> None:
        Image, _, _ = self.icontool._preview_pillow_modules()
        with tempfile.TemporaryDirectory() as tmp:
            Image.new("RGBA", (8, 8), (100, 100, 100, 255)).save(Path(tmp) / "ios14_app.png")
            Image.new("RGBA", (8, 8), (100, 100, 100, 255)).save(Path(tmp) / "ios15_app.png")
            # Red channel 51 higher: (51 + 0 + 0) / 3 = 17 of 255 = 6.67%.
            Image.new("RGBA", (8, 8), (151, 100, 100, 255)).save(Path(tmp) / "ios18_app.png")
            # Fully transparent flattens to black: 100 of 255 = 39.22% from ios14.
            Image.new("RGBA", (8, 8), (100, 100, 100, 0)).save(Path(tmp) / "ios26_lg_app.png")
            Image.new("RGBA", (8, 8), (1, 2, 3, 255)).save(Path(tmp) / "tp_app.png")

            report = self.icontool._era_delta_report(Path(tmp))

        deltas = {(row["left"], row["right"]): row["mean_delta_pct"] for row in report}
        self.assertEqual(deltas[("ios14", "ios15")], 0.0)
        self.assertEqual(deltas[("ios14", "ios18")], 6.67)
        self.assertEqual(deltas[("ios14", "ios26_lg")], 39.22)
        self.assertEqual(len(deltas), 6)
        self.assertFalse(any("tp" in pair for pair in map("".join, deltas)))

    def test_diff_reports_source_and_mask_changes(self) -> None:
        base_renders = {mask: "same" for mask in self.icontool.PREVIEW_MASKS}
        expected = {
            "schema": self.icontool.PREVIEW_SCHEMA_VERSION,
            "icon_size": self.icontool.PREVIEW_ICON_SIZE,
            "masks": list(self.icontool.PREVIEW_MASKS),
            "entries": {
                "ios18_test": {
                    "source_sha256": "old",
                    "alpha_bounds": [0, 0, 192, 192],
                    "renders": base_renders,
                }
            },
        }
        actual = copy.deepcopy(expected)
        actual["entries"]["ios18_test"]["source_sha256"] = "new"
        actual["entries"]["ios18_test"]["renders"]["circle"] = "changed"

        diff = self.icontool._preview_manifest_diff(expected, actual)

        self.assertTrue(self.icontool._preview_has_diff(diff))
        self.assertEqual(diff["changed"][0]["drawable"], "ios18_test")
        self.assertEqual(diff["changed"][0]["fields"], ["render:circle"])

    def test_lossless_reencode_is_not_a_regression(self) -> None:
        # PNG -> lossless WebP changes the file bytes but no pixel.
        Image, _, _ = self.icontool._preview_pillow_modules()
        with tempfile.TemporaryDirectory() as tmp:
            png_dir = Path(tmp) / "png"
            webp_dir = Path(tmp) / "webp"
            png_dir.mkdir()
            webp_dir.mkdir()
            image = Image.new("RGBA", (192, 192), (10, 20, 30, 0))
            image.paste((0, 122, 255, 200), (20, 20, 172, 172))
            image.save(png_dir / "ios18_test.png")
            image.save(webp_dir / "ios18_test.webp", "WEBP", lossless=True, exact=True)

            expected = self.icontool._preview_regression_manifest(png_dir)
            actual = self.icontool._preview_regression_manifest(webp_dir)

        self.assertNotEqual(
            expected["entries"]["ios18_test"]["source_sha256"],
            actual["entries"]["ios18_test"]["source_sha256"],
        )
        self.assertFalse(self.icontool._preview_has_diff(self.icontool._preview_manifest_diff(expected, actual)))


if __name__ == "__main__":
    unittest.main()
