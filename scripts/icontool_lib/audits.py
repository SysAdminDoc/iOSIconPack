"""Icon, preview, tint, launcher, pseudo-locale and docs audits."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import vector_aliases

from .common import (
    ANDROID_NS,
    APPFILTER_RES,
    APPMAP_XML,
    ASSETS,
    DRAWABLE_HDPI,
    DRAWABLE_VEC,
    DRAWABLE_XML_RES,
    ERA_PREFIXES,
    GITHUB_API_ROOT,
    GITHUB_REPO,
    GRAYSCALE_ICON_MAP_XML,
    ICON_PACK_XML,
    ICON_QUALITY_CORNER_OPAQUE_PX,
    ICON_QUALITY_LOW_ALPHA_COVERAGE,
    ICON_QUALITY_SOURCE_MIN_PX,
    ICON_QUALITY_SQUIRCLE_LEAK_RATIO,
    ICON_QUALITY_WEAK_CONTRAST_RATIO,
    PREVIEW_REGRESSION_BASELINE,
    REPO_ROOT,
    RES_XML,
    TP_PREFIX,
    _android_attr,
    _display_path,
    _is_dynamic_variant,
    _preview_png_paths,
    _read,
    _repo_relative_path,
    _write,
    _xml_local_name,
)

RES_VALUES = REPO_ROOT / "app/src/main/res/values"
HOME_SETUP_XML = REPO_ROOT / "app/src/main/res/values/home_setup.xml"
ABOUT_SETUP_XML = REPO_ROOT / "app/src/main/res/values/about_setup.xml"
ABOUT_CREDIT_ARRAYS = ("credits_titles", "credits_descriptions", "credits_photos", "credits_buttons", "credits_links")
LAUNCHER_APPLY_KT = REPO_ROOT / "app/src/main/kotlin/com/sysadmindoc/iosicons/LauncherApplyActivity.kt"
STRINGS_XML = REPO_ROOT / "app/src/main/res/values/strings.xml"
BUG_REPORT_TEMPLATE = REPO_ROOT / ".github/ISSUE_TEMPLATE/bug-report.yml"
DOCS_PAGES: tuple[Path, ...] = (
    REPO_ROOT / "docs/index.html",
    REPO_ROOT / "docs/requests.html",
)
PREVIEW_ICON_SIZE = 192
PREVIEW_MASKS: tuple[str, ...] = ("full-square", "circle", "rounded-square", "squircle")
PREVIEW_SCHEMA_VERSION = 1
TINT_CONTRAST_SCHEMA_VERSION = 1
TINT_CONTRAST_MIN_RATIO = 3.0
TINT_MONO_MIN_PATH_DATA_CHARS = 16
TINT_WALLPAPER_SIMULATIONS: tuple[tuple[str, str, str, str, str], ...] = (
    ("light-blue", "light", "blue", "#0B57D0", "#D3E3FD"),
    ("dark-blue", "dark", "blue", "#A8C7FA", "#0842A0"),
    ("light-green", "light", "green", "#146C2E", "#C4EED0"),
    ("dark-green", "dark", "green", "#8DDCA4", "#0A3818"),
    ("light-amber", "light", "amber", "#7C4A00", "#FFE0A3"),
    ("dark-amber", "dark", "amber", "#FFDFA6", "#4A2D00"),
    ("light-neutral", "light", "neutral", "#42474E", "#E1E2E8"),
    ("dark-neutral", "dark", "neutral", "#C4C6CF", "#2F3037"),
)
ICON_QUALITY_ERAS: tuple[str, ...] = (
    "ios14", "ios15", "ios16", "ios17", "ios18", "ios18dark", "ios18tint", "ios26_lg", "ios26clear", "ios26tint", "ios27",
)
ICON_QUALITY_CORNER_REGION = 15
ICON_QUALITY_SEVERITY_RANK = {"low": 1, "medium": 2, "high": 3, "critical": 4}
DOCS_VISUAL_VIEWPORTS: tuple[tuple[str, int, int], ...] = (
    ("desktop", 1280, 720),
    ("mobile", 390, 844),
)
DOCS_VISUAL_THEMES: tuple[str, ...] = ("dark", "light")
PSEUDO_LOCALES: tuple[tuple[str, str], ...] = (
    ("values-en-rXA", "expanded"),
    ("values-ar-rXB", "rtl"),
)
PSEUDO_DOC_DIRS: tuple[tuple[str, str], ...] = (
    ("docs-en-rXA", "expanded"),
    ("docs-ar-rXB", "rtl"),
)
PSEUDO_PROTECTED_RE = re.compile(
    r"(%(?:\d+\$)?[-+# 0,(]*\d*(?:\.\d+)?[A-Za-z%])"
    r"|(&[A-Za-z0-9#]+;)"
    r"|(https?://[^\s<>\"]+)"
    r"|(mailto:[^\s<>\"]+)"
    r"|([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})"
)
PSEUDO_ACCENT_MAP = str.maketrans(
    {
        "A": "\u00c5",
        "B": "\u0181",
        "C": "\u00c7",
        "D": "\u00d0",
        "E": "\u00c8",
        "F": "\u0191",
        "G": "\u011c",
        "H": "\u0124",
        "I": "\u00ce",
        "J": "\u0134",
        "K": "\u0136",
        "L": "\u013b",
        "M": "\u1e40",
        "N": "\u0143",
        "O": "\u00d6",
        "P": "\u01a4",
        "Q": "\u01ea",
        "R": "\u0158",
        "S": "\u015c",
        "T": "\u0162",
        "U": "\u00db",
        "V": "\u1e7c",
        "W": "\u0174",
        "X": "\u1e8a",
        "Y": "\u0176",
        "Z": "\u017d",
        "a": "\u00e5",
        "b": "\u0253",
        "c": "\u00e7",
        "d": "\u0111",
        "e": "\u00e9",
        "f": "\u0192",
        "g": "\u011d",
        "h": "\u0125",
        "i": "\u00ee",
        "j": "\u0135",
        "k": "\u0137",
        "l": "\u013c",
        "m": "\u1e41",
        "n": "\u0144",
        "o": "\u00f6",
        "p": "\u01a5",
        "q": "\u01eb",
        "r": "\u0159",
        "s": "\u015d",
        "t": "\u0163",
        "u": "\u00fb",
        "v": "\u1e7d",
        "w": "\u0175",
        "x": "\u1e8b",
        "y": "\u0177",
        "z": "\u017e",
    }
)
LAUNCHER_APPLY_SCHEME = "iosiconpack"
LAUNCHER_APPLY_HOST = "apply"
LAUNCHER_APPLY_SLUGS: tuple[str, ...] = (
    "nova",
    "action",
    "smart",
    "oneplus",
    "lawnchair",
    "niagara",
    "projectivy",
    "adw",
    "apex",
    "samsung",
)


def _pseudo_tag_name(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def _pseudo_is_translatable(element: ET.Element) -> bool:
    return element.attrib.get("translatable", "true").strip().lower() != "false"


def _pseudo_source_paths(crowdin_path: Path = REPO_ROOT / "crowdin.yml") -> list[Path]:
    if not crowdin_path.exists():
        return []
    content = crowdin_path.read_text(encoding="utf-8")
    sources = re.findall(r"(?m)^\s*-\s*source:\s*\"?([^\"\n]+)\"?", content)
    return [_repo_relative_path(source.replace("\\", "/").lstrip("/")) for source in sources]


def _pseudo_protected_tokens(value: str) -> list[str]:
    return [match.group(0) for match in PSEUDO_PROTECTED_RE.finditer(value)]


def _pseudo_expand_segment(segment: str, mode: str) -> str:
    if not segment:
        return segment
    transformed = segment.translate(PSEUDO_ACCENT_MAP)
    if mode == "rtl":
        transformed = transformed[::-1]
    if not segment.strip():
        return transformed
    padding = "~" * max(2, len(segment.strip()) // 3)
    return f"{transformed} {padding}"


def _pseudo_transform_text(value: str, mode: str) -> str:
    parts: list[str] = []
    last = 0
    for match in PSEUDO_PROTECTED_RE.finditer(value):
        parts.append(_pseudo_expand_segment(value[last:match.start()], mode))
        parts.append(match.group(0))
        last = match.end()
    parts.append(_pseudo_expand_segment(value[last:], mode))
    joined = "".join(parts)
    if mode == "rtl" and joined.strip():
        return f"\u202e{joined}\u202c"
    if joined.strip():
        return f"[!! {joined} !!]"
    return joined


def _pseudo_clip_limit(path: Path, resource_name: str, tag: str) -> int:
    lowered = resource_name.lower()
    file_name = path.name
    if tag == "string" and ("title" in lowered or "subject" in lowered):
        return 72
    if "quick" in lowered or "button" in lowered:
        return 36
    if lowered.endswith("_titles"):
        return 56
    if "description" in lowered or lowered.endswith("_descriptions"):
        return 112
    if file_name in {"home_setup.xml", "about_setup.xml"}:
        return 96
    return 88


def _pseudo_add_warning(
    warnings: list[dict[str, object]],
    *,
    source: Path,
    name: str,
    value: str,
    pseudo: str,
    limit: int,
    index: int | None = None,
) -> None:
    if len(pseudo) <= limit:
        return
    item = {
        "source": _display_path(source),
        "name": name,
        "length": len(value),
        "pseudo_length": len(pseudo),
        "limit": limit,
    }
    if index is not None:
        item["index"] = index
    warnings.append(item)


def _pseudo_apply_android_resources(
    source: Path,
    destination: Path,
    mode: str,
    warnings: list[dict[str, object]],
    errors: list[str],
) -> int:
    try:
        root = ET.parse(source).getroot()
    except OSError as exc:
        errors.append(f"{_display_path(source)}: cannot read Android resource: {exc}")
        return 0
    except ET.ParseError as exc:
        errors.append(f"{_display_path(source)}: invalid XML: {exc}")
        return 0

    output_root = copy.deepcopy(root)
    transformed_count = 0

    for element in output_root:
        tag = _pseudo_tag_name(element)
        if tag not in {"string", "string-array"} or not _pseudo_is_translatable(element):
            continue
        name = element.attrib.get("name", "")
        if not name:
            continue
        limit = _pseudo_clip_limit(source, name, tag)
        if tag == "string":
            raw = element.text or ""
            pseudo = _pseudo_transform_text(raw, mode)
            if _pseudo_protected_tokens(raw) != _pseudo_protected_tokens(pseudo):
                errors.append(f"{_display_path(source)}:{name}: pseudo-locale changed protected token(s)")
            element.text = pseudo
            transformed_count += 1
            _pseudo_add_warning(warnings, source=source, name=name, value=raw, pseudo=pseudo, limit=limit)
            continue
        for index, child in enumerate(element):
            if _pseudo_tag_name(child) != "item":
                continue
            raw = child.text or ""
            pseudo = _pseudo_transform_text(raw, mode)
            if _pseudo_protected_tokens(raw) != _pseudo_protected_tokens(pseudo):
                errors.append(f"{_display_path(source)}:{name}[{index}]: pseudo-locale changed protected token(s)")
            child.text = pseudo
            transformed_count += 1
            _pseudo_add_warning(
                warnings,
                source=source,
                name=name,
                value=raw,
                pseudo=pseudo,
                limit=limit,
                index=index,
            )

    destination.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(output_root).write(destination, encoding="utf-8", xml_declaration=True)
    try:
        ET.parse(destination)
    except ET.ParseError as exc:
        errors.append(f"{_display_path(destination)}: generated pseudo XML is invalid: {exc}")
    return transformed_count


def _pseudo_html_parts(content: str) -> list[tuple[str, bool]]:
    parts: list[tuple[str, bool]] = []
    skip_depth = 0
    for part in re.split(r"(<[^>]+>)", content):
        if not part:
            continue
        if part.startswith("<"):
            lower = part.lower()
            if re.match(r"<\s*(script|style|svg)\b", lower):
                skip_depth += 1
            parts.append((part, False))
            if re.match(r"<\s*/\s*(script|style|svg)\s*>", lower) and skip_depth:
                skip_depth -= 1
            continue
        parts.append((part, skip_depth == 0 and bool(part.strip())))
    return parts


def _pseudo_apply_docs(
    source: Path,
    destination: Path,
    mode: str,
    warnings: list[dict[str, object]],
    errors: list[str],
) -> int:
    try:
        content = source.read_text(encoding="utf-8")
    except OSError as exc:
        errors.append(f"{_display_path(source)}: cannot read docs page: {exc}")
        return 0

    transformed_count = 0
    output: list[str] = []
    for index, (part, transform) in enumerate(_pseudo_html_parts(content)):
        if not transform:
            output.append(part)
            continue
        pseudo = _pseudo_transform_text(part, mode)
        if _pseudo_protected_tokens(part) != _pseudo_protected_tokens(pseudo):
            errors.append(f"{_display_path(source)}: text segment {index} changed protected token(s)")
        if len(pseudo.strip()) > 160 and len(part.strip()) <= 120:
            warnings.append(
                {
                    "source": _display_path(source),
                    "name": f"text-segment-{index}",
                    "length": len(part.strip()),
                    "pseudo_length": len(pseudo.strip()),
                    "limit": 160,
                }
            )
        output.append(pseudo)
        transformed_count += 1

    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("".join(output), encoding="utf-8")
    return transformed_count


def _pseudo_locale_audit(
    *,
    source_paths: list[Path] | None = None,
    docs_paths: tuple[Path, ...] = DOCS_PAGES,
    output_dir: Path,
) -> dict[str, object]:
    sources = source_paths if source_paths is not None else _pseudo_source_paths()
    errors: list[str] = []
    warnings: list[dict[str, object]] = []
    generated_files: list[str] = []
    android_values = 0
    docs_segments = 0

    if not sources:
        errors.append("crowdin.yml did not yield any Android source files")

    for locale_dir, mode in PSEUDO_LOCALES:
        for source in sources:
            destination = output_dir / locale_dir / source.name
            android_values += _pseudo_apply_android_resources(source, destination, mode, warnings, errors)
            generated_files.append(_display_path(destination) if destination.is_relative_to(REPO_ROOT) else str(destination))

    for docs_dir, mode in PSEUDO_DOC_DIRS:
        for source in docs_paths:
            destination = output_dir / docs_dir / source.name
            docs_segments += _pseudo_apply_docs(source, destination, mode, warnings, errors)
            generated_files.append(_display_path(destination) if destination.is_relative_to(REPO_ROOT) else str(destination))

    return {
        "android_source_count": len(sources),
        "android_value_count": android_values,
        "docs_page_count": len(docs_paths),
        "docs_segment_count": docs_segments,
        "generated_file_count": len(generated_files),
        "generated_files": generated_files,
        "warnings": warnings,
        "errors": errors,
    }


def _preview_pillow_modules():
    try:
        from PIL import Image, ImageChops, ImageDraw  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "preview-regression: Pillow is required. Install dependencies with "
            "`python -m pip install -r requirements.txt`."
        ) from exc
    return Image, ImageChops, ImageDraw


def _superellipse_points(size: int, exponent: float = 4.6) -> list[tuple[float, float]]:
    center = (size - 1) / 2
    radius = center
    points: list[tuple[float, float]] = []
    for degree in range(360):
        theta = math.radians(degree)
        cos_theta = math.cos(theta)
        sin_theta = math.sin(theta)
        x = center + radius * math.copysign(abs(cos_theta) ** (2 / exponent), cos_theta)
        y = center + radius * math.copysign(abs(sin_theta) ** (2 / exponent), sin_theta)
        points.append((x, y))
    return points


def _preview_mask(mask_name: str, size: int = PREVIEW_ICON_SIZE):
    Image, _, ImageDraw = _preview_pillow_modules()
    scale = 4
    large = size * scale
    mask = Image.new("L", (large, large), 0)
    draw = ImageDraw.Draw(mask)

    if mask_name == "full-square":
        draw.rectangle((0, 0, large, large), fill=255)
    elif mask_name == "circle":
        draw.ellipse((0, 0, large - 1, large - 1), fill=255)
    elif mask_name == "rounded-square":
        draw.rounded_rectangle((0, 0, large - 1, large - 1), radius=int(large * 0.224), fill=255)
    elif mask_name == "squircle":
        draw.polygon(_superellipse_points(large), fill=255)
    else:
        raise ValueError(f"unknown preview mask: {mask_name}")

    return mask.resize((size, size), Image.Resampling.LANCZOS)


def _preview_render(image, mask_name: str):
    Image, ImageChops, _ = _preview_pillow_modules()
    icon = image.convert("RGBA")
    if icon.size != (PREVIEW_ICON_SIZE, PREVIEW_ICON_SIZE):
        icon = icon.resize((PREVIEW_ICON_SIZE, PREVIEW_ICON_SIZE), Image.Resampling.LANCZOS)
    mask = _preview_mask(mask_name, PREVIEW_ICON_SIZE)
    rendered = icon.copy()
    rendered.putalpha(ImageChops.multiply(icon.getchannel("A"), mask))
    return rendered


def _preview_pixel_hash(image) -> str:
    return hashlib.sha256(image.tobytes()).hexdigest()


class IconQualityFinding:
    def __init__(
        self,
        *,
        drawable: str,
        severity: str,
        score: int = 0,
        reasons: list[str] | None = None,
    ) -> None:
        self.drawable = drawable
        self.severity = severity
        self.score = score
        self.reasons = reasons or []

    def add(self, severity: str, points: int, reason: str) -> None:
        if ICON_QUALITY_SEVERITY_RANK[severity] > ICON_QUALITY_SEVERITY_RANK[self.severity]:
            self.severity = severity
        self.score += points
        self.reasons.append(reason)

    def to_json(self) -> dict[str, object]:
        return {
            "drawable": self.drawable,
            "severity": self.severity,
            "score": self.score,
            "reasons": self.reasons,
        }


def _quality_add(
    findings: dict[str, IconQualityFinding],
    drawable: str,
    severity: str,
    points: int,
    reason: str,
) -> None:
    finding = findings.get(drawable)
    if finding is None:
        findings[drawable] = IconQualityFinding(drawable=drawable, severity=severity, score=points, reasons=[reason])
        return
    finding.add(severity, points, reason)


def _quality_percentile(values: list[float], ratio: float) -> float:
    if not values:
        return 0.0
    if len(values) == 1:
        return values[0]
    index = min(len(values) - 1, max(0, int(round((len(values) - 1) * ratio))))
    return values[index]


def _quality_linear_channel(value: int) -> float:
    channel = value / 255
    if channel <= 0.04045:
        return channel / 12.92
    return ((channel + 0.055) / 1.055) ** 2.4


def _quality_luminance(red: int, green: int, blue: int) -> float:
    return (
        0.2126 * _quality_linear_channel(red)
        + 0.7152 * _quality_linear_channel(green)
        + 0.0722 * _quality_linear_channel(blue)
    )


def _parse_android_float(raw: str | None, default: float = 0.0) -> float:
    if raw is None:
        return default
    value = raw.strip().removesuffix("dp").removesuffix("px").strip()
    try:
        return float(value)
    except ValueError:
        return default


def _parse_android_color(raw: str) -> tuple[int, int, int, int] | None:
    value = raw.strip()
    if not value.startswith("#"):
        return None
    hex_value = value[1:]
    if len(hex_value) == 3:
        red, green, blue = (int(char * 2, 16) for char in hex_value)
        return red, green, blue, 255
    if len(hex_value) == 4:
        alpha, red, green, blue = (int(char * 2, 16) for char in hex_value)
        return red, green, blue, alpha
    if len(hex_value) == 6:
        red = int(hex_value[0:2], 16)
        green = int(hex_value[2:4], 16)
        blue = int(hex_value[4:6], 16)
        return red, green, blue, 255
    if len(hex_value) == 8:
        alpha = int(hex_value[0:2], 16)
        red = int(hex_value[2:4], 16)
        green = int(hex_value[4:6], 16)
        blue = int(hex_value[6:8], 16)
        return red, green, blue, alpha
    return None


def _load_color_resources(values_dir: Path = RES_VALUES) -> dict[str, str]:
    colors: dict[str, str] = {}
    for path in sorted(values_dir.glob("*.xml")):
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError:
            continue
        for color in root.iter():
            if _xml_local_name(color) != "color":
                continue
            name = color.get("name")
            text = (color.text or "").strip()
            if name and text:
                colors[name] = text
    return colors


def _resolve_android_color(
    raw: str | None,
    resources: dict[str, str],
    seen: set[str] | None = None,
) -> tuple[int, int, int, int] | None:
    if raw is None:
        return None
    value = raw.strip()
    android_named = {
        "@android:color/black": "#FF000000",
        "@android:color/white": "#FFFFFFFF",
        "@android:color/transparent": "#00000000",
    }
    if value in android_named:
        value = android_named[value]
    if value.startswith("@color/"):
        name = value.removeprefix("@color/")
        if seen is None:
            seen = set()
        if name in seen:
            return None
        seen.add(name)
        return _resolve_android_color(resources.get(name), resources, seen)
    return _parse_android_color(value)


def _android_color_hex(color: tuple[int, int, int, int] | None) -> str | None:
    if color is None:
        return None
    red, green, blue, alpha = color
    return f"#{alpha:02X}{red:02X}{green:02X}{blue:02X}"


def _contrast_ratio(
    first: tuple[int, int, int, int],
    second: tuple[int, int, int, int],
) -> float:
    first_luma = _quality_luminance(first[0], first[1], first[2])
    second_luma = _quality_luminance(second[0], second[1], second[2])
    high = max(first_luma, second_luma)
    low = min(first_luma, second_luma)
    return (high + 0.05) / (low + 0.05)


def _tint_path_visible(
    element: ET.Element,
    resources: dict[str, str],
) -> tuple[bool, bool, bool]:
    fill = _resolve_android_color(_android_attr(element, "fillColor"), resources)
    stroke = _resolve_android_color(_android_attr(element, "strokeColor"), resources)
    fill_alpha = _parse_android_float(_android_attr(element, "fillAlpha"), 1.0)
    stroke_alpha = _parse_android_float(_android_attr(element, "strokeAlpha"), 1.0)
    stroke_width = _parse_android_float(_android_attr(element, "strokeWidth"), 0.0)

    fill_visible = bool(fill and fill[3] > 8 and fill_alpha > 0.04)
    stroke_visible = bool(stroke and stroke[3] > 8 and stroke_alpha > 0.04 and stroke_width > 0)
    return fill_visible or stroke_visible, fill_visible, stroke_visible


def _tint_vector_metrics(path: Path, resources: dict[str, str]) -> dict[str, object]:
    root = ET.parse(path).getroot()
    viewport_width = _parse_android_float(_android_attr(root, "viewportWidth"), 0.0)
    viewport_height = _parse_android_float(_android_attr(root, "viewportHeight"), 0.0)
    visible_paths = 0
    filled_paths = 0
    stroked_paths = 0
    path_data_chars = 0
    path_commands = 0

    for element in root.iter():
        if _xml_local_name(element) != "path":
            continue
        path_data = _android_attr(element, "pathData", "") or ""
        visible, fill_visible, stroke_visible = _tint_path_visible(element, resources)
        if not visible:
            continue
        visible_paths += 1
        if fill_visible:
            filled_paths += 1
        if stroke_visible:
            stroked_paths += 1
        compact_path_data = re.sub(r"\s+", "", path_data)
        path_data_chars += len(compact_path_data)
        path_commands += len(re.findall(r"[AaCcHhLlMmQqSsTtVvZz]", compact_path_data))

    return {
        "viewport": [viewport_width, viewport_height],
        "visible_paths": visible_paths,
        "filled_paths": filled_paths,
        "stroked_paths": stroked_paths,
        "path_data_chars": path_data_chars,
        "path_commands": path_commands,
    }


def _tint_wrapper_metrics(path: Path, resources: dict[str, str]) -> dict[str, object]:
    root = ET.parse(path).getroot()
    background_ref = None
    foreground_ref = None
    monochrome_ref = None
    for child in root:
        name = _xml_local_name(child)
        drawable = _android_attr(child, "drawable")
        if name == "background":
            background_ref = drawable
        elif name == "foreground":
            foreground_ref = drawable
        elif name == "monochrome":
            monochrome_ref = drawable

    background = _resolve_android_color(background_ref, resources)
    return {
        "background": background_ref,
        "background_color": _android_color_hex(background),
        "foreground": foreground_ref,
        "monochrome": monochrome_ref,
    }


def _tint_simulation_results(
    simulations: tuple[tuple[str, str, str, str, str], ...],
    min_contrast_ratio: float,
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    results: list[dict[str, object]] = []
    failures: list[dict[str, object]] = []
    for name, theme, wallpaper, foreground_raw, background_raw in simulations:
        foreground = _parse_android_color(foreground_raw)
        background = _parse_android_color(background_raw)
        if foreground is None or background is None:
            ratio = 0.0
        else:
            ratio = _contrast_ratio(foreground, background)
        result = {
            "name": name,
            "theme": theme,
            "wallpaper": wallpaper,
            "foreground": foreground_raw.upper(),
            "background": background_raw.upper(),
            "contrast_ratio": round(ratio, 3),
        }
        results.append(result)
        if ratio < min_contrast_ratio:
            failures.append(result)
    return results, failures


def _tint_add_finding(
    findings: dict[str, dict[str, object]],
    drawable: str,
    severity: str,
    reason: str,
) -> None:
    existing = findings.get(drawable)
    if existing is None:
        findings[drawable] = {"drawable": drawable, "severity": severity, "reasons": [reason]}
        return
    if ICON_QUALITY_SEVERITY_RANK[severity] > ICON_QUALITY_SEVERITY_RANK[str(existing["severity"])]:
        existing["severity"] = severity
    reasons = existing.setdefault("reasons", [])
    if isinstance(reasons, list) and reason not in reasons:
        reasons.append(reason)


def _tint_contrast_audit(
    drawable_dir: Path = DRAWABLE_VEC,
    values_dir: Path = RES_VALUES,
    *,
    simulations: tuple[tuple[str, str, str, str, str], ...] = TINT_WALLPAPER_SIMULATIONS,
    min_contrast_ratio: float = TINT_CONTRAST_MIN_RATIO,
    min_path_data_chars: int = TINT_MONO_MIN_PATH_DATA_CHARS,
) -> dict[str, object]:
    resources = _load_color_resources(values_dir)
    simulation_results, simulation_failures = _tint_simulation_results(simulations, min_contrast_ratio)
    findings: dict[str, dict[str, object]] = {}
    entries: dict[str, dict[str, object]] = {}

    aliases = vector_aliases.load(drawable_dir)
    for mono_name in vector_aliases.names(drawable_dir, aliases, suffix="_mono"):
        drawable = mono_name.removesuffix("_mono")
        mono_path = vector_aliases.resolve(drawable_dir, mono_name, aliases)
        if mono_path is None:
            _tint_add_finding(findings, drawable, "critical", f"{mono_name} alias points at a missing file")
            continue
        try:
            vector = _tint_vector_metrics(mono_path, resources)
        except ET.ParseError as exc:
            _tint_add_finding(findings, drawable, "critical", f"{mono_path.name} is malformed: {exc}")
            continue

        themed_path = drawable_dir / f"{drawable}_themed.xml"
        wrapper: dict[str, object] = {}
        if themed_path.exists():
            try:
                wrapper = _tint_wrapper_metrics(themed_path, resources)
            except ET.ParseError as exc:
                _tint_add_finding(findings, drawable, "critical", f"{themed_path.name} is malformed: {exc}")
        else:
            _tint_add_finding(findings, drawable, "high", f"missing themed wrapper: {themed_path.name}")

        viewport = vector["viewport"]
        if viewport != [float(PREVIEW_ICON_SIZE), float(PREVIEW_ICON_SIZE)]:
            _tint_add_finding(
                findings,
                drawable,
                "high",
                f"monochrome viewport {viewport} does not match {PREVIEW_ICON_SIZE}x{PREVIEW_ICON_SIZE}",
            )
        if int(vector["visible_paths"]) <= 0:
            _tint_add_finding(findings, drawable, "critical", "monochrome vector has no visible fill or stroke paths")
        if int(vector["path_data_chars"]) < min_path_data_chars:
            _tint_add_finding(
                findings,
                drawable,
                "high",
                f"monochrome path data is too sparse for tinted readability ({vector['path_data_chars']} chars)",
            )

        expected_mono = f"@drawable/{drawable}_mono"
        if wrapper and wrapper.get("monochrome") != expected_mono:
            _tint_add_finding(
                findings,
                drawable,
                "high",
                f"themed wrapper monochrome points to {wrapper.get('monochrome') or 'missing'}, expected {expected_mono}",
            )
        if wrapper and not wrapper.get("background_color"):
            _tint_add_finding(
                findings,
                drawable,
                "medium",
                f"themed wrapper background {wrapper.get('background') or 'missing'} could not be resolved",
            )

        for simulation in simulation_failures:
            _tint_add_finding(
                findings,
                drawable,
                "high",
                (
                    f"{simulation['name']} tint contrast {simulation['contrast_ratio']}:1 "
                    f"below {min_contrast_ratio:.1f}:1"
                ),
            )

        entries[drawable] = {
            "mono": str(mono_path.relative_to(REPO_ROOT)) if mono_path.is_relative_to(REPO_ROOT) else str(mono_path),
            "themed": str(themed_path.relative_to(REPO_ROOT)) if themed_path.is_relative_to(REPO_ROOT) else str(themed_path),
            "vector": vector,
            "wrapper": wrapper,
        }

    sorted_findings = sorted(
        findings.values(),
        key=lambda item: (
            -ICON_QUALITY_SEVERITY_RANK[str(item["severity"])],
            str(item["drawable"]),
        ),
    )
    min_observed = min((float(result["contrast_ratio"]) for result in simulation_results), default=0.0)
    return {
        "schema": TINT_CONTRAST_SCHEMA_VERSION,
        "source": "app/src/main/res/drawable",
        "entry_count": len(entries),
        "simulation_count": len(simulation_results),
        "min_contrast_ratio": min_contrast_ratio,
        "min_observed_contrast_ratio": round(min_observed, 3),
        "simulations": simulation_results,
        "findings": sorted_findings,
        "entries": entries,
    }


def _print_tint_contrast_findings(audit: dict[str, object], limit: int) -> None:
    findings = audit.get("findings") or []
    if not isinstance(findings, list):
        return
    for finding in findings[:limit]:
        if not isinstance(finding, dict):
            continue
        print(
            f"  - {finding.get('drawable')} [{finding.get('severity')}]",
            file=sys.stderr,
        )
        reasons = finding.get("reasons") or []
        if isinstance(reasons, list):
            for reason in reasons[:4]:
                print(f"      {reason}", file=sys.stderr)


def _quality_pixels(image):
    flattened = getattr(image, "get_flattened_data", None)
    if callable(flattened):
        return flattened()
    return image.getdata()


def _quality_corner_opaque_counts(icon) -> dict[str, int]:
    size = ICON_QUALITY_CORNER_REGION
    width, height = icon.size
    regions = {
        "top-left": (0, 0, size, size),
        "top-right": (width - size, 0, width, size),
        "bottom-left": (0, height - size, size, height),
        "bottom-right": (width - size, height - size, width, height),
    }
    counts: dict[str, int] = {}
    for name, box in regions.items():
        region = icon.crop(box)
        counts[name] = sum(1 for pixel in _quality_pixels(region) if pixel[3] > 10)
    return counts


def _quality_png_metrics(icon) -> dict[str, object]:
    rgba = icon.convert("RGBA")
    width, height = rgba.size
    alpha = rgba.getchannel("A")
    alpha_bounds = alpha.getbbox()
    visible_pixels = [pixel for pixel in _quality_pixels(rgba) if pixel[3] > 30]
    total_pixels = max(1, width * height)
    coverage = len(visible_pixels) / total_pixels

    luminance = sorted(_quality_luminance(pixel[0], pixel[1], pixel[2]) for pixel in visible_pixels)
    low_luma = _quality_percentile(luminance, 0.10)
    high_luma = _quality_percentile(luminance, 0.90)
    contrast_ratio = (high_luma + 0.05) / (low_luma + 0.05) if luminance else 0.0

    leak_ratio = 0.0
    if rgba.size == (PREVIEW_ICON_SIZE, PREVIEW_ICON_SIZE) and visible_pixels:
        squircle_mask = _preview_mask("squircle", PREVIEW_ICON_SIZE)
        leaked = 0
        for alpha_pixel, mask_pixel in zip(_quality_pixels(alpha), _quality_pixels(squircle_mask)):
            if alpha_pixel > 10 and mask_pixel < 128:
                leaked += 1
        leak_ratio = leaked / len(visible_pixels)

    return {
        "alpha_bounds": alpha_bounds,
        "coverage": coverage,
        "contrast_ratio": contrast_ratio,
        "corner_opaque": _quality_corner_opaque_counts(rgba),
        "squircle_leak_ratio": leak_ratio,
    }


def _quality_load_provenance(path: Path) -> dict[str, object]:
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    entries = manifest.get("entries")
    return entries if isinstance(entries, dict) else {}


def _quality_era_base(name: str) -> tuple[str, str]:
    if name.startswith("ios26_lg_"):
        return "ios26_lg", name.removeprefix("ios26_lg_")
    for era in ICON_QUALITY_ERAS:
        prefix = f"{era}_"
        if name.startswith(prefix):
            return era, name.removeprefix(prefix)
    return "", name


def _quality_drawable_for_era(era: str, base: str) -> str:
    return f"{era}_{base}" if era != "ios26_lg" else f"ios26_lg_{base}"


def _quality_findings(
    *,
    drawable_dir: Path = DRAWABLE_HDPI,
    vector_dir: Path = DRAWABLE_VEC,
    provenance_path: Path = ASSETS / "icon_provenance.json",
    repo_root: Path = REPO_ROOT,
    source_min_px: int = ICON_QUALITY_SOURCE_MIN_PX,
    weak_contrast_ratio: float = ICON_QUALITY_WEAK_CONTRAST_RATIO,
    low_alpha_coverage: float = ICON_QUALITY_LOW_ALPHA_COVERAGE,
    corner_opaque_px: int = ICON_QUALITY_CORNER_OPAQUE_PX,
    squircle_leak_ratio: float = ICON_QUALITY_SQUIRCLE_LEAK_RATIO,
) -> list[IconQualityFinding]:
    Image, _, _ = _preview_pillow_modules()
    findings: dict[str, IconQualityFinding] = {}
    provenance_entries = _quality_load_provenance(provenance_path)
    png_paths = [path for path in _preview_png_paths(drawable_dir) if path.stem.startswith(("ios", "tp_"))]
    png_names = {path.stem for path in png_paths}
    vector_names = vector_aliases.load(vector_dir)

    era_groups: dict[str, set[str]] = {}
    for name in png_names:
        era, base = _quality_era_base(name)
        if era:
            era_groups.setdefault(base, set()).add(era)

    for path in png_paths:
        name = path.stem
        try:
            with Image.open(path) as raw_icon:
                icon = raw_icon.convert("RGBA")
        except (OSError, ValueError) as exc:
            _quality_add(findings, name, "critical", 100, f"cannot read shipped icon: {exc}")
            continue

        if icon.size != (PREVIEW_ICON_SIZE, PREVIEW_ICON_SIZE):
            _quality_add(
                findings,
                name,
                "critical",
                100,
                f"shipped icon is {icon.size[0]}x{icon.size[1]}px; expected {PREVIEW_ICON_SIZE}x{PREVIEW_ICON_SIZE}px",
            )
            continue

        entry = provenance_entries.get(name)
        if not isinstance(entry, dict):
            _quality_add(findings, name, "critical", 100, "missing icon provenance entry")
        else:
            raw_artifact = str(entry.get("raw_artifact") or "").strip()
            if not raw_artifact:
                _quality_add(findings, name, "high", 70, "provenance has no raw_artifact")
            else:
                raw_path = repo_root / raw_artifact
                if not raw_path.exists():
                    _quality_add(findings, name, "high", 70, f"raw source artifact missing: {raw_artifact}")
                else:
                    try:
                        with Image.open(raw_path) as raw_source:
                            raw_width, raw_height = raw_source.size
                    except (OSError, ValueError) as exc:
                        _quality_add(findings, name, "high", 70, f"cannot inspect raw source artifact: {exc}")
                    else:
                        if min(raw_width, raw_height) < source_min_px:
                            _quality_add(
                                findings,
                                name,
                                "high",
                                75,
                                f"low-resolution source {raw_width}x{raw_height}px below {source_min_px}px",
                            )

        metrics = _quality_png_metrics(icon)
        coverage = float(metrics["coverage"])
        if coverage < low_alpha_coverage:
            _quality_add(
                findings,
                name,
                "medium",
                45,
                f"low visible coverage {coverage:.1%} below {low_alpha_coverage:.0%}",
            )

        contrast_ratio = float(metrics["contrast_ratio"])
        if contrast_ratio and contrast_ratio < weak_contrast_ratio:
            _quality_add(
                findings,
                name,
                "medium",
                45,
                f"weak internal luminance contrast {contrast_ratio:.2f}:1 below {weak_contrast_ratio:.2f}:1",
            )

        corner_counts = metrics["corner_opaque"]
        if isinstance(corner_counts, dict):
            max_corner = max((int(value) for value in corner_counts.values()), default=0)
            if max_corner > corner_opaque_px:
                worst = ", ".join(f"{corner}={count}" for corner, count in corner_counts.items() if count == max_corner)
                _quality_add(
                    findings,
                    name,
                    "low",
                    20,
                    f"opaque corner pixels exceed review threshold ({worst}; limit {corner_opaque_px})",
                )

        leak_ratio = float(metrics["squircle_leak_ratio"])
        if leak_ratio > squircle_leak_ratio:
            _quality_add(
                findings,
                name,
                "medium",
                50,
                f"{leak_ratio:.1%} of visible pixels sit outside the squircle mask threshold {squircle_leak_ratio:.0%}",
            )

        for suffix, label in (("_mono", "monochrome vector"), ("_themed", "themed wrapper")):
            if vector_aliases.resolve(vector_dir, f"{name}{suffix}", vector_names) is None:
                _quality_add(findings, name, "high", 70, f"missing {label}: {name}{suffix}.xml")
        if vector_aliases.resolve(vector_dir, f"glyph_{name}", vector_names) is None:
            _quality_add(findings, name, "high", 70, f"missing transparent glyph variant: glyph_{name}.xml")

    for base, eras in era_groups.items():
        missing = [era for era in ICON_QUALITY_ERAS if era not in eras]
        if not missing:
            continue
        representative = next(
            (candidate for candidate in (_quality_drawable_for_era(era, base) for era in ICON_QUALITY_ERAS) if candidate in png_names),
            _quality_drawable_for_era(sorted(eras)[0], base),
        )
        _quality_add(
            findings,
            representative,
            "high",
            70,
            "variant gap: missing " + ", ".join(_quality_drawable_for_era(era, base) for era in missing),
        )

    return sorted(
        findings.values(),
        key=lambda item: (-ICON_QUALITY_SEVERITY_RANK[item.severity], -item.score, item.drawable),
    )


def _preview_regression_manifest(drawable_dir: Path = DRAWABLE_HDPI) -> dict[str, object]:
    Image, _, _ = _preview_pillow_modules()
    entries: dict[str, dict[str, object]] = {}

    for path in _preview_png_paths(drawable_dir):
        with Image.open(path) as raw:
            icon = raw.convert("RGBA")

        if icon.size != (PREVIEW_ICON_SIZE, PREVIEW_ICON_SIZE):
            raise RuntimeError(
                f"preview-regression: {path.name} is {icon.size[0]}x{icon.size[1]}px; "
                f"expected {PREVIEW_ICON_SIZE}x{PREVIEW_ICON_SIZE}px"
            )

        alpha_bounds = icon.getchannel("A").getbbox()
        renders = {
            mask_name: _preview_pixel_hash(_preview_render(icon, mask_name))
            for mask_name in PREVIEW_MASKS
        }
        entries[path.stem] = {
            "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "alpha_bounds": list(alpha_bounds or ()),
            "renders": renders,
        }

    return {
        "schema": PREVIEW_SCHEMA_VERSION,
        "source": "app/src/main/res/drawable-xxxhdpi",
        "icon_size": PREVIEW_ICON_SIZE,
        "masks": list(PREVIEW_MASKS),
        "entry_count": len(entries),
        "entries": entries,
    }


def _preview_manifest_diff(
    expected: dict[str, object],
    actual: dict[str, object],
) -> dict[str, object]:
    expected_entries = expected.get("entries")
    actual_entries = actual.get("entries")
    if not isinstance(expected_entries, dict) or not isinstance(actual_entries, dict):
        return {
            "metadata": ["baseline/current manifest is missing an entries object"],
            "missing": [],
            "added": [],
            "changed": [],
        }

    metadata: list[str] = []
    for field in ("schema", "icon_size", "masks"):
        if expected.get(field) != actual.get(field):
            metadata.append(f"{field}: baseline={expected.get(field)!r} current={actual.get(field)!r}")

    expected_names = set(expected_entries)
    actual_names = set(actual_entries)
    missing = sorted(expected_names - actual_names)
    added = sorted(actual_names - expected_names)
    changed: list[dict[str, object]] = []

    for name in sorted(expected_names & actual_names):
        expected_entry = expected_entries[name]
        actual_entry = actual_entries[name]
        if not isinstance(expected_entry, dict) or not isinstance(actual_entry, dict):
            changed.append({"drawable": name, "fields": ["entry"]})
            continue

        # source_sha256 hashes the file bytes and is kept for reference only:
        # a lossless re-encode changes it without changing a pixel, and the
        # full-square render hash already covers every RGBA byte.
        fields: list[str] = []
        if expected_entry.get("alpha_bounds") != actual_entry.get("alpha_bounds"):
            fields.append("alpha_bounds")

        expected_renders = expected_entry.get("renders")
        actual_renders = actual_entry.get("renders")
        if not isinstance(expected_renders, dict) or not isinstance(actual_renders, dict):
            fields.append("renders")
        else:
            for mask_name in PREVIEW_MASKS:
                if expected_renders.get(mask_name) != actual_renders.get(mask_name):
                    fields.append(f"render:{mask_name}")

        if fields:
            changed.append({"drawable": name, "fields": fields})

    return {
        "metadata": metadata,
        "missing": missing,
        "added": added,
        "changed": changed,
    }


def _preview_has_diff(diff: dict[str, object]) -> bool:
    return any(diff.get(key) for key in ("metadata", "missing", "added", "changed"))


def _print_preview_diff(diff: dict[str, object], limit: int) -> None:
    metadata = diff.get("metadata") or []
    missing = diff.get("missing") or []
    added = diff.get("added") or []
    changed = diff.get("changed") or []

    if metadata:
        print("  metadata drift:")
        for item in list(metadata)[:limit]:
            print(f"    - {item}")
    if missing:
        print(f"  missing drawables ({len(missing)}):")
        for item in list(missing)[:limit]:
            print(f"    - {item}")
    if added:
        print(f"  added drawables ({len(added)}):")
        for item in list(added)[:limit]:
            print(f"    - {item}")
    if changed:
        print(f"  changed drawables ({len(changed)}):")
        for item in list(changed)[:limit]:
            if isinstance(item, dict):
                fields = ", ".join(str(field) for field in item.get("fields", []))
                print(f"    - {item.get('drawable')}: {fields}")


def _manifest_filters(errors: list[str]) -> list[tuple[set[str], set[str]]]:
    manifest = REPO_ROOT / "app/src/main/AndroidManifest.xml"
    try:
        root = ET.parse(manifest).getroot()
    except ET.ParseError as exc:
        errors.append(f"AndroidManifest.xml is malformed: {exc}")
        return []

    filters: list[tuple[set[str], set[str]]] = []
    for intent_filter in root.iter("intent-filter"):
        actions = {
            child.get(f"{ANDROID_NS}name", "")
            for child in intent_filter.findall("action")
            if child.get(f"{ANDROID_NS}name")
        }
        categories = {
            child.get(f"{ANDROID_NS}name", "")
            for child in intent_filter.findall("category")
            if child.get(f"{ANDROID_NS}name")
        }
        filters.append((actions, categories))
    return filters


def _has_intent_filter(
    filters: list[tuple[set[str], set[str]]],
    actions: set[str] | None = None,
    categories: set[str] | None = None,
) -> bool:
    required_actions = actions or set()
    required_categories = categories or set()
    return any(
        required_actions.issubset(filter_actions)
        and required_categories.issubset(filter_categories)
        for filter_actions, filter_categories in filters
    )


def _theme_resources_has_label() -> bool:
    theme_resources = RES_XML / "theme_resources.xml"
    if not theme_resources.exists():
        return False
    try:
        root = ET.parse(theme_resources).getroot()
    except ET.ParseError:
        return False
    return any((node.get("value") or "").strip() for node in root.iter("Label"))


def _launcher_core_resources_present() -> list[str]:
    missing: list[str] = []
    for path in (APPFILTER_RES, DRAWABLE_XML_RES, APPMAP_XML, ICON_PACK_XML, RES_XML / "theme_resources.xml"):
        if not path.exists():
            missing.append(_display_path(path))
    if not _theme_resources_has_label():
        missing.append("app/src/main/res/xml/theme_resources.xml Label")
    return missing


def _values_string_array(root: ET.Element, name: str) -> list[str]:
    for node in root.findall("string-array"):
        if node.get("name") == name:
            return [(item.text or "").strip() for item in node.findall("item")]
    return []


def _home_apply_card_errors() -> list[str]:
    errors: list[str] = []
    if not HOME_SETUP_XML.exists():
        return [f"missing {_display_path(HOME_SETUP_XML)}"]
    try:
        root = ET.parse(HOME_SETUP_XML).getroot()
    except ET.ParseError as exc:
        return [f"{_display_path(HOME_SETUP_XML)} is malformed: {exc}"]

    arrays = {
        name: _values_string_array(root, name)
        for name in (
            "home_list_titles",
            "home_list_descriptions",
            "home_list_icons",
            "home_list_links",
        )
    }
    lengths = {name: len(values) for name, values in arrays.items()}
    if len(set(lengths.values())) != 1:
        errors.append(f"home list arrays must have equal lengths: {lengths}")

    links = set(arrays["home_list_links"])
    for slug in LAUNCHER_APPLY_SLUGS:
        link = f"{LAUNCHER_APPLY_SCHEME}://{LAUNCHER_APPLY_HOST}/{slug}"
        if link not in links:
            errors.append(f"missing launcher apply home card link: {link}")
    return errors


def _about_credits_errors() -> list[str]:
    """Frames 3.8.0's AboutActivity shows no pack credit unless the five arrays line up."""
    try:
        root = ET.parse(ABOUT_SETUP_XML).getroot()
    except (OSError, ET.ParseError) as exc:
        return [f"cannot read {_display_path(ABOUT_SETUP_XML)}: {exc}"]
    lengths = {name: len(_values_string_array(root, name)) for name in ABOUT_CREDIT_ARRAYS}
    if len(set(lengths.values())) != 1:
        return [f"about credits arrays must have equal lengths, or Frames hides every credit: {lengths}"]
    return []


