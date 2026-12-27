#!/usr/bin/env python3
"""validate_drawables.py — local validator for raster icon and vector drawable assets.

Checks:
  1. Every icon in drawable-xxxhdpi/ is exactly 192x192 pixels.
  2. Every icon is a lossless WebP (RIFF/WEBP header with a VP8L bitstream).
     A PNG left there fails with a pointer to `fetch_icons.py --convert-png`.
  3. Every icon is under the size budget (200 KB).
  4. Every vector drawable in drawable/ parses as valid XML.
  5. Every item in drawable.xml has a corresponding file on disk.
  6. iOS 26 Liquid Glass icons use clipped squircle corners and opaque centers.
  7. Glyph-only variants exist for vector monochrome sources and stay vector,
     and every values/ drawable alias (mono_aliases.xml, glyph_aliases.xml)
     points at a shared file whose name no file also uses.
  8. Every icon_pack.xml Previews filter has a non-empty array of shipped drawables.
  9. Lawnchair's grayscale_icon_map.xml points every package at an existing
     @drawable/*_mono vector or alias, and every package is one appfilter.xml maps.
 10. Every appfilter <calendar> prefix has all 31 day drawables, keeps its
     static <item> fallback, and its day art stays out of drawable.xml.
 11. Every appfilter <dynamic-clock> names an adaptive icon whose foreground
     and monochrome layer indexes are <rotate> hands turning at Lawnchair's
     rate from the tag's default time, and some <item> uses it.

Exit 0 on success, 1 on any failure.
"""
from __future__ import annotations

import json
import hashlib
import os
import struct
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vector_aliases  # noqa: E402

REPO_ROOT     = Path(__file__).resolve().parents[1]
RES_ROOT      = REPO_ROOT / "app/src/main/res"
ASSETS_DIR    = REPO_ROOT / "app/src/main/assets"
HDPI_DIR      = REPO_ROOT / "app/src/main/res/drawable-xxxhdpi"
VEC_DIR       = REPO_ROOT / "app/src/main/res/drawable"
DRAWABLE_XML  = REPO_ROOT / "app/src/main/res/xml/drawable.xml"
ICON_PACK_XML = REPO_ROOT / "app/src/main/res/values/icon_pack.xml"
THEME_RESOURCES_XML = REPO_ROOT / "app/src/main/res/xml/theme_resources.xml"
ANDROID_MANIFEST = REPO_ROOT / "app/src/main/AndroidManifest.xml"
WALLPAPERS_XML = REPO_ROOT / "app/src/main/res/values/wallpapers.xml"
FRAMES_SETUP_XML = REPO_ROOT / "app/src/main/res/values/frames_setup.xml"
PROVENANCE_JSON = ASSETS_DIR / "icon_provenance.json"
APPFILTER_XML = REPO_ROOT / "app/src/main/res/xml/appfilter.xml"
GRAYSCALE_ICON_MAP_XML = REPO_ROOT / "app/src/main/res/xml/grayscale_icon_map.xml"
RAW_GITHUB_PREFIX = "https://raw.githubusercontent.com/SysAdminDoc/iOSIconPack/master/"

EXPECTED_SIZE = 192          # px
MAX_FILE_KB   = 200          # KB

# Corner region checked for squircle transparency (pixels from each corner)
SQUIRCLE_CORNER_REGION = 15   # px
SQUIRCLE_MAX_OPAQUE    = 5    # max opaque pixels allowed in each corner before warning
SQUIRCLE_CHECK_MAX_FILES = int(os.getenv("IOSICONS_SQUIRCLE_CHECK_MAX", "120"))

RASTER_SUFFIXES = (".webp", ".png")

# Launcher/system drawables in drawable/ that aren't icon-pack artwork
_VEC_SKIP_PREFIXES = ("ic_launcher", "ic_", "background", "foreground", "ic_muzei")
_ANDROID_NS = "{http://schemas.android.com/apk/res/android}"
_GLYPH_SOURCE_PREFIXES = (
    "ios14_",
    "ios15_",
    "ios16_",
    "ios17_",
    "ios18_",
    "ios18dark_",
    "ios18tint_",
    "ios26_lg_",
    "ios26clear_",
    "ios26tint_",
    "ios27_",
    "tp_",
)
_THEMED_BACKGROUND_BY_PREFIX = {
    "ios14_": "@color/ios14_themed_icon_background",
    "ios15_": "@color/ios15_themed_icon_background",
    "ios16_": "@color/ios16_themed_icon_background",
    "ios17_": "@color/ios17_themed_icon_background",
    "ios18_": "@color/ios18_themed_icon_background",
    "ios18dark_": "@color/ios18dark_themed_icon_background",
    "ios18tint_": "@color/ios18tint_themed_icon_background",
    "ios26_lg_": "@color/ios26_liquid_glass_themed_icon_background",
    "ios26clear_": "@color/ios26clear_themed_icon_background",
    "ios26tint_": "@color/ios26tint_themed_icon_background",
    "ios27_": "@color/ios27_themed_icon_background",
    "tp_": "@color/third_party_themed_icon_background",
}


