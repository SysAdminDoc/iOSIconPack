#!/usr/bin/env python3
"""Generate the tile and mask launchers use for apps the pack has no icon for.

Launchers that read appfilter's <iconback>, <iconmask> and <scale> (Kvaesitso
among them) draw an unmapped app's own icon at SCALE, centered. The mask's
opaque pixels erase the icon (Porter-Duff DST_OUT), which leaves it a squircle,
and the tile is drawn behind it. Lawnchair ignores all three tags.

The tile has the pack's own rounded-square outline with clear corners, from
fetch_icons._squircle_mask. Launchers that layer <iconback> without shaping it
(KISS, and Lawnchair PR #7697) would otherwise show a white square behind the
icon, and launchers that crop icons to a shape crop it like the pack's icons.

  python scripts/gen_fallback_icons.py           # write both WebPs
  python scripts/gen_fallback_icons.py --check   # fail if they or appfilter drifted
"""
from __future__ import annotations

import argparse
import math
import re
import sys
from pathlib import Path

try:
    from PIL import Image, ImageChops, ImageDraw
except ImportError:
    print(
        "gen_fallback_icons.py: Pillow is required. Install with:\n"
        "  python -m pip install -r requirements.txt",
        file=sys.stderr,
    )
    sys.exit(1)


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
import fetch_icons  # noqa: E402

OUT_DIR = REPO_ROOT / "app/src/main/res/drawable-nodpi"
APPFILTERS = (
    REPO_ROOT / "app/src/main/res/xml/appfilter.xml",
    REPO_ROOT / "app/src/main/assets/appfilter.xml",
)
ICONBACK = "iconback_tile"
ICONMASK = "iconmask_squircle"

SIZE = 192
# The share of the tile the app's icon covers. The mask's squircle has the same size,
# so change both together by editing this and rerunning the script.
SCALE = 0.75
# Matches IconShapes.SQUIRCLE_EXPONENT, the squircle the in-app shape preview draws.
EXPONENT = 5.0
SUPERSAMPLE = 4
TILE_TOP = (255, 255, 255)
TILE_BOTTOM = (242, 242, 247)


def tile() -> Image.Image:
    image = Image.new("RGBA", (SIZE, SIZE))
    pixels = image.load()
    for y in range(SIZE):
        t = y / (SIZE - 1)
        row = tuple(round(TILE_TOP[i] + (TILE_BOTTOM[i] - TILE_TOP[i]) * t) for i in range(3)) + (255,)
        for x in range(SIZE):
            pixels[x, y] = row
    image.putalpha(fetch_icons._squircle_mask(SIZE))
    return image


def _squircle_points(center: float, half: float, steps: int = 1440) -> list[tuple[float, float]]:
    points = []
    for step in range(steps):
        angle = 2 * math.pi * step / steps
        c, s = math.cos(angle), math.sin(angle)
        x = math.copysign(abs(c) ** (2 / EXPONENT), c)
        y = math.copysign(abs(s) ** (2 / EXPONENT), s)
        points.append((center + x * half, center + y * half))
    return points


def mask() -> Image.Image:
    """Opaque outside a squircle the size of the scaled icon, clear inside it."""
    big = SIZE * SUPERSAMPLE
    alpha = Image.new("L", (big, big), 255)
    ImageDraw.Draw(alpha).polygon(_squircle_points(big / 2, big * SCALE / 2), fill=0)
    alpha = alpha.resize((SIZE, SIZE), Image.Resampling.BOX)
    image = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    image.putalpha(alpha)
    return image


def outputs() -> dict[Path, Image.Image]:
    return {
        OUT_DIR / f"{ICONBACK}.webp": tile(),
        OUT_DIR / f"{ICONMASK}.webp": mask(),
    }


def _appfilter_errors() -> list[str]:
    errors = []
    expected = {
        "iconback": re.compile(rf'<iconback\s+img1="{ICONBACK}"\s*/>'),
        "iconmask": re.compile(rf'<iconmask\s+img1="{ICONMASK}"\s*/>'),
        "scale": re.compile(rf'<scale\s+factor="{SCALE:g}"\s*/>'),
    }
    for path in APPFILTERS:
        text = path.read_text(encoding="utf-8")
        for tag, pattern in expected.items():
            if not pattern.search(text):
                errors.append(f"{path.relative_to(REPO_ROOT)}: <{tag}> doesn't match {pattern.pattern}")
    return errors


def check() -> int:
    errors = _appfilter_errors()
    for path, expected in outputs().items():
        label = path.relative_to(REPO_ROOT)
        if not path.exists():
            errors.append(f"{label}: missing; run scripts/gen_fallback_icons.py")
            continue
        with Image.open(path) as shipped:
            actual = shipped.convert("RGBA")
        if actual.size != expected.size or ImageChops.difference(actual, expected).getbbox() is not None:
            errors.append(f"{label}: differs from the generator; run scripts/gen_fallback_icons.py")
    if errors:
        print("fallback icons: FAIL", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1
    print(f"fallback icons: OK ({ICONBACK}, {ICONMASK}, scale {SCALE:g})")
    return 0


def write() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for path, image in outputs().items():
        image.save(path, "WEBP", lossless=True, quality=100, method=6, exact=True)
        print(f"  wrote {path.relative_to(REPO_ROOT)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="fail if the WebPs or the appfilter tags drifted")
    args = parser.parse_args(argv)
    return check() if args.check else write()


if __name__ == "__main__":
    raise SystemExit(main())
