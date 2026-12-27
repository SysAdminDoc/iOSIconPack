"""Drawable aliases that let many icon names share one vector file.

Era copies of a monochrome layer or a glyph draw the same shape, so each shape
ships once (`drawable/mono_<shape>.xml`, `drawable/glyph_<shape>.xml`) and every
per-icon name is a `<drawable name="...">@drawable/...</drawable>` alias in
`res/values/`. Launchers look names up with `getIdentifier`, which returns the
alias, and `getDrawable` follows it to the shared file.

A name is either a file or an alias, never both: aapt2 rejects the duplicate.
"""
from __future__ import annotations

import re
from pathlib import Path

MONO_ALIASES = "mono_aliases.xml"
GLYPH_ALIASES = "glyph_aliases.xml"
MONO_SHARED_PREFIX = "mono_"

_ALIAS_RE = re.compile(r'<drawable name="([^"]+)">@drawable/([^<\s]+)</drawable>')


def values_dir_for(drawable_dir: Path) -> Path:
    return drawable_dir.parent / "values"


def load(drawable_dir: Path, files: tuple[str, ...] = (MONO_ALIASES, GLYPH_ALIASES)) -> dict[str, str]:
    """Alias name -> target drawable name, read from the values folder beside drawable_dir."""
    aliases: dict[str, str] = {}
    values_dir = values_dir_for(drawable_dir)
    for file in files:
        path = values_dir / file
        if path.exists():
            aliases.update(_ALIAS_RE.findall(path.read_text(encoding="utf-8")))
    return aliases


def resolve(drawable_dir: Path, name: str, aliases: dict[str, str] | None = None) -> Path | None:
    """The XML file that draws `name`: its own file, or the file its alias points at."""
    path = drawable_dir / f"{name}.xml"
    if path.exists():
        return path
    target = (load(drawable_dir) if aliases is None else aliases).get(name)
    if target:
        path = drawable_dir / f"{target}.xml"
        if path.exists():
            return path
    return None


def names(drawable_dir: Path, aliases: dict[str, str] | None = None, *, prefix: str = "", suffix: str = "") -> list[str]:
    """Sorted drawable names, from XML files and aliases, with the given prefix and suffix."""
    found = {path.stem for path in drawable_dir.glob(f"{prefix}*{suffix}.xml")}
    found.update(
        name for name in (load(drawable_dir) if aliases is None else aliases)
        if name.startswith(prefix) and name.endswith(suffix)
    )
    return sorted(found)


def render(aliases: dict[str, str], comment: str) -> str:
    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        f"<!-- {comment} -->",
        "<resources>",
    ]
    lines.extend(f'    <drawable name="{name}">@drawable/{target}</drawable>' for name, target in sorted(aliases.items()))
    lines.append("</resources>")
    return "\n".join(lines) + "\n"