def _icon_paths(directory: Path = HDPI_DIR, pattern: str = "*") -> list[Path]:
    return sorted(
        path for path in directory.glob(pattern)
        if path.is_file() and path.suffix.lower() in RASTER_SUFFIXES
    )


def _webp_lossless_dimensions(data: bytes) -> tuple[int, int]:
    """Return (width, height) of a lossless WebP, or raise ValueError.

    Lossy WebP (a VP8 bitstream) is refused: it would change icon pixels.
    """
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise ValueError("not a WebP (bad RIFF/WEBP header)")
    offset = 12
    while offset + 8 <= len(data):
        fourcc = data[offset:offset + 4]
        size = struct.unpack("<I", data[offset + 4:offset + 8])[0]
        body = data[offset + 8:offset + 8 + size]
        if fourcc == b"VP8L":
            if len(body) < 5 or body[0] != 0x2F:
                raise ValueError("VP8L chunk has a bad signature")
            bits = struct.unpack("<I", body[1:5])[0]
            return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
        if fourcc == b"VP8 ":
            raise ValueError("lossy WebP; icons must be lossless (VP8L)")
        offset += 8 + size + (size & 1)
    raise ValueError("no VP8L bitstream found")


def check_pngs() -> list[str]:
    errors: list[str] = []
    for path in _icon_paths():
        size_kb = path.stat().st_size / 1024
        if path.suffix.lower() == ".png":
            errors.append(
                f"  PNG ICON     {path.name}: shipped icons are lossless WebP; "
                "run `python fetch_icons.py --convert-png`"
            )
            continue
        try:
            data = path.read_bytes()
            w, h = _webp_lossless_dimensions(data)
        except (ValueError, OSError) as exc:
            errors.append(f"  INVALID WEBP {path.name}: {exc}")
            continue

        if w != EXPECTED_SIZE or h != EXPECTED_SIZE:
            errors.append(
                f"  WRONG SIZE   {path.name}: {w}x{h} (expected {EXPECTED_SIZE}x{EXPECTED_SIZE})"
            )
        if size_kb > MAX_FILE_KB:
            errors.append(
                f"  TOO LARGE    {path.name}: {size_kb:.1f} KB (budget {MAX_FILE_KB} KB)"
            )
    return errors


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


# Eras and icon sets by drawable prefix (`<era>_<app>`).
_PNG_SET_ERAS = (
    "ios27", "ios26_lg", "ios26clear", "ios26tint", "tp", "ios18dark", "ios18tint", "ios18", "ios17", "ios16", "ios15", "ios14",
)
# Sets drawn with the Liquid Glass material (fetch_icons.GLASS_ERAS).
_GLASS_ERAS = ("ios26_lg", "ios27")


def _png_era(name: str) -> str:
    for era in _PNG_SET_ERAS:
        if name.startswith(f"{era}_"):
            return era
    return ""


