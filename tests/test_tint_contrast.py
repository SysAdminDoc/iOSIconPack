from __future__ import annotations

import importlib.util
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter


REPO_ROOT = Path(__file__).resolve().parents[1]
RES_DIR = REPO_ROOT / "app" / "src" / "main" / "res"
ANDROID_NS = "{http://schemas.android.com/apk/res/android}"


def _load(name: str, script: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / "scripts" / script)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load scripts/{script}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_icontool():
    return _load("icontool_under_test", "icontool.py")


def _rgba(value: str) -> tuple[int, int, int, int]:
    digits = value.lstrip("#")
    if len(digits) == 6:
        digits = "FF" + digits
    alpha, red, green, blue = (int(digits[i:i + 2], 16) for i in (0, 2, 4, 6))
    return red, green, blue, alpha


def _luminance(color: tuple[int, ...]) -> float:
    def linear(channel: int) -> float:
        c = channel / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    red, green, blue = (linear(c) for c in color[:3])
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(first: tuple[int, ...], second: tuple[int, ...]) -> float:
    light, dark = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def _dashboard_backgrounds() -> dict[str, tuple[int, int, int, int]]:
    """The colors the Glyph category sits on: light, dark and AMOLED, page and card."""
    text = (RES_DIR / "values" / "colors.xml").read_text(encoding="utf-8")
    colors = dict(re.findall(r'<color name="(\w+)">(#[0-9a-fA-F]{6,8})</color>', text))
    names = (
        "background", "surface",
        "darkThemeBackground", "darkThemeSurface",
        "amoledThemeBackground", "amoledThemeSurface",
    )
    return {name: _rgba(colors[name]) for name in names}


class GlyphContrastTest(unittest.TestCase):
    """Every white edge of a transparent glyph needs 3:1 against whatever touches it."""

    SUPERSAMPLED = 384

    @classmethod
    def setUpClass(cls) -> None:
        cls.raster = _load("gen_appearances_for_contrast", "gen_appearances.py")

    def _layers(self, path: Path) -> list[tuple[tuple[int, int, int, int], Image.Image]]:
        """(color, coverage) of every painted fill and stroke, in paint order."""
        root = ET.parse(path).getroot()
        scale = self.SUPERSAMPLED / float(root.attrib[f"{ANDROID_NS}viewportWidth"])
        layers: list[tuple[tuple[int, int, int, int], Image.Image]] = []

        def attr(element: ET.Element, name: str, default: str = "") -> str:
            return element.attrib.get(f"{ANDROID_NS}{name}", default)

        def walk(parent: ET.Element, transform, width_scale: float) -> None:
            for element in parent:
                if element.tag == "group":
                    self.assertFalse(
                        {"rotation", "translateX", "translateY"} & {k.removeprefix(ANDROID_NS) for k in element.attrib},
                        f"{path.name}: the contrast raster only knows pivot and scale",
                    )
                    sx, sy = float(attr(element, "scaleX", "1")), float(attr(element, "scaleY", "1"))
                    self.assertEqual(sx, sy, f"{path.name}: strokes need a uniform scale")
                    px, py = float(attr(element, "pivotX", "0")), float(attr(element, "pivotY", "0"))
                    walk(
                        element,
                        lambda p, outer=transform, px=px, py=py, s=sx: outer((px + (p[0] - px) * s, py + (p[1] - py) * s)),
                        width_scale * sx,
                    )
                elif element.tag == "path":
                    subpaths = [
                        ([transform(point) for point in points], closed)
                        for points, closed in self.raster.parse_path(attr(element, "pathData"))
                    ]
                    fill = _rgba(attr(element, "fillColor", "#00000000"))
                    if fill[3]:
                        even_odd = attr(element, "fillType", "nonZero") == "evenOdd"
                        layers.append((fill, self.raster._fill_coverage(subpaths, self.SUPERSAMPLED, scale, even_odd)))
                    stroke = _rgba(attr(element, "strokeColor", "#00000000"))
                    width = float(attr(element, "strokeWidth", "0")) * width_scale
                    if stroke[3] and width > 0:
                        layers.append((stroke, self.raster._stroke_coverage(
                            subpaths, self.SUPERSAMPLED, scale, width,
                            attr(element, "strokeLineCap", "butt"), attr(element, "strokeLineJoin", "miter"),
                        )))

        walk(root, lambda point: point, 1.0)
        return layers

    def _colors_under(self, canvas: Image.Image, mask: Image.Image) -> set[tuple[int, ...]]:
        hole = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        found = Image.composite(canvas, hole, mask).getcolors(canvas.width * canvas.height) or []
        return {color for _count, color in found if color[3]}

    def test_every_glyph_edge_has_three_to_one_contrast_on_each_dashboard_background(self) -> None:
        glyphs = sorted((RES_DIR / "drawable").glob("glyph_*.xml"))
        self.assertGreaterEqual(len(glyphs), 53)
        backgrounds = _dashboard_backgrounds()
        failures: list[str] = []
        for path in glyphs:
            layers = self._layers(path)
            light = [mask for color, mask in layers if _luminance(color) > 0.5]
            self.assertTrue(light, f"{path.name} paints nothing white")
            glyph = light[0]
            for mask in light[1:]:
                glyph = ImageChops.lighter(glyph, mask)
            edge = ImageChops.subtract(glyph.filter(ImageFilter.MaxFilter(3)), glyph)
            for name, background in backgrounds.items():
                canvas = Image.new("RGBA", glyph.size, background)
                for color, mask in layers:
                    paint = Image.new("RGBA", glyph.size, color)
                    paint.putalpha(mask.point(lambda v, a=color[3]: a if v else 0))
                    canvas = Image.alpha_composite(canvas, paint)
                worst = min(
                    _contrast(inside, outside)
                    for inside in self._colors_under(canvas, glyph)
                    for outside in self._colors_under(canvas, edge)
                )
                if worst < 3:
                    failures.append(f"{path.name} on {name}: {worst:.2f}:1")
        self.assertEqual(failures, [], f"{len(failures)} glyph/background pair(s) under 3:1")


class TintContrastTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.icontool = load_icontool()

    def _write_fixture(self, root: Path, name: str = "ios18_test") -> tuple[Path, Path]:
        drawable_dir = root / "drawable"
        values_dir = root / "values"
        drawable_dir.mkdir()
        values_dir.mkdir()
        (values_dir / "colors.xml").write_text(
            """<?xml version="1.0" encoding="utf-8"?>
<resources>
    <color name="era_tint_ios18">#0A84FF</color>
    <color name="ios18_themed_icon_background">@color/era_tint_ios18</color>
</resources>
""",
            encoding="utf-8",
        )
        (drawable_dir / f"{name}_mono.xml").write_text(
            f"""<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="192dp"
    android:height="192dp"
    android:viewportWidth="192"
    android:viewportHeight="192">
    <path android:fillColor="#FFFFFFFF" android:pathData="M48,48 H144 V144 H48 Z" />
</vector>
""",
            encoding="utf-8",
        )
        (drawable_dir / f"{name}_themed.xml").write_text(
            f"""<?xml version="1.0" encoding="utf-8"?>
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@color/ios18_themed_icon_background" />
    <foreground android:drawable="@drawable/{name}" />
    <monochrome android:drawable="@drawable/{name}_mono" />
</adaptive-icon>
""",
            encoding="utf-8",
        )
        return drawable_dir, values_dir

    def test_tint_audit_accepts_valid_monochrome_wrapper(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            drawable_dir, values_dir = self._write_fixture(Path(tmp))

            audit = self.icontool._tint_contrast_audit(
                drawable_dir,
                values_dir,
                simulations=(("light-test", "light", "test", "#000000", "#FFFFFF"),),
            )

        self.assertEqual(audit["entry_count"], 1)
        self.assertEqual(audit["findings"], [])
        self.assertEqual(audit["entries"]["ios18_test"]["wrapper"]["background_color"], "#FF0A84FF")

    def test_tint_audit_reports_low_wallpaper_palette_contrast(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            drawable_dir, values_dir = self._write_fixture(Path(tmp))

            audit = self.icontool._tint_contrast_audit(
                drawable_dir,
                values_dir,
                simulations=(("low-test", "dark", "gray", "#777777", "#787878"),),
            )

        self.assertEqual(len(audit["findings"]), 1)
        finding = audit["findings"][0]
        self.assertEqual(finding["drawable"], "ios18_test")
        self.assertIn("low-test tint contrast", "\n".join(finding["reasons"]))

    def test_tint_audit_reports_broken_monochrome_reference(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            drawable_dir, values_dir = self._write_fixture(Path(tmp), "ios18_bad")
            themed = drawable_dir / "ios18_bad_themed.xml"
            themed.write_text(
                """<?xml version="1.0" encoding="utf-8"?>
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@color/ios18_themed_icon_background" />
    <foreground android:drawable="@drawable/ios18_bad" />
    <monochrome android:drawable="@drawable/ios18_other_mono" />
</adaptive-icon>
""",
                encoding="utf-8",
            )

            audit = self.icontool._tint_contrast_audit(
                drawable_dir,
                values_dir,
                simulations=(("light-test", "light", "test", "#000000", "#FFFFFF"),),
            )

        reasons = "\n".join(audit["findings"][0]["reasons"])
        self.assertIn("expected @drawable/ios18_bad_mono", reasons)


if __name__ == "__main__":
    unittest.main()