def _launcher_apply_deep_link_errors() -> list[str]:
    manifest = REPO_ROOT / "app/src/main/AndroidManifest.xml"
    try:
        root = ET.parse(manifest).getroot()
    except ET.ParseError as exc:
        return [f"AndroidManifest.xml is malformed: {exc}"]

    for activity in root.iter("activity"):
        name = activity.get(f"{ANDROID_NS}name", "")
        if name not in {".LauncherApplyActivity", "com.sysadmindoc.iosicons.LauncherApplyActivity"}:
            continue
        if activity.get(f"{ANDROID_NS}exported") != "true":
            return ["LauncherApplyActivity must be exported for browsable apply links"]
        for intent_filter in activity.findall("intent-filter"):
            actions = {
                child.get(f"{ANDROID_NS}name", "")
                for child in intent_filter.findall("action")
            }
            categories = {
                child.get(f"{ANDROID_NS}name", "")
                for child in intent_filter.findall("category")
            }
            data = [
                (
                    child.get(f"{ANDROID_NS}scheme", ""),
                    child.get(f"{ANDROID_NS}host", ""),
                )
                for child in intent_filter.findall("data")
            ]
            if (
                "android.intent.action.VIEW" in actions
                and "android.intent.category.DEFAULT" in categories
                and "android.intent.category.BROWSABLE" in categories
                and (LAUNCHER_APPLY_SCHEME, LAUNCHER_APPLY_HOST) in data
            ):
                return []
        return ["LauncherApplyActivity is missing iosiconpack://apply VIEW deep-link filter"]
    return ["LauncherApplyActivity is missing from AndroidManifest.xml"]