def check_png_provenance() -> tuple[list[str], int]:
    errors: list[str] = []
    if not PROVENANCE_JSON.exists():
        return [f"  MISSING PROVENANCE  {PROVENANCE_JSON.relative_to(REPO_ROOT)}"], 0
    try:
        manifest = json.loads(PROVENANCE_JSON.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return [f"  MALFORMED PROVENANCE  {PROVENANCE_JSON.relative_to(REPO_ROOT)}: {exc}"], 0
    if not isinstance(manifest, dict):
        return [f"  MALFORMED PROVENANCE  {PROVENANCE_JSON.relative_to(REPO_ROOT)}: root must be an object"], 0
    if manifest.get("schema_version") != 1:
        errors.append("  PROVENANCE SCHEMA  icon_provenance.json schema_version must be 1")
    entries = manifest.get("entries")
    if not isinstance(entries, dict):
        return errors + ["  MALFORMED PROVENANCE  icon_provenance.json entries must be an object"], 0

    pngs = {
        path.stem: path
        for path in _icon_paths()
        if path.stem.startswith(("ios", "tp_"))
    }
    for name, path in pngs.items():
        entry = entries.get(name)
        if not isinstance(entry, dict):
            errors.append(f"  MISSING PROVENANCE  {name}")
            continue
        expected_file = path.relative_to(REPO_ROOT).as_posix()
        if entry.get("file") != expected_file:
            errors.append(f"  PROVENANCE FILE  {name}: {entry.get('file')!r} != {expected_file!r}")
        if entry.get("sha256") != _sha256_file(path):
            errors.append(f"  PROVENANCE HASH  {name}: sha256 does not match shipped icon")
        for field in ("provider", "source_url", "source_query", "source_name", "source_role", "raw_artifact", "license_note"):
            if not str(entry.get(field) or "").strip():
                errors.append(f"  PROVENANCE FIELD  {name}: missing {field}")
        transform = entry.get("transform")
        if not isinstance(transform, dict):
            errors.append(f"  PROVENANCE TRANSFORM  {name}: missing transform object")
            continue
        expected_era = _png_era(name)
        if transform.get("era") != expected_era:
            errors.append(f"  PROVENANCE ERA  {name}: {transform.get('era')!r} != {expected_era!r}")
        if not str(transform.get("resize") or "").strip():
            errors.append(f"  PROVENANCE TRANSFORM  {name}: missing resize")
        grade = transform.get("color_grade")
        if not isinstance(grade, dict):
            errors.append(f"  PROVENANCE TRANSFORM  {name}: missing color_grade")
        if bool(transform.get("liquid_glass_material")) != (expected_era in _GLASS_ERAS):
            errors.append(f"  PROVENANCE TRANSFORM  {name}: liquid_glass_material does not match era")

    stale = sorted(set(entries) - set(pngs))
    for name in stale:
        errors.append(f"  STALE PROVENANCE  {name} has no shipped icon")
    if manifest.get("entry_count") != len(entries):
        errors.append("  PROVENANCE COUNT  entry_count does not match entries length")
    return errors, len(entries)


def check_vectors() -> list[str]:
    errors: list[str] = []
    for path in sorted(VEC_DIR.glob("*.xml")):
        if any(path.stem.startswith(p) for p in _VEC_SKIP_PREFIXES):
            continue
        try:
            ET.parse(path)
        except ET.ParseError as exc:
            errors.append(f"  MALFORMED XML  {path.name}: {exc}")
    return errors


def _collect_drawables() -> set[str]:
    drawables: set[str] = set()
    for path in VEC_DIR.glob("*.xml"):
        drawables.add(path.stem)
    for path in (REPO_ROOT / "app/src/main/res").glob("drawable-*/*"):
        if path.is_file() and path.suffix.lower() in {".png", ".webp", ".jpg", ".jpeg"}:
            drawables.add(path.stem)
    return drawables


def check_drawable_files() -> list[str]:
    """Ensure every item in drawable.xml has a raster icon or vector on disk."""
    errors: list[str] = []
    try:
        tree = ET.parse(DRAWABLE_XML)
    except ET.ParseError as exc:
        return [f"  MALFORMED drawable.xml: {exc}"]

    drawables = _collect_drawables()
    for item in tree.iter("item"):
        name = item.get("drawable", "")
        if not name:
            continue
        if name not in drawables:
            errors.append(f"  MISSING FILE  drawable.xml references '{name}' but no icon/vector found")
    return errors


def check_icon_filters(path: Path = ICON_PACK_XML, drawables: set[str] | None = None) -> list[str]:
    """Every Previews filter needs a non-empty array of shipped drawables.

    Blueprint builds one Previews category per `icon_filters` entry from the
    string-array of the same name, so an empty or missing array shows users an
    empty category.
    """
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError) as exc:
        return [f"  MALFORMED icon_pack.xml: {exc}"]
    arrays = {
        node.get("name", ""): [(item.text or "").strip() for item in node.findall("item")]
        for node in root.findall("string-array")
    }
    if drawables is None:
        drawables = _collect_drawables()
    errors: list[str] = []
    filters = arrays.get("icon_filters")
    if not filters:
        return ["  EMPTY FILTER LIST  icon_pack.xml has no icon_filters entries"]
    for name in filters:
        items = arrays.get(name)
        if items is None:
            errors.append(f"  MISSING FILTER ARRAY  icon_filters lists '{name}' but no string-array has that name")
        elif not [item for item in items if item]:
            errors.append(f"  EMPTY FILTER  icon_filters lists '{name}' but its string-array has no items")
        else:
            missing = [item for item in items if item and item not in drawables]
            for item in missing:
                errors.append(f"  MISSING FILE  filter '{name}' lists '{item}' but no PNG/vector found")
    return errors


def _mono_root_counts() -> tuple[int, int, int]:
    vector_count = 0
    bitmap_count = 0
    other_count = 0
    shared = VEC_DIR.glob(f"{vector_aliases.MONO_SHARED_PREFIX}*.xml")
    for path in (*VEC_DIR.glob("*_mono.xml"), *shared):
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError:
            other_count += 1
            continue
        if root.tag == "vector":
            vector_count += 1
        elif root.tag == "bitmap":
            bitmap_count += 1
        else:
            other_count += 1
    return vector_count, bitmap_count, other_count


def _expected_themed_background(name: str) -> str | None:
    for prefix, background in _THEMED_BACKGROUND_BY_PREFIX.items():
        if name.startswith(prefix):
            return background
    return None


def check_themed_backgrounds() -> tuple[list[str], int]:
    errors: list[str] = []
    themed_background_count = 0
    for path in sorted(VEC_DIR.glob("*_themed.xml")):
        name = path.stem.removesuffix("_themed")
        expected = _expected_themed_background(name)
        if expected is None:
            continue
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError:
            continue
        background = root.find("background")
        actual = background.get(f"{_ANDROID_NS}drawable", "") if background is not None else ""
        if actual == expected:
            themed_background_count += 1
            continue
        errors.append(
            f"  WRONG THEMED BG  {path.name}: {actual or '<missing>'} (expected {expected})"
        )
    return errors, themed_background_count


