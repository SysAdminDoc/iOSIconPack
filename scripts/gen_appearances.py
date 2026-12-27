#!/usr/bin/env python3
"""Render the iOS 18 Dark and Tinted and iOS 26 Clear and Tinted icon sets.

Apple draws every home-screen icon in several appearances. These sets are
drawn from art the pack already ships:

- iOS 18 Dark (`ios18dark_`): the iOS 18 icon's foreground, keyed off its
  tile, over Apple's dark backdrop. A white glyph on a colored tile takes the
  tile's colors, the way Apple's own dark icons do.
- iOS 18 Tinted (`ios18tint_`): the app's monochrome glyph
  (`ios18_<app>_mono`) in the tint color on a dark squircle.
- iOS 26 Clear (`ios26clear_`): the iOS 26 glyph
  (`ios26_lg_<app>_mono`) as white glass on a translucent
  frosted squircle, so the wallpaper shows through. A soft dark edge keeps
  the glyph readable on light wallpapers.
- iOS 26 Tinted (`ios26tint_`): the iOS 26 glyph in the tint color on dark,
  tinted glass.

Run it after `fetch_icons.py` (which writes the iOS 18 art) and
`scripts/gen_monochrome.py` (which writes the glyphs), then run
`gen_monochrome.py` again for the new sets' own monochrome layers,
`scripts/gen_glyph_variants.py`, `scripts/icontool.py rebuild` and
`fetch_icons.py --write-provenance`.

Usage:
    python3 scripts/gen_appearances.py                 # write every set
    python3 scripts/gen_appearances.py --set ios18dark # one set (repeatable)
    python3 scripts/gen_appearances.py --check         # fail if a shipped icon is stale
"""
from __future__ import annotations

import argparse
import math
import re
import sys
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import fetch_icons  # noqa: E402
import vector_aliases  # noqa: E402

PACK_DIR = fetch_icons.PACK_DIR
DRAWABLE_DIR = REPO_ROOT / "app" / "src" / "main" / "res" / "drawable"
SIZE = 192
SUPERSAMPLE = 4
TINT = fetch_icons.APPEARANCE_TINT
DYNAMIC_VARIANT_RE = re.compile(r"calendar_(?:[1-9]|[12][0-9]|3[01])$|_dynamic(?:_face)?$")

ANDROID_NS = "{http://schemas.android.com/apk/res/android}"
_PATH_TOKEN = re.compile(r"[A-Za-z]|-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_CLEAR_COLORS = {"", "#00000000", "#00FFFFFF"}
# Winding numbers are kept in an 8-bit image around this zero, so a path may
# have at most 127 rings before a count could clip.
_WINDING_ZERO = 128

Point = tuple[float, float]
Subpath = tuple[list[Point], bool]


# --- Monochrome vector rasterizer ---------------------------------------------

def parse_path(data: str) -> list[Subpath]:
    """Flatten absolute M/L/H/V/C/Z path data into (points, closed) subpaths.

    The pack's monochrome vectors use only these commands; anything else is
    refused rather than drawn wrong.
    """
    tokens = _PATH_TOKEN.findall(data)
    subpaths: list[Subpath] = []
    points: list[Point] = []
    x = y = 0.0
    start = (0.0, 0.0)
    command = ""
    i = 0

    def number() -> float:
        nonlocal i
        value = float(tokens[i])
        i += 1
        return value

    def finish(closed: bool) -> None:
        nonlocal points
        if len(points) > 1:
            subpaths.append((points, closed))
        points = []

    while i < len(tokens):
        if tokens[i].isalpha():
            command = tokens[i]
            i += 1
            if command == "Z":
                finish(True)
                x, y = start
                continue
            if command not in "MLHVC":
                raise ValueError(f"unsupported path command {command!r}")
        elif not command:
            raise ValueError(f"path data starts with a number: {data[:24]!r}")
        if command == "M":
            finish(False)
            x, y = number(), number()
            start = (x, y)
            points = [start]
            command = "L"  # extra coordinate pairs after M are line-tos
        elif command == "L":
            x, y = number(), number()
            points.append((x, y))
        elif command == "H":
            x = number()
            points.append((x, y))
        elif command == "V":
            y = number()
            points.append((x, y))
        elif command == "C":
            x1, y1, x2, y2, x3, y3 = (number() for _ in range(6))
            steps = max(8, int(math.dist((x, y), (x3, y3)) / 2))
            for step in range(1, steps + 1):
                t = step / steps
                u = 1 - t
                points.append((
                    u * u * u * x + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t * t * t * x3,
                    u * u * u * y + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t * t * t * y3,
                ))
            x, y = x3, y3
    finish(False)
    return subpaths


def _signed_area(points: list[Point]) -> float:
    return sum(
        x0 * y1 - x1 * y0
        for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1])
    ) / 2