def _launcher_apply_diagnostic_errors() -> list[str]:
    errors: list[str] = []
    try:
        activity_text = LAUNCHER_APPLY_KT.read_text(encoding="utf-8")
    except OSError as exc:
        return [f"cannot read {_display_path(LAUNCHER_APPLY_KT)}: {exc}"]

    required_activity_markers = {
        "ClipData.newPlainText": "copyable clipboard diagnostics",
        "BuildConfig.VERSION_NAME": "app version in launcher diagnostics",
        "BuildConfig.VERSION_CODE": "app version code in launcher diagnostics",
        "Build.VERSION.SDK_INT": "Android API level in launcher diagnostics",
        "Launcher slug:": "launcher slug in launcher diagnostics",
        "Target package:": "target launcher package in launcher diagnostics",
        "Resolved fallback:": "resolved fallback in launcher diagnostics",
        "Telemetry: not sent": "telemetry-free diagnostic disclosure",
        "launcher_apply_unavailable_report": "failure toast that mentions copied diagnostics",
    }
    for marker, description in required_activity_markers.items():
        if marker not in activity_text:
            errors.append(f"LauncherApplyActivity missing {description}: {marker}")

    try:
        strings_text = STRINGS_XML.read_text(encoding="utf-8")
    except OSError as exc:
        errors.append(f"cannot read {_display_path(STRINGS_XML)}: {exc}")
    else:
        for marker in (
            "launcher_apply_diagnostics_clip_label",
            "launcher_apply_unavailable_report",
            "launcher_apply_unknown_report",
        ):
            if marker not in strings_text:
                errors.append(f"strings.xml missing launcher diagnostic string: {marker}")

    try:
        template_text = BUG_REPORT_TEMPLATE.read_text(encoding="utf-8")
    except OSError as exc:
        errors.append(f"cannot read {_display_path(BUG_REPORT_TEMPLATE)}: {exc}")
    else:
        for marker in ("launcher-diagnostics", "Launcher apply diagnostics", "local-only"):
            if marker not in template_text:
                errors.append(f"bug report template missing launcher diagnostic marker: {marker}")

    return errors