def _tag_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def check_vector_aliases(vec_dir: Path = VEC_DIR) -> tuple[list[str], int]:
    """Every values/ drawable alias points at a file, and no name is both."""
    errors: list[str] = []
    aliases = vector_aliases.load(vec_dir)
    for name, target in sorted(aliases.items()):
        if (vec_dir / f"{name}.xml").exists():
            errors.append(f"  ALIAS CLASH  {name} is both a drawable file and a values/ alias")
        if not (vec_dir / f"{target}.xml").exists():
            errors.append(f"  DANGLING ALIAS  {name} -> @drawable/{target} has no {target}.xml")
    return errors, len(aliases)


def check_glyph_variants() -> tuple[list[str], int]:
    errors: list[str] = []
    expected: set[str] = set()
    aliases = vector_aliases.load(VEC_DIR)
    shared_prefix = vector_aliases.MONO_SHARED_PREFIX

    for name in vector_aliases.names(VEC_DIR, aliases, suffix="_mono"):
        base = name.removesuffix("_mono")
        path = vector_aliases.resolve(VEC_DIR, name, aliases)
        if not base.startswith(_GLYPH_SOURCE_PREFIXES) or path is None:
            continue
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError:
            continue
        if _tag_name(root.tag) == "vector":
            expected.add(f"glyph_{base}")
    shared_glyphs = {
        f"glyph_{path.stem.removeprefix(shared_prefix)}" for path in VEC_DIR.glob(f"{shared_prefix}*.xml")
    }

    glyph_aliases = {name: target for name, target in aliases.items() if name.startswith("glyph_")}
    for name, target in sorted(glyph_aliases.items()):
        mono_target = aliases.get(f"{name.removeprefix('glyph_')}_mono", "")
        if target != f"glyph_{mono_target.removeprefix(shared_prefix)}":
            errors.append(f"  GLYPH ALIAS  {name} -> {target}, but its monochrome layer is {mono_target or 'not an alias'}")

    glyph_files = {path.stem: path for path in sorted(VEC_DIR.glob("glyph_*.xml"))}
    for name in sorted((expected | shared_glyphs) - set(glyph_files) - set(glyph_aliases)):
        errors.append(f"  MISSING GLYPH  {name}")
    for name in sorted(set(glyph_files) - expected - shared_glyphs):
        errors.append(f"  STALE GLYPH  {name}.xml has no vector mono source")
    for name in sorted(set(glyph_aliases) - expected):
        errors.append(f"  STALE GLYPH ALIAS  {name} has no vector mono source")

    for name, path in glyph_files.items():
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError as exc:
            errors.append(f"  MALFORMED GLYPH  {path.name}: {exc}")
            continue
        if _tag_name(root.tag) != "vector":
            errors.append(f"  BAD GLYPH ROOT  {path.name}: root must be <vector>")
            continue
        if any(_tag_name(element.tag) == "bitmap" for element in root.iter()):
            errors.append(f"  BITMAP GLYPH  {path.name}: glyph variants must stay vector-only")
        paths = [element for element in root.iter() if _tag_name(element.tag) == "path"]
        has_border = any(
            element.attrib.get(f"{_ANDROID_NS}strokeColor")
            and element.attrib.get(f"{_ANDROID_NS}fillColor", "").upper() in {
                "#00000000",
                "#00FFFFFF",
            }
            for element in paths
        )
        if not has_border:
            errors.append(f"  BORDERLESS GLYPH  {path.name}: missing transparent border stroke")

    return errors, len(glyph_files)


def _appfilter_packages(appfilter_path: Path) -> set[str]:
    packages: set[str] = set()
    for item in ET.parse(appfilter_path).getroot().iter("item"):
        component = item.get("component") or ""
        if component.startswith("ComponentInfo{") and "/" in component:
            packages.add(component.removeprefix("ComponentInfo{").split("/", 1)[0].strip())
    return packages


def check_grayscale_icon_map(
    map_path: Path = GRAYSCALE_ICON_MAP_XML,
    appfilter_path: Path = APPFILTER_XML,
    vec_dir: Path = VEC_DIR,
) -> tuple[list[str], int]:
    """Lawnchair's themed-icon map: every entry is an existing *_mono vector
    referenced as @drawable/..., and every package is one appfilter maps."""
    label = map_path.name
    if not map_path.exists():
        return [f"  MISSING THEMED MAP  {label} (run `python scripts/icontool.py rebuild`)"], 0
    try:
        root = ET.parse(map_path).getroot()
        packages = _appfilter_packages(appfilter_path)
    except ET.ParseError as exc:
        return [f"  MALFORMED THEMED MAP  {exc}"], 0

    errors: list[str] = []
    seen: set[str] = set()
    count = 0
    aliases = vector_aliases.load(vec_dir)
    for icon in root.iter("icon"):
        count += 1
        package = (icon.get("package") or "").strip()
        drawable = (icon.get("drawable") or "").strip()
        if not package:
            errors.append(f"  THEMED MAP  {label}: <icon> without a package")
            continue
        if package in seen:
            errors.append(f"  THEMED MAP  {label}: {package} is listed twice")
        seen.add(package)
        if package not in packages:
            errors.append(f"  THEMED MAP  {label}: {package} is not mapped in appfilter.xml")
        # Lawnchair reads the attribute with getAttributeResourceValue, so a
        # plain drawable name (no @drawable/) is silently skipped on device.
        name = drawable.removeprefix("@drawable/")
        if not drawable.startswith("@drawable/") or not name.endswith("_mono"):
            errors.append(f"  THEMED MAP  {label}: {package} -> {drawable!r} must be @drawable/<icon>_mono")
        elif vector_aliases.resolve(vec_dir, name, aliases) is None:
            errors.append(f"  THEMED MAP  {label}: {package} -> {drawable} has no {name}.xml or alias")
    if count == 0:
        errors.append(f"  THEMED MAP  {label}: no <icon> entries")
    return errors, count