def _fill_coverage(subpaths: list[Subpath], size: int, scale: float, even_odd: bool) -> Image.Image:
    """Each subpath is a simple ring, so a pixel's winding number is the
    signed count of the rings around it (just the count for even-odd).

    The count lives in an 8-bit image offset by `_WINDING_ZERO`; with fewer
    than 128 rings no sum can clip, so the integer adds are exact.
    """
    rings = [points for points, _closed in subpaths if len(points) >= 3]
    if len(rings) >= _WINDING_ZERO:
        raise ValueError(f"{len(rings)} rings in one path; at most {_WINDING_ZERO - 1} fit the winding count")
    winding = Image.new("L", (size, size), _WINDING_ZERO)
    for points in rings:
        ring = Image.new("L", (size, size), 0)
        ImageDraw.Draw(ring).polygon([(px * scale, py * scale) for px, py in points], fill=1)
        if even_odd or _signed_area(points) >= 0:
            winding = ImageChops.add(winding, ring)
        else:
            winding = ImageChops.subtract(winding, ring)
    if even_odd:
        # _WINDING_ZERO is even, so the stored value has the count's parity.
        return winding.point(lambda v: 255 if v & 1 else 0)
    return winding.point(lambda v: 0 if v == _WINDING_ZERO else 255)


def _stroke_coverage(
    subpaths: list[Subpath], size: int, scale: float, width: float, cap: str, join: str,
) -> Image.Image:
    """A stroke as the union of its segment quads, joins and caps
    (Android's defaults: butt caps, miter joins with limit 4)."""
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    half = width * scale / 2

    def disc(center: Point) -> None:
        cx, cy = center
        draw.ellipse((cx - half, cy - half, cx + half, cy + half), fill=255)

    for raw_points, closed in subpaths:
        pts = [(px * scale, py * scale) for px, py in raw_points]
        if closed and pts[0] != pts[-1]:
            pts.append(pts[0])
        segments = list(zip(pts, pts[1:]))
        normals: list[Point | None] = []
        for (x0, y0), (x1, y1) in segments:
            length = math.hypot(x1 - x0, y1 - y0)
            if not length:
                normals.append(None)
                continue
            nx, ny = -(y1 - y0) / length * half, (x1 - x0) / length * half
            normals.append((nx, ny))
            draw.polygon(
                [(x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)],
                fill=255,
            )
        joins = list(range(1, len(segments))) + ([0] if closed else [])
        for v in joins:
            before, after = normals[v - 1], normals[v]
            if before is None or after is None:
                continue
            if join == "round":
                disc(pts[v])
                continue
            cross = before[0] * after[1] - before[1] * after[0]
            if abs(cross) < 1e-9:
                continue
            side = 1 if cross < 0 else -1  # the outer side of the turn
            cx, cy = pts[v]
            a = (cx + before[0] * side, cy + before[1] * side)
            b = (cx + after[0] * side, cy + after[1] * side)
            wedge = [pts[v], a, b]
            if join != "bevel":
                bx, by = (before[0] + after[0]) * side, (before[1] + after[1]) * side
                blen = math.hypot(bx, by)
                if blen:
                    miter = half / max(blen / (2 * half), 1e-9)
                    if miter / half <= 4:
                        wedge = [pts[v], a, (cx + bx / blen * miter, cy + by / blen * miter), b]
            draw.polygon(wedge, fill=255)
        if closed or not segments:
            continue
        for end, normal, direction in ((pts[0], normals[0], -1), (pts[-1], normals[-1], 1)):
            if normal is None:
                continue
            if cap == "round":
                disc(end)
            elif cap == "square":
                tx, ty = normal[1] * direction, -normal[0] * direction
                ex, ey = end
                draw.polygon(
                    [
                        (ex + normal[0], ey + normal[1]),
                        (ex + normal[0] + tx, ey + normal[1] + ty),
                        (ex - normal[0] + tx, ey - normal[1] + ty),
                        (ex - normal[0], ey - normal[1]),
                    ],
                    fill=255,
                )
    return mask