def cmd_launcher_compat_check(args: argparse.Namespace) -> int:  # noqa: ARG001
    errors: list[str] = []
    filters = _manifest_filters(errors)
    core_missing = _launcher_core_resources_present()
    if core_missing:
        errors.extend(f"launcher core resource missing: {item}" for item in core_missing)
    errors.extend(_home_apply_card_errors())
    errors.extend(_about_credits_errors())
    errors.extend(_launcher_apply_deep_link_errors())
    errors.extend(_launcher_apply_diagnostic_errors())

    checks: list[tuple[str, bool, str]] = [
        (
            "ADW/generic theme",
            _has_intent_filter(
                filters,
                {"org.adw.launcher.THEMES"},
                {"android.intent.category.DEFAULT"},
            ),
            "org.adw.launcher.THEMES + DEFAULT",
        ),
        (
            "ADW icon picker",
            _has_intent_filter(
                filters,
                {"org.adw.launcher.icons.ACTION_PICK_ICON"},
                {"android.intent.category.DEFAULT"},
            ),
            "org.adw.launcher.icons.ACTION_PICK_ICON + DEFAULT",
        ),
        (
            "Nova Launcher",
            _has_intent_filter(filters, {"android.intent.action.MAIN"}, {"com.teslacoilsw.launcher.THEME"})
            and _has_intent_filter(
                filters,
                {"com.novalauncher.THEME"},
                {"com.novalauncher.category.CUSTOM_ICON_PICKER"},
            ),
            "MAIN + com.teslacoilsw.launcher.THEME and Nova custom picker",
        ),
        (
            "Lawnchair",
            _has_intent_filter(
                filters,
                {"ch.deletescape.lawnchair.ICONPACK"},
                {"ch.deletescape.lawnchair.PICK_ICON"},
            ),
            "ch.deletescape.lawnchair.ICONPACK + PICK_ICON",
        ),
        (
            "Lawnchair themed icons",
            GRAYSCALE_ICON_MAP_XML.exists()
            and _has_intent_filter(
                filters,
                {"app.lawnchair.icons.THEMED_ICON"},
                {"android.intent.category.DEFAULT"},
            ),
            "app.lawnchair.icons.THEMED_ICON + DEFAULT and res/xml/grayscale_icon_map.xml",
        ),
        (
            "Smart Launcher",
            _has_intent_filter(
                filters,
                {
                    "ginlemon.smartlauncher.THEMES",
                    "ginlemon.smartlauncher.BUBBLESTYLE",
                    "ginlemon.smartlauncher.BUBBLEICONS",
                },
                {"android.intent.category.DEFAULT"},
            ),
            "Smart Launcher theme/bubble actions + DEFAULT",
        ),
        (
            "OnePlus Launcher",
            _has_intent_filter(
                filters,
                {"net.oneplus.launcher.icons.ACTION_PICK_ICON"},
                {"android.intent.category.DEFAULT"},
            ),
            "net.oneplus.launcher.icons.ACTION_PICK_ICON + DEFAULT",
        ),
        (
            "Moto Launcher",
            _has_intent_filter(
                filters,
                {"com.motorola.launcher.ACTION_ICON_PACK"},
                {"android.intent.category.DEFAULT"},
            ),
            "com.motorola.launcher.ACTION_ICON_PACK + DEFAULT",
        ),
        (
            "Samsung One UI",
            not core_missing
            and _has_intent_filter(
                filters,
                {"org.adw.launcher.THEMES"},
                {"android.intent.category.DEFAULT"},
            ),
            "generic icon-pack resources + ADW theme compatibility channel",
        ),
        (
            "Niagara Launcher",
            not core_missing
            and _has_intent_filter(
                filters,
                {"org.adw.launcher.THEMES"},
                {"android.intent.category.DEFAULT"},
            ),
            "generic ADW theme compatibility channel",
        ),
        (
            "Pixel Launcher",
            _has_intent_filter(
                filters,
                {"com.google.android.apps.nexuslauncher.ACTION_ICON_PACK"},
                {"android.intent.category.DEFAULT"},
            ),
            "com.google.android.apps.nexuslauncher.ACTION_ICON_PACK + DEFAULT",
        ),
        (
            "Holo/LauncherPro generic",
            _has_intent_filter(
                filters,
                {"android.intent.action.MAIN"},
                {"com.fede.launcher.THEME_ICONPACK"},
            ),
            "MAIN + com.fede.launcher.THEME_ICONPACK",
        ),
    ]

    print("launcher compatibility smoke matrix")
    for name, ok, evidence in checks:
        print(f"  {'OK' if ok else 'FAIL'}  {name}: {evidence}")
        if not ok:
            errors.append(f"{name}: missing {evidence}")

    if errors:
        print("launcher compatibility check: FAIL", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    print("launcher compatibility check: OK")
    return 0


ERA_DELTA_ORDER: tuple[str, ...] = tuple(
    prefix for prefix in reversed(ERA_PREFIXES) if prefix != TP_PREFIX
)


def _era_delta_report(drawable_dir: Path = DRAWABLE_HDPI) -> list[dict[str, object]]:
    """Mean per-pixel RGB difference between every pair of eras.

    Each icon is flattened onto black (so clipped corners count as a visible
    difference), then compared with the same app in the other era. The result
    is the mean absolute channel difference over all shared apps, in percent
    of full scale.
    """
    Image, ImageChops, _ = _preview_pillow_modules()
    from PIL import ImageStat  # type: ignore

    images: dict[str, dict[str, object]] = {prefix: {} for prefix in ERA_DELTA_ORDER}
    for path in _preview_png_paths(drawable_dir):
        prefix = next((p for p in ERA_DELTA_ORDER if path.stem.startswith(p)), "")
        if not prefix or _is_dynamic_variant(path.stem):
            continue
        with Image.open(path) as raw:
            icon = raw.convert("RGBA")
        flat = Image.new("RGB", icon.size, (0, 0, 0))
        flat.paste(icon, mask=icon.getchannel("A"))
        images[prefix][path.stem.removeprefix(prefix)] = flat

    report: list[dict[str, object]] = []
    for index, left in enumerate(ERA_DELTA_ORDER):
        for right in ERA_DELTA_ORDER[index + 1:]:
            shared = sorted(set(images[left]) & set(images[right]))
            if not shared:
                continue
            total = 0.0
            for app in shared:
                a = images[left][app]
                b = images[right][app]
                if a.size != b.size:
                    b = b.resize(a.size)
                means = ImageStat.Stat(ImageChops.difference(a, b)).mean
                total += sum(means) / len(means)
            report.append(
                {
                    "left": left.rstrip("_"),
                    "right": right.rstrip("_"),
                    "apps": len(shared),
                    "mean_delta_pct": round(total / len(shared) / 255 * 100, 2),
                }
            )
    return report


def _print_era_delta_report(report: list[dict[str, object]]) -> None:
    if not report:
        print("era delta: no era pairs share an app")
        return
    apps = max(int(row["apps"]) for row in report)
    print(f"era delta (mean per-pixel RGB difference, up to {apps} shared apps per pair):")
    for row in report:
        print(f"  {row['left']:<9} vs {row['right']:<9} {float(row['mean_delta_pct']):>6.2f}%")


def cmd_preview_regression(args: argparse.Namespace) -> int:
    baseline = _repo_relative_path(
        getattr(args, "baseline", None) or str(PREVIEW_REGRESSION_BASELINE)
    )
    current_output = getattr(args, "current_output", None)
    diff_limit = int(getattr(args, "diff_limit", 20) or 20)
    skip_tint_contrast = bool(getattr(args, "skip_tint_contrast", False))

    try:
        manifest = _preview_regression_manifest()
    except (RuntimeError, OSError, ValueError) as exc:
        print(f"preview regression check: FAIL ({exc})", file=sys.stderr)
        return 1

    tint_audit: dict[str, object] | None = None
    if not skip_tint_contrast:
        try:
            tint_audit = _tint_contrast_audit()
        except (OSError, ET.ParseError, ValueError) as exc:
            print(f"tint contrast check: FAIL ({exc})", file=sys.stderr)
            return 1

    if current_output:
        output_path = _repo_relative_path(current_output)
        output_manifest = dict(manifest)
        if tint_audit is not None:
            output_manifest["tint_contrast"] = {
                key: value for key, value in tint_audit.items() if key != "entries"
            }
        _write(output_path, json.dumps(output_manifest, indent=2, sort_keys=True) + "\n")
        print(f"preview regression check: wrote current manifest {_display_path(output_path)}")

    if tint_audit is not None and tint_audit.get("findings"):
        findings = tint_audit.get("findings")
        count = len(findings) if isinstance(findings, list) else 0
        print(f"tint contrast check: FAIL ({count} findings)", file=sys.stderr)
        _print_tint_contrast_findings(tint_audit, diff_limit)
        return 1

    if getattr(args, "update_baseline", False):
        _write(baseline, json.dumps(manifest, indent=2, sort_keys=True) + "\n")
        print(
            "preview regression check: updated "
            f"{_display_path(baseline)} ({manifest['entry_count']} drawables x {len(PREVIEW_MASKS)} masks)"
        )
        return 0

    if not baseline.exists():
        print(f"preview regression check: FAIL missing baseline {_display_path(baseline)}", file=sys.stderr)
        print("  run `python scripts/icontool.py preview-regression --update-baseline`", file=sys.stderr)
        return 1

    try:
        expected = json.loads(_read(baseline))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"preview regression check: FAIL cannot read baseline ({exc})", file=sys.stderr)
        return 1

    diff = _preview_manifest_diff(expected, manifest)
    if _preview_has_diff(diff):
        print("preview regression check: FAIL")
        _print_preview_diff(diff, diff_limit)
        if not current_output:
            print("  add --current-output build/preview-regression-current.json for a full current manifest")
        print("  update the baseline only after visually accepting the icon/mask changes")
        return 1

    print(f"preview regression check: OK ({manifest['entry_count']} drawables x {len(PREVIEW_MASKS)} masks)")
    if tint_audit is not None:
        print(
            "tint contrast check: OK "
            f"({tint_audit['entry_count']} monochrome drawables x "
            f"{tint_audit['simulation_count']} wallpaper/theme simulations; "
            f"min {tint_audit['min_observed_contrast_ratio']}:1)"
        )

    era_delta = _era_delta_report()
    _print_era_delta_report(era_delta)
    min_era_delta = getattr(args, "min_era_delta", None)
    if min_era_delta is not None:
        too_close = [row for row in era_delta if float(row["mean_delta_pct"]) < float(min_era_delta)]
        if too_close:
            print(f"era delta check: FAIL ({len(too_close)} pair(s) under {float(min_era_delta):.2f}%)", file=sys.stderr)
            for row in too_close:
                print(f"  - {row['left']} vs {row['right']}: {float(row['mean_delta_pct']):.2f}%", file=sys.stderr)
            return 1
        print(f"era delta check: OK (every pair at least {float(min_era_delta):.2f}%)")
    return 0