CALENDAR_DAYS = range(1, 32)


def _drawable_on_disk(name: str, hdpi_dir: Path, vec_dir: Path) -> bool:
    return (vec_dir / f"{name}.xml").exists() or any(
        (hdpi_dir / f"{name}{suffix}").exists() for suffix in RASTER_SUFFIXES
    )


def check_dynamic_icons(
    appfilter_path: Path = APPFILTER_XML,
    drawable_xml_path: Path = DRAWABLE_XML,
    hdpi_dir: Path = HDPI_DIR,
    vec_dir: Path = VEC_DIR,
) -> tuple[list[str], int]:
    """appfilter's <calendar> tags: Lawnchair, Nova and Kvaesitso load
    `<prefix>1` .. `<prefix>31`, so every day must exist; the component keeps
    its static <item> for launchers that ignore <calendar>; day art stays out
    of drawable.xml so the picker shows one Calendar icon."""
    try:
        root = ET.parse(appfilter_path).getroot()
        listed = {
            item.get("drawable") or ""
            for item in ET.parse(drawable_xml_path).getroot().iter("item")
        }
    except ET.ParseError as exc:
        return [f"  MALFORMED XML  {exc}"], 0

    items = {item.get("component") or "": item.get("drawable") or "" for item in root.iter("item")}
    errors: list[str] = []
    prefixes: set[str] = set()
    count = 0
    for calendar in root.iter("calendar"):
        count += 1
        component = calendar.get("component") or ""
        prefix = calendar.get("prefix") or ""
        if not component or not prefix:
            errors.append(f"  CALENDAR  <calendar> needs component and prefix: {calendar.attrib}")
            continue
        if component not in items:
            errors.append(f"  CALENDAR  {component} has no static <item> fallback")
        elif items[component] != prefix.removesuffix("_"):
            errors.append(
                f"  CALENDAR  {component}: prefix {prefix!r} does not match its <item> "
                f"drawable {items[component]!r}"
            )
        prefixes.add(prefix)
    for prefix in sorted(prefixes):
        missing = [
            day for day in CALENDAR_DAYS
            if not _drawable_on_disk(f"{prefix}{day}", hdpi_dir, vec_dir)
        ]
        if missing:
            errors.append(f"  CALENDAR  {prefix}N missing day(s) {missing}")
        in_picker = sorted(f"{prefix}{day}" for day in CALENDAR_DAYS if f"{prefix}{day}" in listed)
        if in_picker:
            errors.append(f"  CALENDAR  day art listed in drawable.xml: {', '.join(in_picker)}")
    return errors, count


# Lawnchair's level scale: the hour layer turns once per 720 levels, the minute
# layer once per 60 and the second layer once per 600, out of 10000.
CLOCK_HANDS = {
    "hour": {"span": 5000.0, "unit": 30.0, "units": 12},
    "minute": {"span": 60000.0, "unit": 6.0, "units": 60},
    "second": {"span": 6000.0, "unit": 6.0, "units": 60},
}


def _clock_layers(root: ET.Element, slot: str) -> list[ET.Element] | None:
    holder = root.find(slot)
    layers = holder.find("layer-list") if holder is not None else None
    return layers.findall("item") if layers is not None else None


def _clock_hand_errors(label: str, items: list[ET.Element], clock: ET.Element) -> list[str]:
    errors: list[str] = []
    for hand, spec in CLOCK_HANDS.items():
        index = clock.get(f"{hand}LayerIndex", "")
        default = clock.get(f"default{hand.title()}", "")
        if not index.isdigit() or not default.isdigit():
            errors.append(f"  CLOCK  {label}: {hand}LayerIndex and default{hand.title()} must be numbers")
            continue
        if int(index) >= len(items):
            errors.append(f"  CLOCK  {label}: {hand}LayerIndex {index} is past the last layer")
            continue
        rotate = items[int(index)].find("rotate")
        if rotate is None:
            errors.append(f"  CLOCK  {label}: layer {index} ({hand}) is not a <rotate>")
            continue
        start = float(rotate.get(f"{_ANDROID_NS}fromDegrees", "0"))
        span = float(rotate.get(f"{_ANDROID_NS}toDegrees", "0")) - start
        if span != spec["span"]:
            errors.append(f"  CLOCK  {label}: {hand} layer turns {span:g} degrees, needs {spec['span']:g}")
        if round(start / spec["unit"]) % spec["units"] != int(default) or start % spec["unit"]:
            errors.append(
                f"  CLOCK  {label}: {hand} fromDegrees {start:g} does not show default{hand.title()} {default}"
            )
        for pivot in ("pivotX", "pivotY"):
            if rotate.get(f"{_ANDROID_NS}{pivot}") != "50%":
                errors.append(f"  CLOCK  {label}: {hand} layer needs android:{pivot}=\"50%\"")
    return errors


