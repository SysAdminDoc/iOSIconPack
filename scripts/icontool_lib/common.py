"""Paths, era tables and file helpers shared by every icontool command."""

from __future__ import annotations

import json
import os
import re
import tempfile
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parents[2]
RES_XML = REPO_ROOT / "app/src/main/res/xml"
ASSETS = REPO_ROOT / "app/src/main/assets"
DRAWABLE_HDPI = REPO_ROOT / "app/src/main/res/drawable-xxxhdpi"
RASTER_SUFFIXES: tuple[str, ...] = (".webp", ".png")
DRAWABLE_VEC = REPO_ROOT / "app/src/main/res/drawable"

APPFILTER_RES = RES_XML / "appfilter.xml"
DRAWABLE_XML_RES = RES_XML / "drawable.xml"
APPMAP_XML = RES_XML / "appmap.xml"
GRAYSCALE_ICON_MAP_XML = RES_XML / "grayscale_icon_map.xml"
ICON_PACK_XML = REPO_ROOT / "app/src/main/res/values/icon_pack.xml"
PREVIEW_REGRESSION_BASELINE = REPO_ROOT / "scripts/preview_regression_baseline.json"
ICON_QUALITY_SOURCE_MIN_PX = 512
ICON_QUALITY_WEAK_CONTRAST_RATIO = 1.35
ICON_QUALITY_LOW_ALPHA_COVERAGE = 0.28
ICON_QUALITY_CORNER_OPAQUE_PX = 80
ICON_QUALITY_SQUIRCLE_LEAK_RATIO = 0.08
GITHUB_REPO = "SysAdminDoc/iOSIconPack"
GITHUB_API_ROOT = "https://api.github.com"
ANDROID_NS = "{http://schemas.android.com/apk/res/android}"

# ---------------------------------------------------------------------------
# Era / category metadata
# ---------------------------------------------------------------------------

# Order matters: ios26_lg_ must be checked before ios26_ (longer prefix first).
ERA_PREFIXES: tuple[str, ...] = (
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

ERA_CATEGORY: dict[str, str] = {
    "ios18_": "iOS 18",
    "ios18dark_": "iOS 18 Dark",
    "ios18tint_": "iOS 18 Tinted",
    "ios17_": "iOS 17",
    "ios16_": "iOS 16",
    "ios15_": "iOS 15",
    "ios14_": "iOS 14",
    "ios26_lg_": "iOS 26 Liquid Glass",
    "ios26clear_": "iOS 26 Clear",
    "ios26tint_": "iOS 26 Tinted",
    "ios27_": "iOS 27",
    "tp_": "Third Party",
}

# tp_ and ph_ icons live only in appfilter.xml + on disk, never in drawable.xml.
TP_PREFIX = "tp_"
PLACEHOLDER_PREFIX = "ph_"
GLYPH_PREFIX = "glyph_"
GLYPH_CATEGORY = "Glyph"
DYNAMIC_VARIANT_RE = re.compile(r"calendar_(?:[1-9]|[12][0-9]|3[01])$|_dynamic(?:_face)?$")


def _is_dynamic_variant(drawable: str) -> bool:
    """True for calendar day and dynamic clock drawables (see DYNAMIC_VARIANT_RE)."""
    return bool(DYNAMIC_VARIANT_RE.search(drawable))


def _era_prefix(drawable: str) -> str:
    for prefix in ERA_PREFIXES:
        if drawable.startswith(prefix):
            return prefix
    return ""


def _category_title(drawable: str) -> str:
    if drawable.startswith(GLYPH_PREFIX):
        return GLYPH_CATEGORY
    return ERA_CATEGORY.get(_era_prefix(drawable), "")


# ---------------------------------------------------------------------------
# Generic XML helpers
# ---------------------------------------------------------------------------

def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _write_atomic(path: Path, content: str) -> None:
    """Write *content* to *path* atomically using a temp file + os.replace."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".icontool.tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _write(path: Path, content: str) -> None:
    _write_atomic(path, content)


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _required_match(label: str, path: Path, pattern: str, errors: list[str]) -> str:
    if not path.exists():
        errors.append(f"{label}: missing {path.relative_to(REPO_ROOT)}")
        return ""
    content = _read(path)
    match = re.search(pattern, content, re.MULTILINE | re.DOTALL)
    if not match:
        errors.append(f"{label}: pattern not found in {path.relative_to(REPO_ROOT)}")
        return ""
    return match.group(1).strip()


def _repo_relative_path(raw: str) -> Path:
    path = Path(raw)
    return path if path.is_absolute() else REPO_ROOT / path


def _display_path(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def _preview_png_paths(drawable_dir: Path = DRAWABLE_HDPI) -> list[Path]:
    return sorted(
        path for path in drawable_dir.iterdir()
        if path.is_file() and path.suffix.lower() in RASTER_SUFFIXES
    )


def _xml_local_name(element: ET.Element) -> str:
    return str(element.tag).rsplit("}", 1)[-1]


def _android_attr(element: ET.Element, name: str, default: str | None = None) -> str | None:
    return element.get(f"{ANDROID_NS}{name}") or element.get(name) or default


def _github_json(repo: str, endpoint: str, errors: list[str]) -> object | None:
    url = f"{GITHUB_API_ROOT}/repos/{repo}/{endpoint.lstrip('/')}"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "iOSIconPack-icontool",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace").strip()
        errors.append(f"GitHub API {endpoint}: HTTP {exc.code} {exc.reason} {detail}")
    except urllib.error.URLError as exc:
        errors.append(f"GitHub API {endpoint}: {exc.reason}")
    except json.JSONDecodeError as exc:
        errors.append(f"GitHub API {endpoint}: invalid JSON: {exc}")
    return None


def _print_bullets(items: list[str] | tuple[str, ...], indent: str = "  - ") -> None:
    for item in items:
        print(f"{indent}{item}")


def _format_bytes(size: int) -> str:
    mib = size / (1024 * 1024)
    return f"{mib:.2f} MiB ({size:,} bytes)"


def _fetch_text(url: str, timeout: float) -> tuple[str | None, str | None]:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "iOSIconPack-icontool"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                return None, f"HTTP {response.status}"
            return response.read().decode("utf-8", errors="replace"), None
    except urllib.error.HTTPError as exc:
        return None, f"HTTP {exc.code}"
    except urllib.error.URLError as exc:
        return None, str(exc.reason)
    except TimeoutError:
        return None, "timed out"