def _attr(element: ET.Element, name: str, default: str = "") -> str:
    return element.attrib.get(f"{ANDROID_NS}{name}", default)


def mono_file(name: str) -> Path:
    """The vector that draws `<name>_mono`, which is usually an alias for a shared shape."""
    path = vector_aliases.resolve(DRAWABLE_DIR, f"{name}_mono")
    if path is None:
        raise FileNotFoundError(f"no {name}_mono.xml or alias in {DRAWABLE_DIR}")
    return path


def vector_coverage(path: Path, size: int = SIZE) -> Image.Image:
    """Alpha coverage of every painted path in an Android `<vector>`."""
    root = ET.parse(path).getroot()
    if root.tag != "vector":
        raise ValueError(f"{path.name}: expected a <vector>, found <{root.tag}>")
    big = size * SUPERSAMPLE
    scale = big / float(_attr(root, "viewportWidth", "192"))
    coverage = Image.new("L", (big, big), 0)
    for element in root.iter("path"):
        data = _attr(element, "pathData")
        if not data:
            continue
        subpaths = parse_path(data)
        if _attr(element, "fillColor").upper() not in _CLEAR_COLORS:
            even_odd = _attr(element, "fillType", "nonZero") == "evenOdd"
            coverage = ImageChops.lighter(coverage, _fill_coverage(subpaths, big, scale, even_odd))
        width = float(_attr(element, "strokeWidth", "0") or 0)
        if _attr(element, "strokeColor").upper() not in _CLEAR_COLORS and width > 0:
            coverage = ImageChops.lighter(coverage, _stroke_coverage(
                subpaths, big, scale, width,
                _attr(element, "strokeLineCap", "butt"),
                _attr(element, "strokeLineJoin", "miter"),
            ))
    return coverage.resize((size, size), Image.Resampling.BOX)


# --- Shared pieces --------------------------------------------------------------