def check_dynamic_clocks(
    appfilter_path: Path = APPFILTER_XML,
    drawable_xml_path: Path = DRAWABLE_XML,
    vec_dir: Path = VEC_DIR,
) -> tuple[list[str], int]:
    """appfilter's <dynamic-clock> tags: Lawnchair and Kvaesitso tick the hands
    of an adaptive icon whose foreground (and monochrome) layer-list holds a
    <rotate> per hand at the tag's layer indexes, and only for components whose
    <item> uses that drawable. The live clock stays out of drawable.xml."""
    try:
        root = ET.parse(appfilter_path).getroot()
        listed = {
            item.get("drawable") or ""
            for item in ET.parse(drawable_xml_path).getroot().iter("item")
        }
    except ET.ParseError as exc:
        return [f"  MALFORMED XML  {exc}"], 0

    mapped = {item.get("drawable") or "" for item in root.iter("item")}
    errors: list[str] = []
    count = 0
    for clock in root.iter("dynamic-clock"):
        count += 1
        drawable = clock.get("drawable") or ""
        path = vec_dir / f"{drawable}.xml"
        if not path.exists():
            errors.append(f"  CLOCK  <dynamic-clock> drawable {drawable!r} has no {path.name}")
            continue
        if drawable not in mapped:
            errors.append(f"  CLOCK  {drawable}: no <item> uses it, so no app gets the live clock")
        if drawable in listed:
            errors.append(f"  CLOCK  {drawable}: live clock listed in drawable.xml")
        try:
            icon = ET.parse(path).getroot()
        except ET.ParseError as exc:
            errors.append(f"  CLOCK  {path.name}: {exc}")
            continue
        foreground = _clock_layers(icon, "foreground")
        if icon.tag != "adaptive-icon" or foreground is None:
            errors.append(f"  CLOCK  {path.name}: needs an <adaptive-icon> with a <layer-list> foreground")
            continue
        errors.extend(_clock_hand_errors(path.name, foreground, clock))
        monochrome = _clock_layers(icon, "monochrome")
        if monochrome is not None:
            errors.extend(_clock_hand_errors(f"{path.name} monochrome", monochrome, clock))
    return errors, count


def _resource_name(value: str) -> str:
    return value.strip().removeprefix("@").split("/")[-1]


def _resource_exists(name: str) -> bool:
    if not name:
        return False
    for family in ("drawable*", "mipmap*"):
        for path in RES_ROOT.glob(f"{family}/*"):
            if path.is_file() and path.stem == name:
                return True
    return False


def _wallpaper_item_count() -> int:
    if not WALLPAPERS_XML.exists():
        return 0
    try:
        root = ET.parse(WALLPAPERS_XML).getroot()
    except ET.ParseError:
        return 0
    count = 0
    for string in root.iter("string"):
        if string.get("name") == "json_url" and (string.text or "").strip():
            count += 1
    for array in root.iter("string-array"):
        if array.get("name") == "wallpapers_json_urls":
            count += sum(1 for item in array.iter("item") if (item.text or "").strip())
    return count


def _frames_wallpaper_json_url() -> str:
    if not WALLPAPERS_XML.exists():
        return ""
    try:
        root = ET.parse(WALLPAPERS_XML).getroot()
    except ET.ParseError:
        return ""
    for string in root.iter("string"):
        if string.get("name") == "json_url":
            return (string.text or "").strip()
    return ""


def _wallpaper_json_urls() -> list[str]:
    if not WALLPAPERS_XML.exists():
        return []
    try:
        root = ET.parse(WALLPAPERS_XML).getroot()
    except ET.ParseError:
        return []
    urls: list[str] = []
    frames_url = _frames_wallpaper_json_url()
    if frames_url:
        urls.append(frames_url)
    for array in root.iter("string-array"):
        if array.get("name") == "wallpapers_json_urls":
            urls.extend((item.text or "").strip() for item in array.iter("item") if (item.text or "").strip())
    return list(dict.fromkeys(urls))


def _wallpapers_section_enabled() -> bool:
    if not FRAMES_SETUP_XML.exists():
        return False
    try:
        root = ET.parse(FRAMES_SETUP_XML).getroot()
    except ET.ParseError:
        return False
    for item in root.iter("bool"):
        if item.get("name") == "show_wallpapers_section":
            return (item.text or "").strip().lower() == "true"
    return False


def _asset_path_from_url(url: str) -> Path | None:
    prefix = "file:///android_asset/"
    if url.startswith(prefix):
        return ASSETS_DIR / url.removeprefix(prefix)
    if url.startswith(RAW_GITHUB_PREFIX):
        return REPO_ROOT / url.removeprefix(RAW_GITHUB_PREFIX)
    return None


