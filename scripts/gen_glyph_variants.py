#!/usr/bin/env python3
"""Generate transparent glyph-only catalog variants from monochrome vectors.

Each shared monochrome shape (drawable/mono_<shape>.xml) gets one
drawable/glyph_<shape>.xml, and every icon's old glyph_<name> is an alias for
it in values/glyph_aliases.xml (see vector_aliases.py). A per-icon vector
<name>_mono.xml still gets its own glyph_<name>.xml.

Glyphs are white, so each white path and the border is drawn over a soft
dark outline. That keeps them readable on the light dashboard and on light
wallpapers; tests/test_tint_contrast.py holds every edge to 3:1.
"""
from __future__ import annotations

import argparse
import html
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vector_aliases  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
DRAWABLE_DIR = REPO_ROOT / "app" / "src" / "main" / "res" / "drawable"
VALUES_DIR = vector_aliases.values_dir_for(DRAWABLE_DIR)

ANDROID_URI = "http://schemas.android.com/apk/res/android"
ANDROID_NS = f"{{{ANDROID_URI}}}"

SOURCE_PREFIXES = (
    "ios27_",
    "ios26_lg_",
    "ios26clear_",
    "ios26tint_",
    "ios18dark_",
    "ios18tint_",
    "ios18_",
    "ios17_",
    "ios16_",
    "ios15_",
    "ios14_",
    "tp_",
)

BORDER_PATH = (
    "M96,8 C132,8 151,8 168,24 "
    "C184,41 184,60 184,96 "
    "C184,132 184,151 168,168 "
    "C151,184 132,184 96,184 "
    "C60,184 41,184 24,168 "
    "C8,151 8,132 8,96 "
    "C8,60 8,41 24,24 "
    "C41,8 60,8 96,8 Z"
)
BORDER_WIDTH = 5

HALO_COLOR = "#B3000000"
# How far the outline reaches past each white edge, in viewport units.
HALO_SPREAD = 3


def _android_attr(name: str) -> str:
    return f"{ANDROID_NS}{name}"


def _tag_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _source_mono_files() -> list[Path]:
    files: list[Path] = []
    for path in sorted(DRAWABLE_DIR.glob("*_mono.xml")):
        base = path.stem.removesuffix("_mono")
        if base.startswith(SOURCE_PREFIXES):
            files.append(path)
    return files


def _glyph_sources() -> tuple[list[tuple[str, Path]], dict[str, str]]:
    """(glyph name, monochrome source file) pairs, and glyph alias -> shared glyph name."""
    shared = vector_aliases.MONO_SHARED_PREFIX
    sources = [
        (f"glyph_{path.stem.removeprefix(shared)}", path)
        for path in sorted(DRAWABLE_DIR.glob(f"{shared}*.xml"))
    ]
    sources.extend((f"glyph_{path.stem.removesuffix('_mono')}", path) for path in _source_mono_files())
    aliases = {
        f"glyph_{alias.removesuffix('_mono')}": f"glyph_{target.removeprefix(shared)}"
        for alias, target in vector_aliases.load(DRAWABLE_DIR, (vector_aliases.MONO_ALIASES,)).items()
        if alias.removesuffix("_mono").startswith(SOURCE_PREFIXES) and target.startswith(shared)
    }
    return sources, aliases


def _format_attr_name(name: str) -> str:
    if name.startswith(ANDROID_NS):
        return f"android:{name.removeprefix(ANDROID_NS)}"
    return name


def _format_attrs(attrs: dict[str, str]) -> str:
    return " ".join(
        f'{_format_attr_name(key)}="{html.escape(value, quote=True)}"'
        for key, value in attrs.items()
    )


def _normalized_path_attrs(path: ET.Element) -> dict[str, str]:
    attrs = dict(path.attrib)
    fill_attr = _android_attr("fillColor")
    stroke_attr = _android_attr("strokeColor")
    if attrs.get(fill_attr, "").upper() not in {"", "#00000000", "#00FFFFFF"}:
        attrs[fill_attr] = "#FFFFFFFF"
    if stroke_attr in attrs:
        attrs[stroke_attr] = "#FFFFFFFF"
    return attrs


def _source_paths(path: Path) -> list[dict[str, str]]:
    root = ET.parse(path).getroot()
    if _tag_name(root.tag) != "vector":
        return []
    paths: list[dict[str, str]] = []
    for element in root.iter():
        if _tag_name(element.tag) == "path":
            path_data = element.attrib.get(_android_attr("pathData"))
            if path_data:
                paths.append(_normalized_path_attrs(element))
    return paths