def _gradient(top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    return fetch_icons._vertical_gradient(SIZE, (*top, 255), (*bottom, 255))


def _lighten(color: tuple[int, int, int], factor: float, lift: int) -> tuple[int, int, int]:
    return tuple(min(255, int(c * factor + lift)) for c in color)  # type: ignore[return-value]


def _solve(matrix: list[list[float]], rhs: list[list[float]]) -> list[list[float]]:
    """Solve matrix @ x = rhs (one column per channel) by Gaussian elimination."""
    n = len(matrix)
    rows = [matrix[i][:] + rhs[i][:] for i in range(n)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(rows[r][col]))
        if abs(rows[pivot][col]) < 1e-12:
            raise ValueError("singular tile fit")
        rows[col], rows[pivot] = rows[pivot], rows[col]
        for r in range(n):
            if r != col:
                factor = rows[r][col] / rows[col][col]
                rows[r] = [a - factor * b for a, b in zip(rows[r], rows[col])]
    return [[value / rows[i][i] for value in rows[i][n:]] for i in range(n)]


def _terms(x: int, y: int) -> list[float]:
    u, v = x / SIZE - 0.5, y / SIZE - 0.5
    return [1.0, u, v, u * u, u * v, v * v]


def _tile_model(rgb: Image.Image, mask: Image.Image) -> tuple[Image.Image, tuple[int, int, int]]:
    """The tile as a smooth color field, fitted to a band just inside the squircle edge.

    A quadratic in x and y follows the steep gradients of tiles such as App
    Store, Mail and Music. Band pixels far from the fit (Notes' yellow strip,
    a glyph that touches the edge) are left out and the fit is made again, so
    they are keyed as foreground rather than taken for the tile.
    """
    band = ImageChops.subtract(
        mask.filter(ImageFilter.MinFilter(9)),
        mask.filter(ImageFilter.MinFilter(33)),
    )
    px = rgb.load()
    bp = band.load()
    samples = [(x, y, px[x, y]) for y in range(SIZE) for x in range(SIZE) if bp[x, y] > 200]
    median = tuple(sorted(c[i] for _x, _y, c in samples)[len(samples) // 2] for i in range(3))

    def fitted(coef: list[list[float]], x: int, y: int) -> list[float]:
        t = _terms(x, y)
        return [sum(t[k] * coef[k][i] for k in range(6)) for i in range(3)]

    inliers = [s for s in samples if max(abs(a - b) for a, b in zip(s[2], median)) <= 48]
    coef = [[float(median[i]) if k == 0 else 0.0 for i in range(3)] for k in range(6)]
    for _ in range(3):
        if len(inliers) < 60:
            break
        ata = [[0.0] * 6 for _ in range(6)]
        atb = [[0.0] * 3 for _ in range(6)]
        for x, y, color in inliers:
            t = _terms(x, y)
            for a in range(6):
                for b in range(6):
                    ata[a][b] += t[a] * t[b]
                for i in range(3):
                    atb[a][i] += t[a] * color[i]
        coef = _solve(ata, atb)
        inliers = [
            s for s in samples
            if max(abs(a - b) for a, b in zip(s[2], fitted(coef, s[0], s[1]))) <= 32
        ]
    tile = Image.new("RGB", (SIZE, SIZE))
    tile.putdata([
        tuple(max(0, min(255, round(c))) for c in fitted(coef, x, y))  # type: ignore[misc]
        for y in range(SIZE) for x in range(SIZE)
    ])
    return tile, median  # type: ignore[return-value]


def _glass_rim() -> Image.Image:
    """The Liquid Glass set's diagonal gloss at half strength plus a bright rim."""
    mask = fetch_icons._squircle_mask(SIZE)
    layer = fetch_icons._diagonal_gloss(SIZE)
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), mask).point(lambda v: v // 2))
    rim = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    ImageDraw.Draw(rim).rounded_rectangle(
        (1, 1, SIZE - 2, SIZE - 2),
        radius=int(SIZE * 0.235),
        outline=(255, 255, 255, 170),
        width=2,
    )
    layer.alpha_composite(rim)
    return layer


def _saturation(color: tuple[float, ...]) -> float:
    return (max(color) - min(color)) / max(1.0, max(color))


# --- The sets ---------------------------------------------------------------------

# Apple's dark Calendar and Clock draw their black digits and hands in white.
INK_TURNS_LIGHT = frozenset({"calendar", "clock"})


def _luma(color: tuple[int, ...]) -> float:
    return 0.2126 * color[0] + 0.7152 * color[1] + 0.0722 * color[2]


def _achromatic(rgb: Image.Image) -> Image.Image:
    """255 where a pixel is white, gray or black, 0 where it has color."""
    r, g, b = rgb.split()
    chroma = ImageChops.subtract(
        ImageChops.lighter(ImageChops.lighter(r, g), b),
        ImageChops.darker(ImageChops.darker(r, g), b),
    )
    return chroma.point(lambda c: 255 if c <= 24 else 0 if c >= 56 else (56 - c) * 255 // 32)


def render_ios18_dark(app: str) -> Image.Image:
    src = Image.open(PACK_DIR / f"ios18_{app}{fetch_icons.ICON_SUFFIX}").convert("RGBA")
    mask = fetch_icons._squircle_mask(SIZE)
    rgb = src.convert("RGB")
    tile_image, tile = _tile_model(rgb, mask)
    r, g, b = ImageChops.difference(rgb, tile_image).split()
    distance = ImageChops.lighter(ImageChops.lighter(r, g), b)
    key = distance.point(lambda v: 0 if v < 24 else 255 if v > 64 else (v - 24) * 255 // 40)
    # Stay clear of the App Store art's own rim and white corners.
    key = ImageChops.multiply(key, mask.filter(ImageFilter.MinFilter(9)))
    foreground = rgb
    luma = rgb.convert("L")
    if app in INK_TURNS_LIGHT:
        # White turns black and black turns white; colored marks keep their color.
        flipped = luma.point(lambda v: min(255, int((255 - v) * 1.25)))
        foreground = Image.composite(Image.merge("RGB", (flipped,) * 3), rgb, _achromatic(rgb))
    elif _saturation(tile) > 0.3:
        # White or black marks on a colored tile take the tile's colors, its
        # gradient included, lifted so a dark tile color still reads on black.
        lift = min(3.0, 120 / max(_luma(tile), 1.0))
        ink = tile_image.point(lambda v: min(255, int(v * lift))) if lift > 1 else tile_image
        light = luma.point(lambda v: min(255, int(max(v, 255 - v) * 1.08)))
        tinted = ImageChops.multiply(ink, Image.merge("RGB", (light,) * 3))
        foreground = Image.composite(tinted, rgb, _achromatic(rgb))
    out = _gradient((48, 48, 52), (12, 12, 14))
    layer = foreground.convert("RGBA")
    layer.putalpha(key)
    out.alpha_composite(layer)
    out.putalpha(mask)
    return out


def render_ios18_tinted(app: str) -> Image.Image:
    out = _gradient((44, 44, 48), (14, 14, 16))
    ink = _gradient(_lighten(TINT, 1.12, 18), tuple(int(c * 0.82) for c in TINT))  # type: ignore[arg-type]
    ink.putalpha(vector_coverage(mono_file(f"ios18_{app}")))
    out.alpha_composite(ink)
    out.putalpha(fetch_icons._squircle_mask(SIZE))
    return out


def render_ios26_clear(app: str) -> Image.Image:
    mask = fetch_icons._squircle_mask(SIZE)
    out = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    glass = _gradient((236, 240, 246), (196, 204, 216))
    glass.putalpha(fetch_icons._alpha_scaled(mask, 0.42))
    out.alpha_composite(glass)
    coverage = vector_coverage(mono_file(f"ios26_lg_{app}"))
    # A soft dark edge under the white glyph keeps it readable on a light
    # wallpaper, where the frosted glass around it is nearly white too.
    shadow = Image.new("RGBA", (SIZE, SIZE), (16, 20, 28, 0))
    edge = coverage.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(1.5))
    shadow.putalpha(ImageChops.multiply(edge, mask).point(lambda v: int(v * 0.85)))
    out.alpha_composite(shadow)
    ink = _gradient((255, 255, 255), (232, 238, 246))
    ink.putalpha(coverage)
    out.alpha_composite(ink)
    out.alpha_composite(_glass_rim())
    return out


def render_ios26_tinted(app: str) -> Image.Image:
    mask = fetch_icons._squircle_mask(SIZE)
    out = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    glass = _gradient((70, 58, 36), (26, 22, 16))
    glass.putalpha(fetch_icons._alpha_scaled(mask, 0.78))
    out.alpha_composite(glass)
    ink = _gradient(_lighten(TINT, 1.1, 20), TINT)
    ink.putalpha(vector_coverage(mono_file(f"ios26_lg_{app}")))
    out.alpha_composite(ink)
    out.alpha_composite(_glass_rim())
    return out


RENDERERS: dict[str, Callable[[str], Image.Image]] = {
    "ios18dark": render_ios18_dark,
    "ios18tint": render_ios18_tinted,
    "ios26clear": render_ios26_clear,
    "ios26tint": render_ios26_tinted,
}
assert set(RENDERERS) == set(fetch_icons.APPEARANCE_SETS), "keep RENDERERS and APPEARANCE_SETS in step"


def base_apps() -> list[str]:
    """Every app the iOS 18 set draws, without calendar days or live clocks."""
    return sorted(
        path.stem.removeprefix("ios18_")
        for path in PACK_DIR.glob(f"ios18_*{fetch_icons.ICON_SUFFIX}")
        if not DYNAMIC_VARIANT_RE.search(path.stem)
    )


def _same_pixels(a: Image.Image, b: Image.Image) -> bool:
    a, b = a.convert("RGBA"), b.convert("RGBA")
    return a.size == b.size and ImageChops.difference(a, b).getbbox() is None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--set", action="append", choices=sorted(RENDERERS),
                        help="render only this set (repeatable)")
    parser.add_argument("--check", action="store_true",
                        help="render in memory and fail if a shipped icon differs")
    args = parser.parse_args(argv)

    apps = base_apps()
    if not apps:
        print("gen_appearances: no ios18_* icons in drawable-xxxhdpi/", file=sys.stderr)
        return 1
    stale: list[str] = []
    written = 0
    for name in args.set or sorted(RENDERERS):
        render = RENDERERS[name]
        for app in apps:
            image = render(app)
            target = PACK_DIR / f"{name}_{app}{fetch_icons.ICON_SUFFIX}"
            if args.check:
                if not target.exists() or not _same_pixels(Image.open(target), image):
                    stale.append(target.stem)
                continue
            fetch_icons._save_icon(image, target)
            written += 1
        print(f"{name}: {len(apps)} icons")
    if args.check:
        if stale:
            print(f"gen_appearances: {len(stale)} stale icon(s): {', '.join(stale[:8])}", file=sys.stderr)
            return 1
        print("gen_appearances: OK")
        return 0
    print(f"gen_appearances: wrote {written} icons")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