def check_wallpaper_assets() -> list[str]:
    errors: list[str] = []
    urls = _wallpaper_json_urls()
    if _wallpapers_section_enabled() and not _frames_wallpaper_json_url():
        errors.append("  EMPTY WALLPAPER SURFACE  wallpapers section is enabled but Frames json_url is empty")
        return errors
    if _wallpapers_section_enabled() and not urls:
        errors.append("  EMPTY WALLPAPER SURFACE  wallpapers section is enabled but no wallpaper JSON URL is configured")
        return errors

    for url in urls:
        path = _asset_path_from_url(url)
        if path is None:
            continue
        if not path.exists():
            errors.append(f"  MISSING WALLPAPER JSON  {url}")
            continue
        try:
            entries = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"  MALFORMED WALLPAPER JSON  {path.relative_to(REPO_ROOT)}: {exc}")
            continue
        if not isinstance(entries, list) or not entries:
            errors.append(f"  EMPTY WALLPAPER JSON  {path.relative_to(REPO_ROOT)}")
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                errors.append(f"  MALFORMED WALLPAPER ENTRY  {path.relative_to(REPO_ROOT)} contains a non-object entry")
                continue
            name = str(entry.get("name") or "<unnamed>")
            for field in ("url", "thumbnail", "size", "dimensions", "copyright"):
                if field not in entry:
                    errors.append(f"  WALLPAPER METADATA  {name}: missing {field}")
            full_path = _asset_path_from_url(str(entry.get("url", "")))
            thumb_path = _asset_path_from_url(str(entry.get("thumbnail", "")))
            for label, asset in (("url", full_path), ("thumbnail", thumb_path)):
                if asset is None:
                    errors.append(f"  WALLPAPER ASSET  {name}: {label} is not a supported asset URL")
                    continue
                if not asset.exists():
                    errors.append(f"  WALLPAPER ASSET  {name}: missing {asset.relative_to(REPO_ROOT)}")
            if full_path and full_path.exists() and entry.get("size") != full_path.stat().st_size:
                errors.append(f"  WALLPAPER METADATA  {name}: size does not match file")
            if full_path and full_path.exists() and thumb_path and thumb_path.exists():
                try:
                    from PIL import Image  # type: ignore

                    with Image.open(full_path) as full_image:
                        expected = f"{full_image.size[0]} x {full_image.size[1]} px"
                        if entry.get("dimensions") != expected:
                            errors.append(f"  WALLPAPER METADATA  {name}: dimensions should be '{expected}'")
                    with Image.open(thumb_path) as thumb_image:
                        if thumb_image.size[0] > 480 or thumb_image.size[1] > 960:
                            errors.append(f"  WALLPAPER THUMBNAIL  {name}: thumbnail is too large at {thumb_image.size}")
                except Exception as exc:
                    errors.append(f"  WALLPAPER ASSET  {name}: cannot inspect image dimensions ({exc})")
    return errors


def check_launcher_resources() -> list[str]:
    errors: list[str] = []
    if THEME_RESOURCES_XML.exists():
        try:
            root = ET.parse(THEME_RESOURCES_XML).getroot()
        except ET.ParseError as exc:
            return [f"  MALFORMED theme_resources.xml: {exc}"]
        for node in root.iter():
            for attr in ("image", "image1", "image2", "selector"):
                raw = node.get(attr, "")
                if not raw:
                    continue
                name = _resource_name(raw)
                if not _resource_exists(name):
                    errors.append(
                        f"  MISSING LAUNCHER RESOURCE  theme_resources.xml <{node.tag}> {attr}='{raw}'"
                    )

    manifest = ANDROID_MANIFEST.read_text(encoding="utf-8") if ANDROID_MANIFEST.exists() else ""
    advertises_wallpapers = any(
        marker in manifest
        for marker in (
            "android.intent.action.SET_WALLPAPER",
            "android.intent.action.GET_CONTENT",
            "com.google.android.apps.muzei.api.MuzeiArtProvider",
        )
    )
    if advertises_wallpapers and _wallpaper_item_count() == 0:
        errors.append("  EMPTY WALLPAPER SURFACE  manifest advertises wallpapers but wallpapers_json_urls is empty")

    return errors