def cmd_icon_quality_audit(args: argparse.Namespace) -> int:
    limit = int(getattr(args, "limit", 25) or 25)
    fail_on = str(getattr(args, "fail_on", "critical") or "critical")
    max_findings = getattr(args, "max_findings", None)

    try:
        findings = _quality_findings(
            source_min_px=int(getattr(args, "source_min_px", ICON_QUALITY_SOURCE_MIN_PX)),
            weak_contrast_ratio=float(getattr(args, "weak_contrast_ratio", ICON_QUALITY_WEAK_CONTRAST_RATIO)),
            low_alpha_coverage=float(getattr(args, "low_alpha_coverage", ICON_QUALITY_LOW_ALPHA_COVERAGE)),
            corner_opaque_px=int(getattr(args, "corner_opaque_px", ICON_QUALITY_CORNER_OPAQUE_PX)),
            squircle_leak_ratio=float(getattr(args, "squircle_leak_ratio", ICON_QUALITY_SQUIRCLE_LEAK_RATIO)),
        )
    except (RuntimeError, OSError, ValueError) as exc:
        print(f"icon quality audit: FAIL ({exc})", file=sys.stderr)
        return 1

    severity_counts = {severity: 0 for severity in ICON_QUALITY_SEVERITY_RANK}
    for finding in findings:
        severity_counts[finding.severity] += 1

    output = {
        "schema": 1,
        "source": "app/src/main/res/drawable-xxxhdpi",
        "findings": [finding.to_json() for finding in findings],
        "severity_counts": severity_counts,
        "thresholds": {
            "source_min_px": int(getattr(args, "source_min_px", ICON_QUALITY_SOURCE_MIN_PX)),
            "weak_contrast_ratio": float(getattr(args, "weak_contrast_ratio", ICON_QUALITY_WEAK_CONTRAST_RATIO)),
            "low_alpha_coverage": float(getattr(args, "low_alpha_coverage", ICON_QUALITY_LOW_ALPHA_COVERAGE)),
            "corner_opaque_px": int(getattr(args, "corner_opaque_px", ICON_QUALITY_CORNER_OPAQUE_PX)),
            "squircle_leak_ratio": float(getattr(args, "squircle_leak_ratio", ICON_QUALITY_SQUIRCLE_LEAK_RATIO)),
            "fail_on": fail_on,
            "max_findings": max_findings,
        },
    }

    json_output = getattr(args, "json_output", None)
    if json_output:
        output_path = _repo_relative_path(json_output)
        _write(output_path, json.dumps(output, indent=2, sort_keys=True) + "\n")
        print(f"icon quality audit: wrote {_display_path(output_path)}")

    print("icon quality audit")
    print(
        "  findings: "
        f"{severity_counts['critical']} critical, {severity_counts['high']} high, "
        f"{severity_counts['medium']} medium, {severity_counts['low']} low"
    )

    if findings:
        for finding in findings[:limit]:
            print(f"  - [{finding.severity} score={finding.score}] {finding.drawable}")
            for reason in finding.reasons:
                print(f"      {reason}")
        if len(findings) > limit:
            print(f"  ... {len(findings) - limit} more finding(s); rerun with --limit {len(findings)} for all")
    else:
        print("  no review findings")

    should_fail = False
    if fail_on != "off":
        threshold_rank = ICON_QUALITY_SEVERITY_RANK[fail_on]
        should_fail = any(ICON_QUALITY_SEVERITY_RANK[finding.severity] >= threshold_rank for finding in findings)
    if max_findings is not None and len(findings) > int(max_findings):
        should_fail = True

    if should_fail:
        print("icon quality audit: FAIL", file=sys.stderr)
        return 1

    print("icon quality audit: OK")
    return 0