def _halo(path: dict[str, str]) -> dict[str, str]:
    """A dark stroke under `path` that reaches HALO_SPREAD past its fill and stroke."""
    stroked = path.get(_android_attr("strokeColor"), "").upper() not in {"", "#00000000", "#00FFFFFF"}
    width = float(path.get(_android_attr("strokeWidth"), "0")) if stroked else 0.0
    return {
        _android_attr("fillColor"): "#00000000",
        _android_attr("strokeColor"): HALO_COLOR,
        _android_attr("strokeWidth"): f"{width + 2 * HALO_SPREAD:g}",
        _android_attr("strokeLineCap"): "round",
        _android_attr("strokeLineJoin"): "round",
        _android_attr("pathData"): path[_android_attr("pathData")],
    }


def _glyph_content(name: str, paths: list[dict[str, str]]) -> str:
    border_attrs = {
        _android_attr("fillColor"): "#00000000",
        _android_attr("strokeColor"): "#E6FFFFFF",
        _android_attr("strokeWidth"): f"{BORDER_WIDTH}",
        _android_attr("strokeLineCap"): "round",
        _android_attr("strokeLineJoin"): "round",
        _android_attr("pathData"): BORDER_PATH,
    }
    group_attrs = {
        _android_attr("pivotX"): "96",
        _android_attr("pivotY"): "96",
        _android_attr("scaleX"): "0.82",
        _android_attr("scaleY"): "0.82",
    }
    # Every outline first, so one part's outline never cuts across another part.
    path_lines = "\n".join(
        f"        <path {_format_attrs(path)} />"
        for path in [_halo(path) for path in paths] + paths
    )
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        f"<!-- Generated transparent glyph variant for {name}. -->\n"
        f'<vector xmlns:android="{ANDROID_URI}"\n'
        '    android:width="192dp"\n'
        '    android:height="192dp"\n'
        '    android:viewportWidth="192"\n'
        '    android:viewportHeight="192">\n'
        f"    <path {_format_attrs(_halo(border_attrs))} />\n"
        f"    <path {_format_attrs(border_attrs)} />\n"
        f"    <group {_format_attrs(group_attrs)}>\n"
        f"{path_lines}\n"
        "    </group>\n"
        "</vector>\n"
    )


def _write(path: Path, content: str, dry_run: bool, force: bool) -> bool:
    if path.exists() and not force:
        return False
    if dry_run:
        action = "overwrite" if path.exists() else "create"
        print(f"  [dry-run] would {action} {path.relative_to(REPO_ROOT)}")
        return True
    path.write_text(content, encoding="utf-8", newline="\n")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true",
                        help="Preview changes without writing files")
    parser.add_argument("--force", action="store_true",
                        help="Overwrite existing glyph variants")
    parser.add_argument("--prune", action="store_true",
                        help="Also remove stale glyph variants whose mono source disappeared")
    args = parser.parse_args(argv)

    sources, aliases = _glyph_sources()
    if not sources:
        print("No vector monochrome sources found.", file=sys.stderr)
        return 1

    created = 0
    skipped_existing = 0
    skipped_non_vector = 0
    expected_names: set[str] = set()

    for glyph, source in sources:
        paths = _source_paths(source)
        if not paths:
            skipped_non_vector += 1
            continue
        expected_names.add(glyph)
        label = source.stem.removesuffix("_mono")
        if label.startswith(vector_aliases.MONO_SHARED_PREFIX):
            label = f"the {label.removeprefix(vector_aliases.MONO_SHARED_PREFIX)} shape"
        if _write(DRAWABLE_DIR / f"{glyph}.xml", _glyph_content(label, paths), args.dry_run, args.force):
            created += 1
        else:
            skipped_existing += 1

    aliases = {alias: target for alias, target in aliases.items() if target in expected_names}
    _write(
        VALUES_DIR / vector_aliases.GLYPH_ALIASES,
        vector_aliases.render(
            aliases,
            "Generated by scripts/gen_glyph_variants.py: each icon's glyph is an alias "
            "for the one glyph that draws its shape.",
        ),
        args.dry_run,
        True,
    )

    pruned = 0
    for target in sorted(DRAWABLE_DIR.glob("glyph_*.xml")):
        # A file that an alias replaces always goes: Android refuses both under one name.
        if target.stem in expected_names or (target.stem not in aliases and not args.prune):
            continue
        pruned += 1
        if args.dry_run:
            print(f"  [dry-run] would delete {target.relative_to(REPO_ROOT)}")
        else:
            target.unlink()

    action = "would write" if args.dry_run else "wrote"
    print(
        f"gen_glyph_variants: {action} {created} glyph variant(s) and {len(aliases)} alias(es), "
        f"{skipped_existing} existing skipped, "
        f"{skipped_non_vector} non-vector source(s) skipped, {pruned} replaced or stale pruned."
    )
    return 0 if skipped_non_vector == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