def check_liquid_glass_masks() -> list[str]:
    errors: list[str] = []
    for path in (p for era in _GLASS_ERAS for p in _icon_paths(pattern=f"{era}_*")):
        try:
            from PIL import Image  # type: ignore

            img = Image.open(path).convert("RGBA")
        except Exception as exc:
            errors.append(f"  LIQUID GLASS MASK  {path.name}: cannot inspect alpha ({exc})")
            continue

        w, h = img.size
        corners = (
            img.getpixel((0, 0))[3],
            img.getpixel((w - 1, 0))[3],
            img.getpixel((0, h - 1))[3],
            img.getpixel((w - 1, h - 1))[3],
        )
        if any(alpha > 12 for alpha in corners):
            errors.append(
                f"  LIQUID GLASS MASK  {path.name}: corners are not clipped transparent"
            )
        if img.getpixel((w // 2, h // 2))[3] < 220:
            errors.append(
                f"  LIQUID GLASS MASK  {path.name}: center is not opaque enough"
            )
    return errors


def check_squircle_corners() -> tuple[list[str], str | None]:
    """Warn if any icon has too many opaque pixels in its four corner regions."""
    try:
        from PIL import Image  # type: ignore
    except ImportError:
        return [], None

    pngs = _icon_paths()
    if (
        len(pngs) > SQUIRCLE_CHECK_MAX_FILES
        and os.getenv("IOSICONS_FULL_SQUIRCLE_CHECK") != "1"
    ):
        return [], (
            f"squircle check skipped for {len(pngs)} icons "
            f"(set IOSICONS_FULL_SQUIRCLE_CHECK=1 for full warning scan)"
        )

    warnings: list[str] = []
    r = SQUIRCLE_CORNER_REGION
    for path in pngs:
        try:
            img = Image.open(path).convert("RGBA")
        except Exception:
            continue

        w, h = img.size
        corners = [
            img.crop((0, 0, r, r)),
            img.crop((w - r, 0, w, r)),
            img.crop((0, h - r, r, h)),
            img.crop((w - r, h - r, w, h)),
        ]
        labels = ["top-left", "top-right", "bottom-left", "bottom-right"]
        for region, label in zip(corners, labels):
            opaque = sum(1 for px in region.getdata() if px[3] > 10)
            if opaque > SQUIRCLE_MAX_OPAQUE:
                warnings.append(
                    f"  WARN squircle  {path.name}: {opaque} opaque px in {label} corner"
                )
    return warnings, None

def main() -> int:
    all_errors: list[str] = []

    png_errors = check_pngs()
    provenance_errors, provenance_count = check_png_provenance()
    vec_errors = check_vectors()
    file_errors = check_drawable_files()
    filter_errors = check_icon_filters()
    themed_errors, themed_background_count = check_themed_backgrounds()
    alias_errors, alias_count = check_vector_aliases()
    glyph_errors, glyph_count = check_glyph_variants()
    themed_map_errors, themed_map_count = check_grayscale_icon_map()
    dynamic_errors, calendar_count = check_dynamic_icons()
    clock_errors, clock_count = check_dynamic_clocks()
    wallpaper_errors = check_wallpaper_assets()
    launcher_errors = check_launcher_resources()
    liquid_glass_errors = check_liquid_glass_masks()
    squircle_warnings, squircle_note = check_squircle_corners()

    png_count = len(_icon_paths())
    vec_count = sum(
        1 for f in VEC_DIR.glob("*.xml")
        if not any(f.stem.startswith(p) for p in _VEC_SKIP_PREFIXES)
        and not f.stem.endswith("_dynamic")  # live clocks, counted below
    )
    mono_count = sum(1 for _ in VEC_DIR.glob("*_mono.xml")) + sum(
        1 for _ in VEC_DIR.glob(f"{vector_aliases.MONO_SHARED_PREFIX}*.xml")
    )
    themed_count = sum(1 for _ in VEC_DIR.glob("*_themed.xml"))
    pure_vec_count = vec_count - mono_count - themed_count - glyph_count
    mono_vector_count, mono_bitmap_count, mono_other_count = _mono_root_counts()

    all_errors.extend(png_errors)
    all_errors.extend(provenance_errors)
    all_errors.extend(vec_errors)
    all_errors.extend(file_errors)
    all_errors.extend(filter_errors)
    all_errors.extend(themed_errors)
    all_errors.extend(alias_errors)
    all_errors.extend(glyph_errors)
    all_errors.extend(themed_map_errors)
    all_errors.extend(dynamic_errors)
    all_errors.extend(clock_errors)
    all_errors.extend(wallpaper_errors)
    all_errors.extend(launcher_errors)
    all_errors.extend(liquid_glass_errors)

    if all_errors:
        print(f"validate_drawables.py: FAILED ({len(all_errors)} error(s))", file=sys.stderr)
        for err in all_errors:
            print(err, file=sys.stderr)
        return 1

    print(
        f"validate_drawables.py: OK "
        f"({png_count} lossless WebP icons at {EXPECTED_SIZE}x{EXPECTED_SIZE}px, "
        f"{pure_vec_count} catalog vector(s), "
        f"{mono_vector_count} monochrome vector(s), "
        f"{mono_bitmap_count} bitmap mono fallback(s), "
        f"{mono_other_count} other mono XML(s), "
        f"{glyph_count} transparent glyph variant(s), "
        f"{alias_count} drawable alias(es), "
        f"{themed_count} themed wrapper(s), "
        f"{themed_background_count} era background(s), "
        f"{themed_map_count} Lawnchair themed-map package(s), "
        f"{calendar_count} dynamic calendar component(s), "
        f"{clock_count} dynamic clock(s), "
        f"{provenance_count} provenance record(s))"
    )
    if squircle_warnings:
        affected = len({w.split()[2] for w in squircle_warnings})
        total_pngs = len(_icon_paths())
        print(
            f"  squircle check: {affected}/{total_pngs} icons have opaque corners "
            "(expected for Apple-sourced icons; launcher applies squircle mask at runtime)"
        )
    elif squircle_note:
        print(f"  {squircle_note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