def _docs_visual_start_server():
    import functools
    import threading
    from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

    class QuietHandler(SimpleHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return

    handler = functools.partial(QuietHandler, directory=str(REPO_ROOT))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, server.server_address[1]


def _docs_visual_route(route) -> None:
    import base64

    url = route.request.url
    if url.startswith(f"{GITHUB_API_ROOT}/repos/{GITHUB_REPO}/issues"):
        route.fulfill(
            status=200,
            content_type="application/json",
            body="[]",
            headers={"Access-Control-Allow-Origin": "*"},
        )
        return
    if url.startswith("https://raw.githubusercontent.com/"):
        transparent_png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAFgwJ/l3Fo"
            "GQAAAABJRU5ErkJggg=="
        )
        route.fulfill(status=200, content_type="image/png", body=transparent_png)
        return
    route.continue_()


def _docs_visual_check_base(page, page_name: str) -> list[str]:
    errors: list[str] = []
    title = page.title()
    if page_name == "index.html" and "Icon Browser" not in title:
        errors.append(f"{page_name}: title mismatch: {title!r}")
    if page_name == "requests.html" and "Icon Requests" not in title:
        errors.append(f"{page_name}: title mismatch: {title!r}")
    body_text = page.evaluate("() => document.body.innerText.trim()")
    if len(body_text) < 40:
        errors.append(f"{page_name}: rendered body is unexpectedly small")
    horizontal_overflow = page.evaluate("() => document.documentElement.scrollWidth > window.innerWidth + 1")
    if horizontal_overflow:
        errors.append(f"{page_name}: horizontal overflow detected")
    return errors


def _docs_visual_check_gallery(page) -> list[str]:
    errors: list[str] = []
    page.locator("#search").fill("safari")
    search_value = page.evaluate("() => document.querySelector('#search')?.value || ''")
    if search_value != "safari":
        errors.append("docs/index.html: search input did not retain typed query")
    status = page.evaluate("() => document.querySelector('#gallery-result-status')?.textContent || ''")
    if "Showing" not in status:
        errors.append(f"docs/index.html: gallery status did not update after search: {status!r}")

    filter_button = page.locator('.filter-btn[data-era="ios-17"]')
    filter_button.click()
    filter_pressed = page.evaluate("() => document.querySelector('.filter-btn[data-era=\"ios-17\"]')?.getAttribute('aria-pressed')")
    if filter_pressed != "true":
        errors.append("docs/index.html: era filter did not set aria-pressed=true")

    compare_tab = page.locator("#tab-compare")
    compare_tab.click()
    compare_visible = page.evaluate("() => !document.querySelector('#compare-view')?.hidden")
    if not compare_visible:
        errors.append("docs/index.html: compare tab did not reveal compare view")
    browse_tab = page.locator("#tab-browse")
    browse_tab.click()
    browse_visible = page.evaluate("() => !document.querySelector('#browse-view')?.hidden")
    if not browse_visible:
        errors.append("docs/index.html: browse tab did not restore browse view")
    return errors


def _docs_visual_check_requests(page) -> list[str]:
    errors: list[str] = []
    page.locator("#search").fill("cafe")
    search_value = page.evaluate("() => document.querySelector('#search')?.value || ''")
    if search_value != "cafe":
        errors.append("docs/requests.html: search input did not retain typed query")
    page.locator("#sort").select_option("newest")
    sort_value = page.evaluate("() => document.querySelector('#sort')?.value || ''")
    if sort_value != "newest":
        errors.append("docs/requests.html: sort select did not accept newest")
    label_filter_count = page.locator("#label-filter").count()
    if label_filter_count != 1:
        errors.append("docs/requests.html: label filter is missing")
    status = page.evaluate("() => document.querySelector('#request-status')?.textContent || ''")
    if "requests shown" not in status:
        errors.append(f"docs/requests.html: request status did not update: {status!r}")
    return errors


DOCS_GALLERY_LABEL_SELECTORS = ".cmp-table thead th, .era-badge, .comp-badge, .cmp-missing, .next-release"
DOCS_MIN_TEXT_CONTRAST = 4.5

_DOCS_CONTRAST_JS = """
(selectors) => {
    const parse = (value) => {
        const match = value.match(/rgba?\\(([^)]+)\\)/);
        if (!match) return null;
        const parts = match[1].split(/[\\s,\\/]+/).filter(Boolean).map(Number);
        return [parts[0], parts[1], parts[2], parts.length > 3 ? parts[3] : 1];
    };
    const over = (top, alpha, bottom) => top.map((channel, i) => channel * alpha + bottom[i] * (1 - alpha));
    const luminance = (rgb) => {
        const [r, g, b] = rgb.map((channel) => {
            const c = channel / 255;
            return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
        });
        return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const results = [];
    for (const element of document.querySelectorAll(selectors)) {
        const text = element.textContent.trim();
        if (!text) continue;
        // Walk up to the first fully opaque, unfaded background, then paint
        // back down: opacity fades a node and everything inside it.
        const chain = [];
        for (let node = element; node; node = node.parentElement) {
            const style = getComputedStyle(node);
            const background = parse(style.backgroundColor);
            const nodeOpacity = Number(style.opacity);
            chain.push([background, nodeOpacity]);
            if (background && background[3] >= 1 && nodeOpacity >= 1) break;
        }
        let backdrop = [255, 255, 255];
        let fade = 1;
        for (let i = chain.length - 1; i >= 0; i--) {
            const [background, nodeOpacity] = chain[i];
            fade *= nodeOpacity;
            if (background && background[3] > 0) {
                backdrop = over(background.slice(0, 3), background[3] * fade, backdrop);
            }
        }
        const colour = parse(getComputedStyle(element).color);
        if (!colour) continue;
        const ink = over(colour.slice(0, 3), colour[3] * fade, backdrop);
        const [light, dark] = [luminance(ink), luminance(backdrop)].sort((a, b) => b - a);
        results.push({ cls: element.className || element.tagName.toLowerCase(), text, ratio: (light + 0.05) / (dark + 0.05) });
    }
    return results;
}
"""


def _docs_visual_check_contrast(page) -> list[str]:
    """Measure rendered text contrast of the gallery's era labels in the current theme."""
    results = page.evaluate(_DOCS_CONTRAST_JS, DOCS_GALLERY_LABEL_SELECTORS)
    if not results:
        return ["docs/index.html: contrast check found no era labels to measure"]
    failures: dict[str, float] = {}
    for result in results:
        if result["ratio"] < DOCS_MIN_TEXT_CONTRAST:
            key = f'{result["cls"]} "{result["text"]}"'
            failures[key] = min(result["ratio"], failures.get(key, result["ratio"]))
    errors = [
        f"docs/index.html: {key} text contrast {ratio:.2f}:1 is under {DOCS_MIN_TEXT_CONTRAST}:1"
        for key, ratio in sorted(failures.items(), key=lambda item: item[1])
    ]
    if len(errors) > 8:
        errors = errors[:8] + [f"docs/index.html: {len(errors) - 8} more labels under {DOCS_MIN_TEXT_CONTRAST}:1"]
    return errors


def cmd_docs_visual_smoke(args: argparse.Namespace) -> int:
    try:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
        from playwright.sync_api import sync_playwright
    except ImportError:
        print(
            "docs visual smoke: Playwright is required. Install with "
            "`python -m pip install -r requirements.txt` and `python -m playwright install chromium`.",
            file=sys.stderr,
        )
        return 1

    screenshot_dir = _repo_relative_path(args.screenshot_dir) if args.screenshot_dir else None
    if screenshot_dir:
        screenshot_dir.mkdir(parents=True, exist_ok=True)

    server, port = _docs_visual_start_server()
    errors: list[str] = []
    rows: list[str] = []
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            for page_name in ("index.html", "requests.html"):
                for theme in DOCS_VISUAL_THEMES:
                    for viewport_name, width, height in DOCS_VISUAL_VIEWPORTS:
                        label = f"docs/{page_name} {theme} {viewport_name}"
                        context = browser.new_context(
                            viewport={"width": width, "height": height},
                            color_scheme=theme,
                        )
                        context.route("**/*", _docs_visual_route)
                        page = context.new_page()
                        console_messages: list[str] = []
                        page.on(
                            "console",
                            lambda msg, bucket=console_messages: (
                                bucket.append(f"{msg.type}: {msg.text}")
                                if msg.type in {"error", "warning", "warn"}
                                else None
                            ),
                        )
                        page.on("pageerror", lambda exc, bucket=console_messages: bucket.append(f"pageerror: {exc}"))
                        try:
                            page.goto(f"http://127.0.0.1:{port}/docs/{page_name}", wait_until="domcontentloaded")
                            try:
                                page.wait_for_load_state("networkidle", timeout=5000)
                            except PlaywrightTimeoutError:
                                pass
                            page_errors = _docs_visual_check_base(page, page_name)
                            if page_name == "index.html":
                                page_errors.extend(_docs_visual_check_contrast(page))
                                page_errors.extend(_docs_visual_check_gallery(page))
                            else:
                                page_errors.extend(_docs_visual_check_requests(page))
                            page_errors.extend(f"{page_name}: console {message}" for message in console_messages)
                            if screenshot_dir:
                                screenshot = screenshot_dir / f"{page_name.removesuffix('.html')}-{theme}-{viewport_name}.png"
                                page.screenshot(path=str(screenshot), full_page=False)
                        except (PlaywrightError, OSError) as exc:
                            page_errors = [f"{label}: {exc}"]
                        finally:
                            context.close()

                        if page_errors:
                            errors.extend(f"{label}: {error}" for error in page_errors)
                            rows.append(f"FAIL {label}")
                        else:
                            rows.append(f"OK   {label}")
            browser.close()
    except PlaywrightError as exc:
        errors.append(
            "Playwright could not launch Chromium. Run "
            "`python -m playwright install chromium` if the browser bundle is missing. "
            f"Details: {exc}"
        )
    finally:
        server.shutdown()
        server.server_close()

    print("docs visual smoke")
    for row in rows:
        print(f"  {row}")
    if screenshot_dir:
        print(f"  screenshots: {_display_path(screenshot_dir)}")
    if errors:
        print("docs visual smoke: FAIL", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1
    print("docs visual smoke: OK")
    return 0


def cmd_pseudo_locale_check(args: argparse.Namespace) -> int:
    report = getattr(args, "report", None) or getattr(args, "pseudo_report", None)
    warning_limit = int(getattr(args, "warning_limit", 20) or 20)
    fail_on_warnings = bool(getattr(args, "fail_on_warnings", False))

    with tempfile.TemporaryDirectory(prefix="iosicons-pseudo-locale-") as tmp:
        audit = _pseudo_locale_audit(output_dir=Path(tmp))

    if report:
        report_path = _repo_relative_path(report)
        report_payload = {
            key: value for key, value in audit.items() if key != "generated_files"
        }
        _write(report_path, json.dumps(report_payload, indent=2, sort_keys=True) + "\n")
        print(f"pseudo-locale check: wrote report {_display_path(report_path)}")

    errors = audit.get("errors") or []
    warnings = audit.get("warnings") or []
    if errors:
        print("pseudo-locale check: FAIL", file=sys.stderr)
        for error in list(errors)[:warning_limit]:
            print(f"  - {error}", file=sys.stderr)
        if len(errors) > warning_limit:
            print(f"  - ... {len(errors) - warning_limit} more", file=sys.stderr)
        return 1

    if warnings:
        print(f"pseudo-locale check: {len(warnings)} clipping-risk warning(s)")
        for warning in list(warnings)[:warning_limit]:
            index = warning.get("index")
            index_text = f"[{index}]" if index is not None else ""
            print(
                "  - "
                f"{warning.get('source')}:{warning.get('name')}{index_text} "
                f"pseudo {warning.get('pseudo_length')} chars > limit {warning.get('limit')}"
            )
        if len(warnings) > warning_limit:
            print(f"  - ... {len(warnings) - warning_limit} more")
        if fail_on_warnings:
            return 1

    print(
        "pseudo-locale check: OK "
        f"({audit['android_value_count']} Android values, "
        f"{audit['docs_segment_count']} docs text segments, "
        f"{len(PSEUDO_LOCALES)} app locales, {len(PSEUDO_DOC_DIRS)} docs locales)"
    )
    return 0


def cmd_localization_check(args: argparse.Namespace) -> int:
    validator = REPO_ROOT / "scripts" / "validate_localization.py"
    if not validator.exists():
        print("localization check: validator not found", file=sys.stderr)
        return 1
    result = subprocess.run([sys.executable, str(validator)])
    if result.returncode != 0:
        return result.returncode
    if bool(getattr(args, "skip_pseudo_locale", False)):
        return 0
    return cmd_pseudo_locale_check(args)


def cmd_style_prototypes(args: argparse.Namespace) -> int:
    """Generate local sharp/line/filled themed-icon style prototypes."""
    command = [
        sys.executable,
        str(REPO_ROOT / "scripts" / "gen_style_prototypes.py"),
        "--output",
        args.output,
        "--limit",
        str(args.limit),
    ]
    for drawable in args.drawable:
        command.extend(["--drawable", drawable])
    if args.check:
        command.append("--check")
    return subprocess.run(command, cwd=REPO_ROOT).returncode
