#!/usr/bin/env python3
"""icontool — contributor helper for iOSIconPack.

Manages appfilter.xml, drawable.xml, and appmap.xml atomically so contributors
don't have to edit four files by hand for every new icon.

Commands
--------
  add      Add a new icon and its component mapping(s)
  link     Alias an existing drawable to additional components
  remove   Remove component mappings (optionally prune drawable.xml)
  rebuild  Sync drawable.xml with files on disk (batch-add missing entries)
  sync     Sync assets/ copies to match res/xml/ (fixes drift)
  check    Run the full XML validator (validate_appfilter.py)
  placeholder  Generate a ph_* letter-tile placeholder and optional mapping
  widget-export  Export KWGT/Kustom and Rainmeter icon catalog assets
  wallpaper-generate  Generate or check bundled original wallpaper assets
  style-prototypes  Generate sharp/line/filled local themed-icon prototypes
  localization-check  Verify Crowdin config and localizable Android resources
  pseudo-locale-check  Generate temporary expanded/RTL pseudo-locales
  launcher-compat-check  Verify launcher intent/resource compatibility signals
  release-check  Verify release version metadata and git tag alignment
  release-channel-check  Verify GitHub Releases latest tag/assets
  preview-regression  Diff icon renders and themed-icon tint contrast
  icon-quality-audit  Rank shipped icons that need maintainer review
  docs-visual-smoke  Render docs pages across viewports/themes and test controls
  developer-verification-check  Report Android developer verification readiness
  request-audit  Audit open icon requests against appfilter.xml
  package-inventory-import  Convert local package inventories into icon-request records
  request-zip-import  Turn emailed in-app request ZIPs into request records
  coverage-gap  Score high-value missing package coverage from requests and public icon packs
  maven-provenance-check  Verify Maven repository/artifact provenance
  dependency-audit  Check core dependency versions and OSV advisories
  toolchain-upgrade-rehearsal  Rehearse version bumps in a temporary worktree
  publish-check  Verify official publish APK signing inputs and fingerprint
  preflight  Run local release validators, Gradle checks, and APK size gate

Examples
--------
  # Add a new stock icon that already has a PNG in drawable-xxxhdpi:
  python3 scripts/icontool.py add ios18_safari \\
      -c "com.android.browser/com.android.browser.BrowserActivity"

  # Add a third-party icon with multiple component aliases:
  python3 scripts/icontool.py add tp_spotify \\
      -c "com.spotify.music/com.spotify.music.MainActivity" \\
      -c "com.spotify.music/com.spotify.music.SpotifyActivity"

  # Link an existing drawable to a new launcher variant:
  python3 scripts/icontool.py link ios18_phone \\
      -c "com.nothing.dialer/com.nothing.dialer.DialtactsActivity"

  # Remove a single component mapping:
  python3 scripts/icontool.py remove \\
      -c "com.android.browser/com.android.browser.BrowserActivity"

  # Remove all mappings for a drawable and also remove it from drawable.xml:
  python3 scripts/icontool.py remove --drawable ios18_safari --prune

  # Fix assets/ drift after a manual edit to res/xml/:
  python3 scripts/icontool.py sync

  # Validate everything:
  python3 scripts/icontool.py check
"""
from __future__ import annotations

import argparse
import concurrent.futures
import copy
import hashlib
import importlib.metadata
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parents[1]
RES_XML = REPO_ROOT / "app/src/main/res/xml"
ASSETS = REPO_ROOT / "app/src/main/assets"
DRAWABLE_HDPI = REPO_ROOT / "app/src/main/res/drawable-xxxhdpi"
# Shipped icons are lossless WebP; PNG is still read so a dropped-in PNG is
# found (validate_drawables.py then asks for `fetch_icons.py --convert-png`).
ICON_SUFFIX = ".webp"
RASTER_SUFFIXES: tuple[str, ...] = (".webp", ".png")
DRAWABLE_VEC = REPO_ROOT / "app/src/main/res/drawable"
RES_VALUES = REPO_ROOT / "app/src/main/res/values"

APPFILTER_RES = RES_XML / "appfilter.xml"
APPFILTER_ASSET = ASSETS / "appfilter.xml"
DRAWABLE_XML_RES = RES_XML / "drawable.xml"
DRAWABLE_XML_ASSET = ASSETS / "drawable.xml"
APPMAP_XML = RES_XML / "appmap.xml"
GRAYSCALE_ICON_MAP_XML = RES_XML / "grayscale_icon_map.xml"
ICON_PACK_XML = REPO_ROOT / "app/src/main/res/values/icon_pack.xml"
MYAPP_KT = REPO_ROOT / "buildSrc/src/main/java/MyApp.kt"
VERSIONS_KT = REPO_ROOT / "buildSrc/src/main/java/Versions.kt"
REQUIREMENTS_TXT = REPO_ROOT / "requirements.txt"
GRADLE_WRAPPER_PROPERTIES = REPO_ROOT / "gradle/wrapper/gradle-wrapper.properties"
README_MD = REPO_ROOT / "README.md"
FDROID_METADATA = REPO_ROOT / "fdroid/metadata/com.sysadmindoc.iosicons.yml"
CHANGELOG_XML = RES_XML / "changelog.xml"
CLAUDE_MD = REPO_ROOT / "CLAUDE.md"
ROADMAP_BLOCKED_MD = REPO_ROOT / "Roadmap_Blocked.md"
RELEASE_CHANNEL_STATUS = REPO_ROOT / "docs/release-channel.json"
HOME_SETUP_XML = REPO_ROOT / "app/src/main/res/values/home_setup.xml"
LAUNCHER_APPLY_KT = REPO_ROOT / "app/src/main/kotlin/com/sysadmindoc/iosicons/LauncherApplyActivity.kt"
STRINGS_XML = REPO_ROOT / "app/src/main/res/values/strings.xml"
BUG_REPORT_TEMPLATE = REPO_ROOT / ".github/ISSUE_TEMPLATE/bug-report.yml"
DEV_KEYSTORE = REPO_ROOT / "iosicons.jks"
DOCS_PAGES: tuple[Path, ...] = (
    REPO_ROOT / "docs/index.html",
    REPO_ROOT / "docs/requests.html",
)
PREVIEW_REGRESSION_BASELINE = REPO_ROOT / "scripts/preview_regression_baseline.json"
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
ICON_QUALITY_SOURCE_MIN_PX = 512
ICON_QUALITY_WEAK_CONTRAST_RATIO = 1.35
ICON_QUALITY_LOW_ALPHA_COVERAGE = 0.28
ICON_QUALITY_CORNER_REGION = 15
ICON_QUALITY_CORNER_OPAQUE_PX = 80
ICON_QUALITY_SQUIRCLE_LEAK_RATIO = 0.08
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
GITHUB_REPO = "SysAdminDoc/iOSIconPack"
GITHUB_API_ROOT = "https://api.github.com"
OSV_QUERYBATCH_URL = "https://api.osv.dev/v1/querybatch"
# OSV advisories that no repo code can reach. dependency-audit prints them with
# their reason instead of failing, and treats one as reachable again as soon as
# any repo Python file matches its `uses` pattern (an import of the module).
UNREACHABLE_ADVISORIES: dict[str, dict[str, dict[str, str]]] = {
    "pillow": {
        "GHSA-rr9w-vmjp-9cg9": {
            "reason": "ImageMath integer division crash; no repo script uses PIL.ImageMath",
            # The parenthesized form spans lines: fetch_icons.py imported ImageMath that way
            # for months while this pattern only read single-line imports.
            "uses": r"^\s*(?:from\s+PIL\s+import\s+(?:\([^)]*?\bImageMath\b|[^#\n(]*\bImageMath\b)|import\s+PIL\.ImageMath\b|from\s+PIL\.ImageMath\s+import\b)",
        },
    },
}
GRADLE_SERVICES_VERSIONS_URL = "https://services.gradle.org/versions/all"
VERSION_TAG_RE = re.compile(r"^v([0-9]+(?:\.[0-9]+){2})$")
ANDROID_NS = "{http://schemas.android.com/apk/res/android}"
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

ANDROID_VERIFICATION_GUIDE = "https://developer.android.com/developer-verification/guides"
ANDROID_VERIFICATION_FAQ = "https://developer.android.com/developer-verification/guides/faq"
VERIFICATION_INITIAL_DATE = "2026-09-30"
VERIFICATION_GLOBAL_ROLLOUT = "2027"
VERIFICATION_INITIAL_COUNTRIES = ("Brazil", "Indonesia", "Singapore", "Thailand")
VERIFICATION_INITIAL_STORES = (
    "Google Play",
    "HONOR App Market",
    "OPPO App Market",
    "Samsung Galaxy Store",
    "Palm Store",
    "V-Appstore",
    "Xiaomi GetApps",
)

PUBLISH_SIGNING_ENV: tuple[str, ...] = (
    "IOSICONS_KEYSTORE_PATH",
    "IOSICONS_STORE_PASSWORD",
    "IOSICONS_KEY_ALIAS",
    "IOSICONS_KEY_PASSWORD",
    "IOSICONS_RELEASE_CERT_SHA256",
)

MAVEN_REPOSITORIES: tuple[dict[str, str], ...] = (
    {
        "id": "google",
        "name": "Google Maven",
        "url": "https://dl.google.com/dl/android/maven2",
        "declaration": "google()",
        "reason": "Android Gradle Plugin, AndroidX, Material, Play services, and Google Android artifacts.",
    },
    {
        "id": "mavenCentral",
        "name": "Maven Central",
        "url": "https://repo.maven.apache.org/maven2",
        "declaration": "mavenCentral()",
        "reason": "Kotlin, Gradle plugin transitives, Blueprint direct artifact, and general OSS Java/Kotlin artifacts.",
    },
    {
        "id": "jitpack",
        "name": "JitPack",
        "url": "https://jitpack.io",
        "declaration": "https://jitpack.io",
        "reason": "Blueprint 2.6.0 transitives still resolve GitHub-hosted artifacts such as TouchImageView, sectioned-recyclerview, RecyclerView-FastScroll, and AdaptiveIconBitmap.",
    },
)
MAVEN_REPOSITORY_BY_ID = {repo["id"]: repo for repo in MAVEN_REPOSITORIES}
JITPACK_HINT_PREFIXES = (
    "com.github.",
    "com.jahirfiquitiva",
)
FDROID_JITPACK_EXCEPTIONS: dict[str, str] = {
    "com.github.MikeOrtiz:TouchImageView:3.7.1": "Blueprint/Frames image-view transitive; POM includes MIT license and source.",
    "com.github.jahirfiquitiva:RecyclerView-FastScroll:9463d46": "Blueprint dashboard transitive pinned to upstream commit.",
    "com.github.sarsamurmu:AdaptiveIconBitmap:1.0.2": "Blueprint adaptive-icon helper transitive pinned by the dashboard stack.",
    "com.jahirfiquitiva:sectioned-recyclerview:ea9a5cb": "Blueprint sectioned-list transitive pinned to upstream commit.",
}
FDROID_MISSING_METADATA_ALLOWLIST: dict[str, str] = {
    "com.google.auto.value:auto-value-annotations:1.6.2": "buildscript-only AGP/Kotlin transitive; not packaged in the APK runtime graph.",
    "com.google.guava:failureaccess:1.0.2": "buildscript-only Gradle/AGP transitive; not packaged in the APK runtime graph.",
    "com.google.guava:guava:33.4.0-jre": "buildscript-only Gradle/AGP transitive; not packaged in the APK runtime graph.",
    "com.google.guava:listenablefuture:1.0": "buildscript-only Gradle/AGP transitive; not packaged in the APK runtime graph.",
    "com.google.guava:listenablefuture:9999.0-empty-to-avoid-conflict-with-guava": "buildscript-only dependency-resolution placeholder; not packaged in the APK runtime graph.",
    "com.google.jimfs:jimfs:1.1": "buildscript-only Gradle/AGP transitive; not packaged in the APK runtime graph.",
    "com.google.protobuf:protobuf-java-util:3.25.5": "buildscript-only AGP/protobuf transitive; not packaged in the APK runtime graph.",
    "com.google.protobuf:protobuf-java:3.25.5": "buildscript-only AGP/protobuf transitive; not packaged in the APK runtime graph.",
    "com.sun.activation:javax.activation:1.2.0": "buildscript-only JAXB transitive; not packaged in the APK runtime graph.",
    "com.sun.istack:istack-commons-runtime:3.0.8": "buildscript-only JAXB transitive; not packaged in the APK runtime graph.",
    "com.sun.xml.fastinfoset:FastInfoset:1.2.16": "buildscript-only JAXB transitive; not packaged in the APK runtime graph.",
    "commons-codec:commons-codec:1.17.1": "buildscript-only Gradle/AGP transitive; not packaged in the APK runtime graph.",
    "commons-io:commons-io:2.16.1": "buildscript-only Gradle/AGP transitive; not packaged in the APK runtime graph.",
    "commons-logging:commons-logging:1.2": "buildscript-only Apache/HTTP transitive; not packaged in the APK runtime graph.",
    "io.netty:netty-buffer:4.1.110.Final": "buildscript-only gRPC/Netty transitive; not packaged in the APK runtime graph.",
    "io.netty:netty-codec-http2:4.1.110.Final": "buildscript-only gRPC/Netty transitive; not packaged in the APK runtime graph.",
    "io.netty:netty-codec-http:4.1.110.Final": "buildscript-only gRPC/Netty transitive; not packaged in the APK runtime graph.",
    "io.netty:netty-codec-socks:4.1.110.Final": "buildscript-only gRPC/Netty transitive; not packaged in the APK runtime graph.",
    "io.netty:netty-codec:4.1.110.Final": "buildscript-only gRPC/Netty transitive; not packaged in the APK runtime graph.",
    "io.netty:netty-common:4.1.110.Final": "buildscript-only gRPC/Netty transitive; not packaged in the APK runtime graph.",
    "io.netty:netty-handler-proxy:4.1.110.Final": "buildscript-only gRPC/Netty transitive; not packaged in the APK runtime graph.",
    "io.netty:netty-handler:4.1.110.Final": "buildscript-only gRPC/Netty transitive; not packaged in the APK runtime graph.",
    "io.netty:netty-resolver:4.1.110.Final": "buildscript-only gRPC/Netty transitive; not packaged in the APK runtime graph.",
    "io.netty:netty-transport-native-unix-common:4.1.110.Final": "buildscript-only gRPC/Netty transitive; not packaged in the APK runtime graph.",
    "io.netty:netty-transport:4.1.110.Final": "buildscript-only gRPC/Netty transitive; not packaged in the APK runtime graph.",
    "jakarta.activation:jakarta.activation-api:1.2.1": "buildscript-only JAXB transitive; not packaged in the APK runtime graph.",
    "jakarta.xml.bind:jakarta.xml.bind-api:2.3.2": "buildscript-only JAXB transitive; not packaged in the APK runtime graph.",
    "org.apache.commons:commons-compress:1.27.1": "buildscript-only Gradle/AGP transitive; not packaged in the APK runtime graph.",
    "org.apache.commons:commons-lang3:3.16.0": "buildscript-only Gradle/AGP transitive; not packaged in the APK runtime graph.",
    "org.apache.httpcomponents:httpclient:4.5.14": "buildscript-only Apache/HTTP transitive; not packaged in the APK runtime graph.",
    "org.apache.httpcomponents:httpcore:4.4.16": "buildscript-only Apache/HTTP transitive; not packaged in the APK runtime graph.",
    "org.apache.httpcomponents:httpmime:4.5.6": "buildscript-only Apache/HTTP transitive; not packaged in the APK runtime graph.",
    "org.codehaus.mojo:animal-sniffer-annotations:1.24": "buildscript-only Maven tooling transitive; not packaged in the APK runtime graph.",
    "org.glassfish.jaxb:jaxb-runtime:2.3.2": "buildscript-only JAXB transitive; not packaged in the APK runtime graph.",
    "org.glassfish.jaxb:txw2:2.3.2": "buildscript-only JAXB transitive; not packaged in the APK runtime graph.",
    "org.slf4j:slf4j-api:1.7.30": "buildscript-only logging transitive; not packaged in the APK runtime graph.",
    "com.google.guava:listenablefuture:1.0": "AndroidX concurrent runtime transitive from Google Guava; reviewed Apache-2.0 shim whose POM omits license/source metadata.",
}
FDROID_RUNTIME_MISSING_METADATA_ALLOWLIST = {
    "com.google.guava:listenablefuture:1.0",
}

COVERAGE_GAP_PUBLIC_SOURCES: tuple[dict[str, str], ...] = (
    {
        "name": "Arcticons",
        "url": "https://raw.githubusercontent.com/Arcticons-Team/Arcticons/HEAD/newicons/appfilter.xml",
    },
    {
        "name": "Delta Icons",
        "url": "https://raw.githubusercontent.com/Delta-Icons/android/HEAD/app/src/main/res/xml/appfilter.xml",
    },
    {
        "name": "Lawnicons",
        "url": "https://raw.githubusercontent.com/LawnchairLauncher/lawnicons/HEAD/app/assets/appfilter.xml",
    },
)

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

# Canonical order in drawable.xml — used when creating a missing category.
CATEGORY_ORDER: list[str] = [
    "iOS 18",
    "iOS 18 Dark",
    "iOS 18 Tinted",
    "iOS 17",
    "iOS 16",
    "iOS 15",
    "iOS 14",
    "iOS 26 Liquid Glass",
    "iOS 26 Clear",
    "iOS 26 Tinted",
    "iOS 27",
    "Third Party",
    "Glyph",
]

# tp_ and ph_ icons live only in appfilter.xml + on disk, never in drawable.xml.
TP_PREFIX = "tp_"
PLACEHOLDER_PREFIX = "ph_"
APPFILTER_ONLY_PREFIXES = (TP_PREFIX, PLACEHOLDER_PREFIX)
GLYPH_PREFIX = "glyph_"
GLYPH_CATEGORY = "Glyph"

# Dynamic icon variants: <era>_calendar_1 .. _31 day art and <name>_dynamic
# clocks (with their <name>_dynamic_face background). Launchers reach them only
# through the generated <calendar> and <dynamic-clock> tags, so they stay out
# of drawable.xml, stats and coverage.
CALENDAR_DAYS = range(1, 32)
DYNAMIC_SUFFIX = "_dynamic"
DYNAMIC_VARIANT_RE = re.compile(r"calendar_(?:[1-9]|[12][0-9]|3[01])$|_dynamic(?:_face)?$")
# A live clock's <rotate> layers turn once per 12 hours, hour and minute.
# toDegrees - fromDegrees for each, at Lawnchair's level scale (see
# res/drawable/ios18_clock_dynamic.xml).
CLOCK_HAND_SPANS = {5000.0: "hour", 60000.0: "minute", 6000.0: "second"}
CLOCK_UNIT_DEGREES = {"hour": 30.0, "minute": 6.0, "second": 6.0}
CLOCK_UNITS = {"hour": 12, "minute": 60, "second": 60}
DYNAMIC_BLOCK_MARKER = (
    "<!-- ==================== DYNAMIC ICONS "
    "(generated by icontool.py; do not edit) ==================== -->"
)
_DYNAMIC_LINE_RE = re.compile(r"^\s*<(?:calendar|dynamic-clock)\b[^>]*/>\s*$")

ERA_ARRAY_NAMES: dict[str, str] = {
    "iOS 18": "ios18",
    "iOS 18 Dark": "ios18_dark",
    "iOS 18 Tinted": "ios18_tinted",
    "iOS 17": "ios17",
    "iOS 16": "ios16",
    "iOS 15": "ios15",
    "iOS 14": "ios14",
    "iOS 26 Liquid Glass": "ios26_liquid_glass",
    "iOS 26 Clear": "ios26_clear",
    "iOS 26 Tinted": "ios26_tinted",
    "iOS 27": "ios27",
    "Glyph": "glyph",
}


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


def _calendar_prefixes(appfilter_text: str) -> dict[str, str]:
    """Map each calendar component to its day prefix, in appfilter order.

    A component gets a `<calendar>` tag when its `<item>` drawable is a
    calendar with a full day set on disk (`<drawable>_1` .. `<drawable>_31`).
    The `<item>` stays as the static fallback for launchers that ignore
    `<calendar>`.
    """
    has_days: dict[str, bool] = {}
    prefixes: dict[str, str] = {}
    for component, drawable in re.findall(
        r'<item\s+component="([^"]+)"\s+drawable="([^"]+)"', appfilter_text
    ):
        if drawable not in has_days:
            has_days[drawable] = drawable.endswith("calendar") and all(
                _drawable_exists(f"{drawable}_{day}") for day in CALENDAR_DAYS
            )
        if has_days[drawable] and component not in prefixes:
            prefixes[component] = f"{drawable}_"
    return prefixes


def _clock_metadata(drawable: str, vec_dir: Path | None = None) -> dict[str, int] | None:
    """The <dynamic-clock> attributes a live clock drawable implies, or None.

    The drawable is an <adaptive-icon> whose foreground <layer-list> holds a
    <rotate> per hand; each hand is told apart by its degree span, its layer
    index is its position, and fromDegrees is the default time it shows.
    """
    path = (vec_dir or DRAWABLE_VEC) / f"{drawable}.xml"
    if not path.exists():
        return None
    root = ET.parse(path).getroot()
    foreground = root.find("foreground")
    layers = foreground.find("layer-list") if foreground is not None else None
    if root.tag != "adaptive-icon" or layers is None:
        return None
    meta: dict[str, int] = {}
    for index, item in enumerate(layers.findall("item")):
        rotate = item.find("rotate")
        if rotate is None:
            continue
        start = float(rotate.get(f"{ANDROID_NS}fromDegrees", "0"))
        span = float(rotate.get(f"{ANDROID_NS}toDegrees", "0")) - start
        hand = CLOCK_HAND_SPANS.get(span)
        if hand is None or f"{hand}LayerIndex" in meta:
            continue
        meta[f"{hand}LayerIndex"] = index
        default = round(start / CLOCK_UNIT_DEGREES[hand]) % CLOCK_UNITS[hand]
        meta[f"default{hand.title()}"] = default
    return meta if len(meta) == 6 else None


def _dynamic_clock_lines(appfilter_text: str) -> list[str]:
    lines: list[str] = []
    seen: set[str] = set()
    for drawable in re.findall(r'<item\s+component="[^"]+"\s+drawable="([^"]+)"', appfilter_text):
        if drawable in seen or not drawable.endswith(DYNAMIC_SUFFIX):
            continue
        seen.add(drawable)
        meta = _clock_metadata(drawable)
        if meta is None:
            continue
        attrs = " ".join(f'{key}="{meta[key]}"' for key in sorted(meta))
        lines.append(f'    <dynamic-clock drawable="{drawable}" {attrs} />')
    return lines


def _dynamic_entry_lines(appfilter_text: str) -> list[str]:
    return _dynamic_clock_lines(appfilter_text) + [
        f'    <calendar component="{component}" prefix="{prefix}" />'
        for component, prefix in _calendar_prefixes(appfilter_text).items()
    ]


def _with_dynamic_entries(appfilter_text: str) -> str:
    """Return appfilter text with the generated dynamic block rebuilt before </resources>."""
    kept = [
        line for line in appfilter_text.splitlines(keepends=True)
        if line.strip() != DYNAMIC_BLOCK_MARKER and not _DYNAMIC_LINE_RE.match(line)
    ]
    base = "".join(kept)
    entries = _dynamic_entry_lines(base)
    if not entries:
        return base
    block = "\n".join([f"    {DYNAMIC_BLOCK_MARKER}", *entries])
    return _insert_before_close(base, "</resources>", block)


def _write_pair(res: Path, asset: Path, content: str) -> None:
    """Atomically write content to both the res/xml copy and the assets/ mirror.

    Writes res first (atomic rename), then copies to asset.  If either step
    fails an exception propagates; the caller should treat any failure as a
    partial-write and advise the user to run `icontool sync` after fixing the
    underlying issue.
    """
    _write_atomic(res, content)
    shutil.copy2(res, asset)
    print(f"  wrote {res.relative_to(REPO_ROOT)}")
    print(f"  wrote {asset.relative_to(REPO_ROOT)}")


def _write_appfilter(content: str) -> str:
    """Write both appfilter copies with the dynamic block regenerated, then the themed map."""
    content = _with_dynamic_entries(content)
    _write_pair(APPFILTER_RES, APPFILTER_ASSET, content)
    _sync_grayscale_icon_map(content)
    return content


def _sync_appfilter_dynamic_entries() -> None:
    """Rewrite appfilter only when its generated dynamic block is out of date."""
    current = _read(APPFILTER_RES)
    updated = _with_dynamic_entries(current)
    if updated != current:
        _write_pair(APPFILTER_RES, APPFILTER_ASSET, updated)


def _insert_before_close(content: str, close_tag: str, new_line: str) -> str:
    """Insert new_line on its own line immediately before close_tag."""
    idx = content.rfind(close_tag)
    if idx == -1:
        return content.rstrip("\n") + "\n" + new_line + "\n"
    before = content[:idx].rstrip("\n")
    return before + "\n" + new_line + "\n" + content[idx:]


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


# ---------------------------------------------------------------------------
# Component helpers
# ---------------------------------------------------------------------------

_COMPONENT_INFO_RE = re.compile(r"ComponentInfo\{([^/]+)/([^}]+)\}")


def _parse_component(raw: str) -> tuple[str, str]:
    """Return (package, activity) from any supported input form.

    A short activity like `pkg/.Main` (what `adb ... resolve-activity --brief`
    prints) expands to `pkg/pkg.Main`, as Android's ComponentName does.
    """
    m = _COMPONENT_INFO_RE.search(raw)
    if m:
        pkg, act = m.group(1).strip(), m.group(2).strip()
    elif "/" in raw:
        pkg, act = (part.strip() for part in raw.split("/", 1))
    else:
        pkg = act = ""
    if pkg and act:
        return pkg, f"{pkg}{act}" if act.startswith(".") else act
    raise ValueError(
        f"Cannot parse component {raw!r}. "
        "Expected 'pkg/activity' or 'ComponentInfo{pkg/activity}'."
    )


def _norm_component(raw: str) -> str:
    pkg, act = _parse_component(raw)
    return f"ComponentInfo{{{pkg}/{act}}}"


# ---------------------------------------------------------------------------
# Lawnchair themed-icon source (res/xml/grayscale_icon_map.xml)
# ---------------------------------------------------------------------------

def _grayscale_icon_map_entries(
    appfilter_text: str,
    mono_names: set[str] | None = None,
) -> list[tuple[str, str]]:
    """Return sorted (package, mono drawable) pairs for Lawnchair's themed icons.

    Lawnchair keys themed icons by package, not component, so each package takes
    the drawable most of its appfilter components use (the first one seen wins a
    tie). Only drawables with a `<name>_mono` vector are listed, which leaves out
    ph_* placeholders.
    """
    if mono_names is None:
        mono_names = {path.stem for path in DRAWABLE_VEC.glob("*_mono.xml")}
    counts: dict[str, dict[str, int]] = {}
    for item in ET.fromstring(appfilter_text).iter("item"):
        component = item.get("component") or ""
        drawable = item.get("drawable") or ""
        if not _COMPONENT_INFO_RE.search(component):
            continue
        # A live clock themes through its own monochrome layers; Lawnchair's
        # package map gets the static icon's layer.
        mono = f"{drawable.removesuffix(DYNAMIC_SUFFIX)}_mono"
        if mono not in mono_names:
            continue
        package, _ = _parse_component(component)
        per_package = counts.setdefault(package, {})
        per_package[mono] = per_package.get(mono, 0) + 1
    return [
        (package, max(per_package, key=per_package.__getitem__))
        for package, per_package in sorted(counts.items())
    ]


def _grayscale_icon_map_xml(entries: list[tuple[str, str]]) -> str:
    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        "<!--",
        "    Generated from appfilter.xml by `python scripts/icontool.py rebuild`; do not edit.",
        "    Lawnchair 14+ lists the pack under Settings > Themed icons (the",
        "    app.lawnchair.icons.THEMED_ICON filter on MainActivity) and reads this map:",
        "    each package gets the monochrome layer of the icon appfilter.xml gives it.",
        "    The drawable must be an @drawable reference; Lawnchair reads it with",
        "    getAttributeResourceValue and skips plain names.",
        "-->",
        "<icons>",
    ]
    lines.extend(
        f'    <icon package="{package}" drawable="@drawable/{mono}" />'
        for package, mono in entries
    )
    lines.append("</icons>")
    return "\n".join(lines) + "\n"


def _sync_grayscale_icon_map(appfilter_text: str | None = None) -> None:
    """Regenerate grayscale_icon_map.xml so Lawnchair's themed icons follow appfilter."""
    text = appfilter_text if appfilter_text is not None else _read(APPFILTER_RES)
    content = _grayscale_icon_map_xml(_grayscale_icon_map_entries(text))
    if GRAYSCALE_ICON_MAP_XML.exists() and _read(GRAYSCALE_ICON_MAP_XML) == content:
        return
    _write(GRAYSCALE_ICON_MAP_XML, content)
    print(f"  wrote {GRAYSCALE_ICON_MAP_XML.relative_to(REPO_ROOT)}")


# ---------------------------------------------------------------------------
# appfilter.xml operations
# ---------------------------------------------------------------------------

def _af_item(drawable: str, component: str) -> str:
    return f'    <item component="{_norm_component(component)}" drawable="{drawable}" />'


def _af_has_component(content: str, component: str) -> bool:
    return _norm_component(component) in content


def _af_insert(content: str, drawable: str, component: str) -> str:
    """Append a new item before </resources>.

    Third-party items are appended to the dedicated THIRD-PARTY block when it
    exists.  All other items are appended just before </resources>.
    """
    new_line = _af_item(drawable, component)
    is_tp = drawable.startswith("tp_")

    if is_tp:
        # Try to append inside the THIRD-PARTY section comment block.
        marker = "<!-- ==================== THIRD-PARTY"
        idx = content.rfind(marker)
        if idx != -1:
            close_idx = content.find("</resources>", idx)
            if close_idx != -1:
                before = content[:close_idx].rstrip("\n")
                return before + "\n" + new_line + "\n" + content[close_idx:]

    return _insert_before_close(content, "</resources>", new_line)


def _af_remove_component(content: str, component: str) -> tuple[str, bool]:
    """Remove the line containing *component*.  Returns (new_content, found)."""
    norm = _norm_component(component)
    lines = content.splitlines(keepends=True)
    new_lines = [ln for ln in lines if norm not in ln]
    found = len(new_lines) < len(lines)
    return "".join(new_lines), found


def _af_components_for_drawable(content: str, drawable: str) -> list[str]:
    """Return all ComponentInfo strings that map to *drawable*."""
    pat = re.compile(
        r'<item\s+component="([^"]+)"\s+drawable="' + re.escape(drawable) + r'"'
    )
    return pat.findall(content)


def _af_component_index(content: str) -> tuple[dict[str, str], dict[str, list[tuple[str, str]]]]:
    by_component: dict[str, str] = {}
    by_package: dict[str, list[tuple[str, str]]] = {}
    item_re = re.compile(r'<item\s+component="([^"]+)"\s+drawable="([^"]+)"')
    for component, drawable in item_re.findall(content):
        by_component[component] = drawable
        try:
            package, _ = _parse_component(component)
        except ValueError:
            continue
        by_package.setdefault(package, []).append((component, drawable))
    return by_component, by_package


# ---------------------------------------------------------------------------
# drawable.xml operations
# ---------------------------------------------------------------------------

def _dw_item(drawable: str) -> str:
    return f'    <item drawable="{drawable}" />'


def _dw_has(content: str, drawable: str) -> bool:
    return f'drawable="{drawable}"' in content


def _dw_insert(content: str, drawable: str) -> str:
    """Insert *drawable* under its era category section.

    If the category doesn't exist yet it is created at the correct position
    in canonical era order (CATEGORY_ORDER), just before the next existing
    category (or before </resources> if no later category exists).
    """
    category = _category_title(drawable)
    new_item = _dw_item(drawable)

    if not category:
        return _insert_before_close(content, "</resources>", new_item)

    # Locate the category header.
    cat_pat = re.compile(r'<category title="' + re.escape(category) + r'"[^/]*/>')
    m = cat_pat.search(content)
    if not m:
        # Category missing — insert it at the correct position in era order.
        cat_line = f'    <category title="{category}" />'
        block = f"\n{cat_line}\n{new_item}"
        # Find the next category that exists after this one in CATEGORY_ORDER.
        try:
            our_idx = CATEGORY_ORDER.index(category)
        except ValueError:
            our_idx = len(CATEGORY_ORDER)
        later_cats = CATEGORY_ORDER[our_idx + 1:]
        for later in later_cats:
            later_pat = re.compile(r'<category title="' + re.escape(later) + r'"[^/]*/>')
            lm = later_pat.search(content)
            if lm:
                # Insert before the next existing category, a blank line on each
                # side, cutting at the start of its line so its indent stays put.
                line_start = content.rfind("\n", 0, lm.start()) + 1
                before = content[:line_start].rstrip()
                return before + "\n" + block + "\n\n" + content[line_start:]
        # No later category found — append before </resources>.
        return _insert_before_close(content, "</resources>", block)

    # Walk forward from the category header to find where this section ends.
    lines = content.splitlines(keepends=True)
    cat_lineno = content[:m.start()].count("\n")  # 0-indexed line of category header

    last_item_lineno = cat_lineno
    for i in range(cat_lineno + 1, len(lines)):
        stripped = lines[i].strip()
        if stripped.startswith("<category") or stripped == "</resources>":
            break
        if stripped.startswith("<item "):
            last_item_lineno = i

    lines.insert(last_item_lineno + 1, new_item + "\n")
    return "".join(lines)


def _dw_remove(content: str, drawable: str) -> tuple[str, bool]:
    pat = re.compile(r'[ \t]*<item drawable="' + re.escape(drawable) + r'"\s*/>\n?')
    new = pat.sub("", content)
    return new, new != content


# ---------------------------------------------------------------------------
# icon_pack.xml operations
# ---------------------------------------------------------------------------

def _drawable_categories(content: str) -> list[tuple[str, list[str]]]:
    categories: list[tuple[str, list[str]]] = []
    current: str | None = None
    items: list[str] = []
    for line in content.splitlines():
        cat = re.search(r'<category\s+title="([^"]+)"', line)
        if cat:
            if current is not None:
                categories.append((current, items))
            current = cat.group(1)
            items = []
            continue
        item = re.search(r'<item\s+drawable="([^"]+)"', line)
        if item and current is not None:
            items.append(item.group(1))
    if current is not None:
        categories.append((current, items))
    return categories


def _array_xml(name: str, values: list[str], indent: str = "    ") -> str:
    lines = [f'{indent}<string-array name="{name}">']
    lines.extend(f"{indent}    <item>{value}</item>" for value in values)
    lines.append(f"{indent}</string-array>")
    return "\n".join(lines)


def _ios18_filter(items: list[str], names: set[str]) -> list[str]:
    return [name for name in items if name.startswith("ios18_") and name.removeprefix("ios18_") in names]


def _sync_icon_pack_xml(drawable_content: str) -> None:
    categories = _drawable_categories(drawable_content)
    by_title = {title: items for title, items in categories}
    all_items = [item for _, items in categories for item in items]
    ios18 = by_title.get("iOS 18", [])

    preview_preferred = [
        "ios18_safari", "ios18_messages", "ios18_photos", "ios18_camera",
        "ios18_settings", "ios18_music", "ios18_mail", "ios18_maps",
        "ios18_clock", "ios18_weather", "ios18_notes", "ios18_phone",
    ]
    preview = [item for item in preview_preferred if item in ios18]
    if len(preview) < 12:
        preview.extend(item for item in ios18 if item not in preview)
    preview = preview[:12]

    google_names = {
        "chrome", "gmail", "google_calendar", "google_classroom", "google_docs",
        "google_drive", "google_keep", "google_maps", "google_meet", "google_one",
        "google_photos", "google_search", "google_sheets", "google_slides",
        "google_translate", "youtube",
    }
    social_names = {
        "discord", "facebook", "instagram", "pinterest", "reddit", "slack",
        "snapchat", "telegram", "tiktok", "twitter", "whatsapp",
    }
    media_names = {
        "camera", "facetime", "google_meet", "google_photos", "music", "netflix",
        "photos", "shazam", "spotify", "youtube",
    }
    productivity_names = {
        "calendar", "chrome", "files", "gmail", "google_calendar",
        "google_classroom", "google_docs", "google_drive", "google_keep",
        "google_sheets", "google_slides", "google_translate", "mail", "notes",
        "safari", "slack", "zoom",
    }

    filter_names = [
        "all", "ios18", "ios18_dark", "ios18_tinted", "ios17", "ios16", "ios15", "ios14",
        "ios26_liquid_glass", "ios26_clear", "ios26_tinted", "ios27", "glyph", "system", "google", "social",
        "media", "productivity",
    ]
    filter_arrays: list[tuple[str, list[str]]] = [("all", all_items)]
    for title in CATEGORY_ORDER:
        array_name = ERA_ARRAY_NAMES.get(title)
        if array_name:
            filter_arrays.append((array_name, by_title.get(title, [])))
    filter_arrays.extend([
        ("system", _ios18_filter(ios18, {
            "appstore", "calculator", "calendar", "clock", "compass", "files",
            "health", "mail", "phone", "settings", "wallet", "weather",
        })),
        ("google", _ios18_filter(ios18, google_names)),
        ("social", _ios18_filter(ios18, social_names)),
        ("media", _ios18_filter(ios18, media_names)),
        ("productivity", _ios18_filter(ios18, productivity_names)),
    ])
    # Blueprint shows one Previews category per filter, so an empty array
    # would be an empty category; leave those filters out.
    non_empty = {name for name, values in filter_arrays if values}
    arrays: list[tuple[str, list[str]]] = [
        ("icons_preview", preview),
        ("icon_filters", [name for name in filter_names if name in non_empty]),
        *[(name, values) for name, values in filter_arrays if values],
    ]

    body = "\n\n".join(_array_xml(name, values) for name, values in arrays)
    content = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<resources xmlns:tools="http://schemas.android.com/tools" '
        'tools:ignore="ExtraTranslation">\n\n'
        f"{body}\n\n"
        "</resources>\n"
    )
    _write(ICON_PACK_XML, content)
    print(f"  wrote {ICON_PACK_XML.relative_to(REPO_ROOT)}")


# ---------------------------------------------------------------------------
# appmap.xml operations
# ---------------------------------------------------------------------------

def _am_item(activity: str, drawable: str) -> str:
    return f'    <item class="{activity}" name="{drawable}" />'


def _am_has(content: str, activity: str) -> bool:
    return f'class="{activity}"' in content


def _am_insert(content: str, activity: str, drawable: str) -> str:
    return _insert_before_close(content, "</appmap>", _am_item(activity, drawable))


def _am_remove(content: str, activity: str) -> tuple[str, bool]:
    lines = content.splitlines(keepends=True)
    new = [ln for ln in lines if f'class="{activity}"' not in ln]
    return "".join(new), len(new) < len(lines)


def _am_load() -> str:
    if APPMAP_XML.exists():
        return _read(APPMAP_XML)
    return '<?xml version="1.0" encoding="UTF-8"?>\n<appmap>\n</appmap>\n'


# ---------------------------------------------------------------------------
# Drawable-file existence check
# ---------------------------------------------------------------------------

def _drawable_exists(drawable: str) -> bool:
    vd = DRAWABLE_VEC / f"{drawable}.xml"
    # Raster icons may sit in any density bucket.
    rasters = [
        path
        for suffix in RASTER_SUFFIXES
        for path in (REPO_ROOT / "app/src/main/res").glob(f"drawable-*/{drawable}{suffix}")
    ]
    return vd.exists() or bool(rasters)


# ---------------------------------------------------------------------------
# Release metadata check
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


def _git_tag_exists(tag: str) -> bool:
    result = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", f"refs/tags/{tag}"],
        cwd=REPO_ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return result.returncode == 0


def _git_text(args: list[str]) -> tuple[int, str, str]:
    result = subprocess.run(
        ["git", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    return result.returncode, result.stdout, result.stderr


def _parse_myapp_version(content: str) -> tuple[str, str]:
    version_name = re.search(r'const\s+val\s+versionName\s*=\s*"([^"]+)"', content)
    version_code = re.search(r"const\s+val\s+version\s*=\s*(\d+)", content)
    return (
        version_name.group(1).strip() if version_name else "",
        version_code.group(1).strip() if version_code else "",
    )


def _version_tuple(value: str) -> tuple[int, int, int]:
    parts = value.split(".")
    if len(parts) != 3 or not all(part.isdigit() for part in parts):
        return (9999, 9999, 9999)
    return (int(parts[0]), int(parts[1]), int(parts[2]))


def _git_version_tag_errors(expected_version: str, expected_code: str) -> list[str]:
    errors: list[str] = []
    rc, stdout, stderr = _git_text(["tag", "--list", "v[0-9]*"])
    if rc != 0:
        errors.append(f"git tag list failed: {stderr.strip()}")
        return errors

    myapp_path = MYAPP_KT.relative_to(REPO_ROOT).as_posix()
    for tag in sorted(stdout.splitlines(), key=lambda item: _version_tuple(item.strip().removeprefix("v"))):
        tag = tag.strip()
        if not tag:
            continue
        match = VERSION_TAG_RE.fullmatch(tag)
        if not match:
            errors.append(f"git tag is not a three-part app SemVer tag: {tag}")
            continue

        rc, tag_text, stderr = _git_text(["show", f"{tag}:{myapp_path}"])
        if rc != 0:
            errors.append(f"git tag {tag}: cannot read {myapp_path}: {stderr.strip()}")
            continue

        tag_version, tag_code = _parse_myapp_version(tag_text)
        if tag_version != match.group(1):
            errors.append(f"git tag {tag}: tagged app versionName is {tag_version or 'missing'}")
        if not tag_code:
            errors.append(f"git tag {tag}: tagged app versionCode is missing")
        if tag_version == expected_version and expected_code and tag_code != expected_code:
            errors.append(f"git tag {tag}: tagged app versionCode {tag_code or 'missing'} != {expected_code}")

    return errors


def _normalize_sha256(value: str | None) -> str:
    return (value or "").replace(":", "").replace(" ", "").strip().upper()


def _default_release_apk(version_name: str) -> Path:
    return (
        REPO_ROOT
        / "app/build/outputs/apk/release"
        / f"com.sysadmindoc.iosicons-{version_name}-release.apk"
    )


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


def _xml_local_name(element: ET.Element) -> str:
    return str(element.tag).rsplit("}", 1)[-1]


def _android_attr(element: ET.Element, name: str, default: str | None = None) -> str | None:
    return element.get(f"{ANDROID_NS}{name}") or element.get(name) or default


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

    for mono_path in sorted(drawable_dir.glob("*_mono.xml")):
        drawable = mono_path.stem.removesuffix("_mono")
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

        for suffix, label in (("_mono.xml", "monochrome vector"), ("_themed.xml", "themed wrapper")):
            if not (vector_dir / f"{name}{suffix}").exists():
                _quality_add(findings, name, "high", 70, f"missing {label}: {name}{suffix}")
        if not (vector_dir / f"glyph_{name}.xml").exists():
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


def _find_apksigner() -> Path | None:
    candidates: list[Path] = []
    for env_name in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        value = os.environ.get(env_name)
        if value:
            candidates.append(Path(value))
    local_appdata = os.environ.get("LOCALAPPDATA")
    if local_appdata:
        candidates.append(Path(local_appdata) / "Android" / "Sdk")

    exe_name = "apksigner.bat" if os.name == "nt" else "apksigner"
    for sdk in candidates:
        build_tools = sdk / "build-tools"
        if not build_tools.exists():
            continue
        tools = sorted(
            (candidate / exe_name for candidate in build_tools.iterdir()),
            key=lambda item: item.parent.name,
        )
        existing = [tool for tool in tools if tool.exists()]
        if existing:
            return existing[-1]
    return None


def _apk_signer_sha256(apk: Path, errors: list[str]) -> str:
    apksigner = _find_apksigner()
    if apksigner is None:
        errors.append("Android SDK apksigner not found under ANDROID_HOME, ANDROID_SDK_ROOT, or LOCALAPPDATA")
        return ""

    result = subprocess.run(
        [str(apksigner), "verify", "--print-certs", str(apk)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        errors.append(f"apksigner failed for {_display_path(apk)}: {result.stderr.strip()}")
        return ""

    match = re.search(
        r"(?:Signer #1|V\d+ Signer):?\s+certificate SHA-256 digest:\s*([A-Fa-f0-9:]+)",
        result.stdout,
    )
    if not match:
        errors.append("apksigner output did not include a signer SHA-256 digest")
        return ""
    return _normalize_sha256(match.group(1))


def _release_metadata_errors() -> tuple[list[str], str, str]:
    errors: list[str] = []

    version_name = _required_match(
        "build versionName",
        MYAPP_KT,
        r'const\s+val\s+versionName\s*=\s*"([^"]+)"',
        errors,
    )
    version_code = _required_match(
        "build versionCode",
        MYAPP_KT,
        r"const\s+val\s+version\s*=\s*(\d+)",
        errors,
    )
    readme_version = _required_match(
        "README badge",
        README_MD,
        r"badge/version-v?([0-9]+(?:\.[0-9]+){2})-",
        errors,
    )
    fdroid_version = _required_match(
        "F-Droid CurrentVersion",
        FDROID_METADATA,
        r"^CurrentVersion:\s*'?([^'\r\n]+)'?",
        errors,
    )
    fdroid_code = _required_match(
        "F-Droid CurrentversionCode",
        FDROID_METADATA,
        r"^CurrentversionCode:\s*(\d+)",
        errors,
    )
    changelog_version = _required_match(
        "dashboard changelog",
        CHANGELOG_XML,
        r'<version\s+title="([^"]+)"',
        errors,
    )

    expected = version_name
    if expected:
        for label, actual in (
            ("README badge", readme_version),
            ("F-Droid CurrentVersion", fdroid_version),
            ("dashboard changelog", changelog_version),
        ):
            if actual and actual != expected:
                errors.append(f"{label}: {actual} != {expected}")

        if version_code and fdroid_code and version_code != fdroid_code:
            errors.append(f"F-Droid CurrentversionCode: {fdroid_code} != {version_code}")

        expected_tag = f"v{expected}"
        fdroid_text = _read(FDROID_METADATA) if FDROID_METADATA.exists() else ""
        build_re = re.compile(
            r"-\s+versionName:\s*'([^']+)'\s*"
            r"\n\s+versionCode:\s*(\d+)\s*"
            r"\n\s+commit:\s*([^\s]+)"
        )
        build_entries = build_re.findall(fdroid_text)
        matching_builds = [entry for entry in build_entries if entry[0] == expected]
        if not matching_builds:
            errors.append(f"F-Droid Builds: missing versionName {expected}")
        else:
            _, build_code, build_commit = matching_builds[-1]
            if version_code and build_code != version_code:
                errors.append(f"F-Droid build versionCode: {build_code} != {version_code}")
            if build_commit != expected_tag:
                errors.append(f"F-Droid build commit: {build_commit} != {expected_tag}")

        if not _git_tag_exists(expected_tag):
            errors.append(f"git tag missing: {expected_tag}")
        if version_code:
            errors.extend(_git_version_tag_errors(expected, version_code))
        errors.extend(_ignored_release_state_errors(expected))
        return errors, expected, expected_tag

    return errors, "", ""


def _ignored_release_state_errors(version_name: str) -> list[str]:
    """Guard local-only release/blocker notes that steer future operators."""
    if not version_name:
        return []

    checks: tuple[tuple[Path, str, str, bool], ...] = (
        (
            CLAUDE_MD,
            "CLAUDE Current State",
            r"^## Current State \(v([0-9]+(?:\.[0-9]+){2})\b",
            True,
        ),
        (
            CLAUDE_MD,
            "CLAUDE Continuation current version",
            r"^\*\*v([0-9]+(?:\.[0-9]+){2}) (?:current|in progress)\.\*\*",
            False,
        ),
        (
            ROADMAP_BLOCKED_MD,
            "Roadmap_Blocked heading",
            r"^# Roadmap Blocked: v([0-9]+(?:\.[0-9]+){2})\b",
            True,
        ),
        (
            ROADMAP_BLOCKED_MD,
            "Roadmap_Blocked GitHub Release target",
            r"^### Publish advertised v([0-9]+(?:\.[0-9]+){2}) GitHub Release asset\b",
            False,
        ),
        (
            ROADMAP_BLOCKED_MD,
            "Roadmap_Blocked APK asset",
            r"`iOSIconPack-v([0-9]+(?:\.[0-9]+){2})-release\.apk`",
            False,
        ),
        (
            ROADMAP_BLOCKED_MD,
            "Roadmap_Blocked missing release target",
            r"release `v([0-9]+(?:\.[0-9]+){2})` is absent",
            False,
        ),
    )

    errors: list[str] = []
    for path, label, pattern, required in checks:
        if not path.exists():
            continue
        content = _read(path)
        match = re.search(pattern, content, re.MULTILINE)
        if not match:
            if required:
                errors.append(f"{label}: pattern not found in {path.relative_to(REPO_ROOT)}")
            continue
        actual = match.group(1)
        if actual != version_name:
            errors.append(f"{label}: {actual} != {version_name}")

    return errors


def _publish_signing_errors(apk: Path) -> list[str]:
    errors: list[str] = []

    missing = [name for name in PUBLISH_SIGNING_ENV if not os.environ.get(name, "").strip()]
    if missing:
        errors.append("missing publish signing env vars: " + ", ".join(missing))

    keystore_raw = os.environ.get("IOSICONS_KEYSTORE_PATH", "").strip()
    if keystore_raw:
        keystore = _repo_relative_path(keystore_raw)
        if not keystore.exists():
            errors.append(f"IOSICONS_KEYSTORE_PATH does not exist: {keystore}")
        elif keystore.resolve() == DEV_KEYSTORE.resolve():
            errors.append("IOSICONS_KEYSTORE_PATH cannot point at the committed dev keystore")

    expected = _normalize_sha256(os.environ.get("IOSICONS_RELEASE_CERT_SHA256"))
    if expected and not re.fullmatch(r"[A-F0-9]{64}", expected):
        errors.append("IOSICONS_RELEASE_CERT_SHA256 must be a 64-character SHA-256 hex digest")

    if not apk.exists():
        errors.append(f"release APK not found: {_display_path(apk)}")
        return errors

    if expected:
        actual = _apk_signer_sha256(apk, errors)
        if actual and actual != expected:
            errors.append(f"release APK signer SHA-256 mismatch: {actual} != {expected}")

    return errors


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


def _release_channel_status(repo: str) -> dict[str, object]:
    metadata_errors, version_name, expected_tag = _release_metadata_errors()
    errors = list(metadata_errors)
    status: dict[str, object] = {
        "repo": repo,
        "version_name": version_name,
        "expected_tag": expected_tag,
        "latest_release_tag": "",
        "expected_release_found": False,
        "expected_asset": f"iOSIconPack-{expected_tag}-release.apk" if expected_tag else "",
        "expected_asset_found": False,
        "expected_asset_size": 0,
        "expected_asset_digest": "",
        "errors": errors,
        "ok": False,
    }
    if not version_name:
        return status

    latest = _github_json(repo, "releases/latest", errors)
    releases = _github_json(repo, "releases?per_page=100", errors)

    if isinstance(latest, dict):
        latest_tag = str(latest.get("tag_name") or "")
        status["latest_release_tag"] = latest_tag
        if latest_tag != expected_tag:
            errors.append(f"GitHub latest release tag: {latest_tag or 'missing'} != {expected_tag}")

    expected_release: dict[str, object] | None = None
    current_version = _version_tuple(version_name)
    if isinstance(releases, list):
        for item in releases:
            if not isinstance(item, dict):
                continue
            tag = str(item.get("tag_name") or "")
            if tag == expected_tag:
                expected_release = item

            match = VERSION_TAG_RE.fullmatch(tag)
            if match and _version_tuple(match.group(1)) > current_version:
                errors.append(f"GitHub release {tag}: newer than checked-out app version {version_name}")

        if expected_release is None:
            errors.append(f"GitHub release missing: {expected_tag}")

    if expected_release is not None:
        status["expected_release_found"] = True
        assets = expected_release.get("assets")
        asset_list = assets if isinstance(assets, list) else []
        expected_asset = str(status["expected_asset"])
        matching_asset: dict[str, object] | None = None
        for item in asset_list:
            if isinstance(item, dict) and item.get("name") == expected_asset:
                matching_asset = item
                break

        if matching_asset is None:
            actual = ", ".join(
                str(item.get("name"))
                for item in asset_list
                if isinstance(item, dict) and item.get("name")
            ) or "none"
            errors.append(f"GitHub release {expected_tag}: missing asset {expected_asset} (assets: {actual})")
        else:
            size = int(matching_asset.get("size") or 0)
            digest = str(matching_asset.get("digest") or "")
            status["expected_asset_found"] = True
            status["expected_asset_size"] = size
            status["expected_asset_digest"] = digest
            if size <= 0:
                errors.append(f"GitHub release {expected_tag}: asset {expected_asset} is empty")
            if not re.fullmatch(r"sha256:[A-Fa-f0-9]{64}", digest):
                errors.append(f"GitHub release {expected_tag}: asset {expected_asset} missing sha256 digest")

    status["ok"] = not errors
    return status


def _release_channel_errors(repo: str) -> tuple[list[str], str, str]:
    status = _release_channel_status(repo)
    return (
        list(status.get("errors") or []),
        str(status.get("version_name") or ""),
        str(status.get("expected_tag") or ""),
    )


def _write_release_channel_status(status: dict[str, object], path: Path) -> None:
    payload = json.dumps(status, indent=2, sort_keys=True) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    _write(path, payload)


def _current_app_metadata(errors: list[str]) -> dict[str, str]:
    return {
        "app_id": _required_match(
            "build appId",
            MYAPP_KT,
            r'const\s+val\s+appId\s*=\s*"([^"]+)"',
            errors,
        ),
        "version_name": _required_match(
            "build versionName",
            MYAPP_KT,
            r'const\s+val\s+versionName\s*=\s*"([^"]+)"',
            errors,
        ),
        "version_code": _required_match(
            "build versionCode",
            MYAPP_KT,
            r"const\s+val\s+version\s*=\s*(\d+)",
            errors,
        ),
        "min_sdk": _required_match(
            "minSdk",
            VERSIONS_KT,
            r"const\s+val\s+minSdk\s*=\s*(\d+)",
            errors,
        ),
        "target_sdk": _required_match(
            "targetSdk",
            VERSIONS_KT,
            r"const\s+val\s+targetSdk\s*=\s*(\d+)",
            errors,
        ),
    }


def _published_channel_summary(app_id: str) -> list[str]:
    channels: list[str] = []
    readme = _read(README_MD) if README_MD.exists() else ""
    fdroid = _read(FDROID_METADATA) if FDROID_METADATA.exists() else ""
    if "obtainium://" in readme.lower():
        channels.append("GitHub Releases via Obtainium link in README")
    if "releases/latest" in readme:
        channels.append("Manual APK install from GitHub Releases latest link")
    if FDROID_METADATA.exists() and (not app_id or app_id in FDROID_METADATA.name):
        channels.append("F-Droid metadata present under fdroid/metadata/")
    if "play.google.com" in readme.lower() or "Play Store" in fdroid:
        channels.append("Google Play listing referenced")
    if not channels:
        channels.append("No install channel detected in README or F-Droid metadata")

    return channels


def _issue_field(body: str, label: str) -> str:
    lines = (body or "").splitlines()
    start: int | None = None
    label_lower = label.lower()
    for index, line in enumerate(lines):
        if line.strip().lower() == f"### {label_lower}":
            start = index + 1
            break
    if start is None:
        return ""

    values: list[str] = []
    for line in lines[start:]:
        if line.startswith("### "):
            break
        values.append(line)
    value = re.sub(r"\n{3,}", "\n\n", "\n".join(values)).strip()
    if value.lower() in {"_no response_", "no response", "none", "n/a"}:
        return ""
    return value


def _package_from_play_url(value: str) -> str:
    match = re.search(r"[?&]id=([A-Za-z0-9._]+)", value or "")
    return match.group(1) if match else ""


def _issue_labels(issue: dict[str, object]) -> set[str]:
    labels = issue.get("labels") or []
    names: set[str] = set()
    if isinstance(labels, list):
        for label in labels:
            if isinstance(label, dict):
                name = str(label.get("name") or "")
            else:
                name = str(label)
            if name:
                names.add(name)
    return names


# Android needs two or more dot-separated segments, each starting with a letter.
ANDROID_PACKAGE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+$")


def _is_icon_request(issue: dict[str, object]) -> bool:
    """True for the icon request form, labeled or not.

    GitHub drops a form's `icon-request` label when the repo has no label by
    that name, so the form's title prefix and field headings count too.
    """
    if "icon-request" in _issue_labels(issue):
        return True
    if str(issue.get("title") or "").strip().lower().startswith("[icon]"):
        return True
    headings = {line.strip().lower() for line in str(issue.get("body") or "").splitlines()}
    return (
        {"### app name", "### package name"} <= headings
        or {"### app name", "### phone brand and model"} <= headings
    )


# Answers to the request form's "Where did the app come from?" dropdown.
REQUEST_SOURCE_LABEL = "Where did the app come from?"
REQUEST_SYSTEM_APP_PREFIX = "it came with my phone"
REQUEST_PLAY_PREFIX = "google play"


def _request_source(value: str) -> str:
    lowered = value.strip().lower()
    if lowered.startswith(REQUEST_SYSTEM_APP_PREFIX):
        return "system"
    if lowered.startswith(REQUEST_PLAY_PREFIX):
        return "play"
    return "other" if lowered else ""


def _normalize_issue(issue: dict[str, object]) -> dict[str, object]:
    body = str(issue.get("body") or "")
    package_name = _issue_field(body, "Package name")
    if not package_name:
        package_name = _package_from_play_url(
            _issue_field(body, "Play Store link") or _issue_field(body, "Play Store URL")
        )

    # The current form has one optional field for either value; older issues
    # used a separate "ComponentInfo (optional)" field.
    advanced = _issue_field(body, "Package name or ComponentInfo (optional)")
    component_raw = _issue_field(body, "ComponentInfo (optional)") or advanced
    component = ""
    if component_raw:
        try:
            component = _norm_component(component_raw)
        except ValueError:
            component = ""
    if not package_name and component:
        package_name = _parse_component(component)[0]
    if not package_name and advanced and ANDROID_PACKAGE_RE.match(advanced.strip()):
        package_name = advanced.strip()

    return {
        "number": int(issue.get("number") or 0),
        "title": str(issue.get("title") or ""),
        "url": str(issue.get("html_url") or ""),
        "app_name": _issue_field(body, "App name"),
        "package": package_name.strip(),
        "component": component,
        "source": _request_source(_issue_field(body, REQUEST_SOURCE_LABEL)),
        "device": _issue_field(body, "Phone brand and model"),
        "labels": _issue_labels(issue),
    }


def _load_issues_from_file(path: Path) -> list[dict[str, object]]:
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    if isinstance(raw, dict) and isinstance(raw.get("issues"), list):
        raw = raw["issues"]
    if not isinstance(raw, list):
        raise ValueError("issue input must be a JSON list or an object with an issues list")
    return [item for item in raw if isinstance(item, dict)]


def _fetch_icon_request_issues(repo: str, errors: list[str]) -> list[dict[str, object]]:
    issues: list[dict[str, object]] = []
    page = 1
    while True:
        endpoint = f"issues?state=open&per_page=100&page={page}"
        data = _github_json(repo, endpoint, errors)
        if not isinstance(data, list):
            break
        page_issues = [
            item for item in data
            if isinstance(item, dict) and "pull_request" not in item and _is_icon_request(item)
        ]
        issues.extend(page_issues)
        if len(data) < 100:
            break
        page += 1
    return issues


def _coverage_drawable_base(drawable: str) -> str:
    name = drawable.strip().removesuffix(".xml").removesuffix(".png").removesuffix(".webp")
    if name.startswith(GLYPH_PREFIX):
        name = name.removeprefix(GLYPH_PREFIX)
    for prefix in ERA_PREFIXES:
        if name.startswith(prefix):
            return name.removeprefix(prefix)
    if name.startswith(PLACEHOLDER_PREFIX):
        return name.removeprefix(PLACEHOLDER_PREFIX)
    return name


def _coverage_humanize(value: str) -> str:
    cleaned = re.sub(r"[_\-.]+", " ", _coverage_drawable_base(value)).strip()
    return " ".join(part.capitalize() for part in cleaned.split())


def _coverage_drawable_priority(drawable: str) -> tuple[int, str]:
    if drawable.startswith("ios18_"):
        return (0, drawable)
    if drawable.startswith(TP_PREFIX):
        return (1, drawable)
    if drawable.startswith("ios26_lg_"):
        return (2, drawable)
    if drawable.startswith("ios17_"):
        return (3, drawable)
    if drawable.startswith("ios16_"):
        return (4, drawable)
    if drawable.startswith("ios15_"):
        return (5, drawable)
    if drawable.startswith("ios14_"):
        return (6, drawable)
    if drawable.startswith(PLACEHOLDER_PREFIX):
        return (7, drawable)
    return (8, drawable)


def _coverage_existing_drawables_by_base() -> dict[str, str]:
    drawables: set[str] = set()
    for path in _preview_png_paths():
        drawables.add(path.stem)
    for path in DRAWABLE_VEC.glob("*.xml"):
        drawables.add(path.stem)

    by_base: dict[str, str] = {}
    for drawable in sorted(drawables):
        if (
            drawable.startswith(GLYPH_PREFIX)
            or drawable.endswith(("_mono", "_themed"))
            or _is_dynamic_variant(drawable)
        ):
            continue
        base = _coverage_drawable_base(drawable)
        if not base:
            continue
        current = by_base.get(base)
        if current is None or _coverage_drawable_priority(drawable) < _coverage_drawable_priority(current):
            by_base[base] = drawable
    return by_base


def _coverage_slug(value: str) -> str:
    value = value.lower()
    value = re.sub(r"[^a-z0-9]+", "_", value).strip("_")
    return re.sub(r"_+", "_", value)


def _coverage_candidate_keys(candidate: dict[str, object]) -> list[str]:
    keys: list[str] = []
    for drawable in sorted(candidate["drawables"]):  # type: ignore[index]
        keys.append(_coverage_drawable_base(str(drawable)))
    for title in sorted(candidate["titles"]):  # type: ignore[index]
        keys.append(_coverage_slug(str(title)))
    package_name = str(candidate["package"])
    package_parts = [part for part in package_name.split(".") if part]
    keys.extend(_coverage_slug(part) for part in reversed(package_parts[-3:]))
    return [key for key in dict.fromkeys(keys) if key]


def _coverage_parse_source_spec(spec: str) -> tuple[str, str]:
    if "=" in spec:
        name, locator = spec.split("=", 1)
        return name.strip() or locator.strip(), locator.strip()
    path = _repo_relative_path(spec)
    return path.stem or spec, spec


def _coverage_read_source(locator: str, timeout: float) -> str:
    if re.match(r"https?://", locator, re.IGNORECASE):
        request = urllib.request.Request(
            locator,
            headers={
                "Accept": "application/xml,text/xml,*/*",
                "User-Agent": "iOSIconPack-coverage-gap",
            },
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read().decode("utf-8-sig")
    return _repo_relative_path(locator).read_text(encoding="utf-8-sig")


def _coverage_parse_appfilter_source(name: str, locator: str, content: str) -> list[dict[str, object]]:
    try:
        root = ET.fromstring(content)
    except ET.ParseError as exc:
        raise ValueError(f"{name}: XML parse error: {exc}") from exc

    signals: list[dict[str, object]] = []
    for element in root.iter():
        component = (element.get("component") or "").strip()
        if not component:
            continue
        try:
            normalized = _norm_component(component)
            package_name, _ = _parse_component(normalized)
        except ValueError:
            continue

        drawable = (
            element.get("drawable")
            or element.get("name")
            or element.get("prefix")
            or ""
        ).strip()
        title = (element.get("name") or _coverage_humanize(drawable)).strip()
        if not title:
            title = package_name.split(".")[-1]
        signals.append(
            {
                "source": name,
                "kind": "public",
                "package": package_name,
                "component": normalized,
                "drawable": _coverage_drawable_base(drawable),
                "title": title,
            }
        )
    return signals


def _coverage_issue_signals(raw_issues: list[dict[str, object]], include_all: bool) -> list[dict[str, object]]:
    signals: list[dict[str, object]] = []
    for issue in raw_issues:
        if not include_all and not _is_icon_request(issue):
            continue
        normalized = _normalize_issue(issue)
        package_name = str(normalized.get("package") or "")
        component = str(normalized.get("component") or "")
        if component:
            try:
                package_name, _ = _parse_component(component)
            except ValueError:
                pass
        if not package_name:
            continue
        app_name = str(normalized.get("app_name") or normalized.get("title") or package_name)
        signals.append(
            {
                "source": "request",
                "kind": "request",
                "package": package_name,
                "component": component,
                "drawable": "",
                "title": app_name,
                "number": int(normalized.get("number") or 0),
                "url": str(normalized.get("url") or ""),
            }
        )
    return signals


def _inventory_package_from_line(line: str) -> str:
    stripped = line.strip()
    lower = stripped.lower()
    if lower.startswith("package:"):
        value = stripped.split(":", 1)[1].strip()
        if "=" in value:
            value = value.rsplit("=", 1)[1].strip()
        return value

    package_match = re.search(r"Package\s+\[([A-Za-z0-9._]+)\]", stripped)
    if package_match:
        return package_match.group(1)

    key_match = re.search(r"\b(?:packageName|package)\s*[:=]\s*['\"]?([A-Za-z0-9._]+)", stripped)
    if key_match:
        return key_match.group(1)

    return _package_from_play_url(stripped)


def _inventory_label_from_line(line: str) -> str:
    stripped = line.strip()
    for pattern in (
        r"application-label(?:-[a-zA-Z0-9_]+)?\s*:\s*['\"]?(.+?)['\"]?$",
        r"(?:app\s*name|app_name|appLabel|label|title)\s*[:=]\s*['\"]?(.+?)['\"]?$",
    ):
        match = re.search(pattern, stripped, re.IGNORECASE)
        if match:
            return match.group(1).strip().strip("'\"")
    return ""


def _inventory_users_from_line(line: str) -> tuple[set[str], bool]:
    users: set[str] = set()
    work_profile = bool(re.search(r"\bwork[- ]?profile\b", line, re.IGNORECASE))
    for match in re.finditer(r"\buser(?:Id)?\s*[:= ]\s*(\d+)", line, re.IGNORECASE):
        users.add(match.group(1))
    for match in re.finditer(r"\bprofile\s*[:= ]\s*(\d+)", line, re.IGNORECASE):
        users.add(match.group(1))
    if any(user != "0" for user in users):
        work_profile = True
    return users, work_profile


def _inventory_new_record(package_name: str) -> dict[str, object]:
    return {
        "package": package_name,
        "labels": set(),
        "components": set(),
        "users": set(),
        "work_profile": False,
    }


def _inventory_record_key(package_name: str) -> str:
    return package_name.strip().lower()


def _inventory_add_record(
    records: dict[str, dict[str, object]],
    package_name: str,
) -> dict[str, object]:
    key = _inventory_record_key(package_name)
    record = records.setdefault(key, _inventory_new_record(package_name.strip()))
    return record


def _inventory_add_component(record: dict[str, object], component: str) -> None:
    try:
        normalized = _norm_component(component)
    except ValueError:
        return
    components = record["components"]
    if isinstance(components, set):
        components.add(normalized)


def _inventory_add_label(record: dict[str, object], label: str) -> None:
    label = label.strip()
    if not label:
        return
    labels = record["labels"]
    if isinstance(labels, set):
        labels.add(label)


def _inventory_add_users(record: dict[str, object], users: set[str], work_profile: bool) -> None:
    current = record["users"]
    if isinstance(current, set):
        current.update(users)
    if work_profile:
        record["work_profile"] = True


def _inventory_json_items(raw: object) -> list[dict[str, object]]:
    if isinstance(raw, dict):
        for key in ("packages", "apps", "inventory", "items", "requests"):
            value = raw.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
        return [raw]
    if isinstance(raw, list):
        return [item for item in raw if isinstance(item, dict)]
    return []


def _inventory_records_from_json(raw: object) -> list[dict[str, object]]:
    records: dict[str, dict[str, object]] = {}
    for item in _inventory_json_items(raw):
        package_name = str(
            item.get("package")
            or item.get("packageName")
            or item.get("package_name")
            or item.get("id")
            or ""
        ).strip()
        component = str(
            item.get("component")
            or item.get("componentInfo")
            or item.get("component_info")
            or item.get("activity")
            or ""
        ).strip()
        if component and not package_name:
            try:
                package_name, _ = _parse_component(_norm_component(component))
            except ValueError:
                package_name = ""
        if not package_name:
            package_name = _package_from_play_url(str(item.get("playStoreUrl") or item.get("play_store_url") or ""))
        if not package_name:
            continue

        record = _inventory_add_record(records, package_name)
        if component:
            _inventory_add_component(record, component)
        for label_key in ("label", "appLabel", "app_name", "appName", "name", "title"):
            _inventory_add_label(record, str(item.get(label_key) or ""))
        users: set[str] = set()
        for user_key in ("user", "userId", "user_id", "profile", "profileId", "profile_id"):
            value = item.get(user_key)
            if isinstance(value, list):
                users.update(str(part) for part in value if str(part).strip())
            elif value is not None and str(value).strip():
                users.add(str(value).strip())
        work_profile = bool(item.get("workProfile") or item.get("work_profile"))
        if any(user != "0" for user in users):
            work_profile = True
        _inventory_add_users(record, users, work_profile)

    return _inventory_finalize_records(records)


def _inventory_records_from_text(text: str) -> list[dict[str, object]]:
    records: dict[str, dict[str, object]] = {}
    current: dict[str, object] | None = None

    for line in text.splitlines():
        package_name = _inventory_package_from_line(line)
        if package_name:
            current = _inventory_add_record(records, package_name)

        for component_match in _COMPONENT_INFO_RE.finditer(line):
            component = f"ComponentInfo{{{component_match.group(1)}/{component_match.group(2)}}}"
            try:
                component_package, _ = _parse_component(_norm_component(component))
            except ValueError:
                continue
            component_record = _inventory_add_record(records, component_package)
            _inventory_add_component(component_record, component)
            current = component_record

        if current is not None:
            label = _inventory_label_from_line(line)
            if label:
                _inventory_add_label(current, label)
            users, work_profile = _inventory_users_from_line(line)
            _inventory_add_users(current, users, work_profile)

    return _inventory_finalize_records(records)


def _inventory_finalize_records(records: dict[str, dict[str, object]]) -> list[dict[str, object]]:
    finalized: list[dict[str, object]] = []
    for record in records.values():
        labels = sorted(str(label) for label in record.get("labels", set()) if str(label).strip())
        components = sorted(str(component) for component in record.get("components", set()) if str(component).strip())
        users = sorted(str(user) for user in record.get("users", set()) if str(user).strip())
        work_profile = bool(record.get("work_profile")) or any(user != "0" for user in users)
        finalized.append(
            {
                "package": str(record.get("package") or ""),
                "labels": labels,
                "app_name": labels[0] if labels else str(record.get("package") or ""),
                "components": components,
                "users": users,
                "work_profile_ambiguous": work_profile or len(users) > 1,
            }
        )
    return sorted(finalized, key=lambda item: str(item["package"]))


def _inventory_load(path: Path) -> tuple[list[dict[str, object]], str]:
    text = path.read_text(encoding="utf-8-sig")
    stripped = text.lstrip()
    if stripped.startswith(("{", "[")):
        try:
            raw = json.loads(text)
        except json.JSONDecodeError:
            raw = None
        if raw is not None:
            return _inventory_records_from_json(raw), "json"
    return _inventory_records_from_text(text), "text"


def _inventory_issue_url(package_name: str) -> str:
    return f"https://play.google.com/store/apps/details?id={package_name}"


def _inventory_classify_records(
    records: list[dict[str, object]],
    by_component: dict[str, str],
    by_package: dict[str, list[tuple[str, str]]],
) -> list[dict[str, object]]:
    classified: list[dict[str, object]] = []
    for record in records:
        package_name = str(record.get("package") or "")
        components = [str(component) for component in record.get("components", [])]
        covered_by = _coverage_local_evidence(package_name, set(components), by_component, by_package)
        component = components[0] if components else ""
        status = "covered" if covered_by else ("ready-to-map" if component else "needs-component")
        suggested_appfilter = (
            f'<item component="{component}" drawable="TODO_DRAWABLE" />'
            if component and not covered_by
            else ""
        )
        classified.append(
            {
                "app_name": str(record.get("app_name") or package_name),
                "package": package_name,
                "component_info": component,
                "components": components,
                "play_store_url": _inventory_issue_url(package_name),
                "status": status,
                "covered_by": covered_by,
                "work_profile_ambiguous": bool(record.get("work_profile_ambiguous")),
                "users": list(record.get("users", [])),
                "candidate_appfilter_item": suggested_appfilter,
                # Keys match the icon request form's field labels.
                "request_record": {
                    "App name": str(record.get("app_name") or package_name),
                    "Play Store link": _inventory_issue_url(package_name),
                    "Package name or ComponentInfo (optional)": component or package_name,
                    "Anything else": (
                        "Imported from local package inventory; verify personal/work-profile component before mapping."
                        if record.get("work_profile_ambiguous")
                        else "Imported from local package inventory."
                    ),
                },
            }
        )
    return classified


# Blueprint 2.5.1 and 2.6.0 email in-app requests as IconRequest-<yyyyMMdd_HHmmss>.zip
# holding appfilter_<stamp>.xml, appmap_<stamp>.xml, theme_resources_<stamp>.xml
# and one <drawable>.png per app (dev.jahir.blueprint.data.requests.SendIconRequest).
# Each appfilter entry is "<!-- App name -->" followed by a multi-line <item>.
# App names are written unescaped, so the files are read with a regex, not XML.
REQUEST_ZIP_ITEM_RE = re.compile(
    r"(?:<!--(?P<name>(?:(?!-->).)*)-->\s*)?"
    r"<item\s+component=\"(?P<component>[^\"]*)\"\s+drawable=\"(?P<drawable>[^\"]*)\"\s*/>",
    re.S,
)
REQUEST_ZIP_MAX_MEMBER_BYTES = 4 * 1024 * 1024


def _request_zip_entries(text: str) -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    for match in REQUEST_ZIP_ITEM_RE.finditer(text):
        try:
            component = _norm_component(match.group("component"))
        except ValueError:
            continue
        entries.append(
            {
                "app_name": (match.group("name") or "").strip(),
                "component_info": component,
                "suggested_drawable": match.group("drawable").strip(),
            }
        )
    return entries


def _request_zip_read_archive(path: Path) -> list[tuple[str, str, set[str]]]:
    """Return (appfilter member, text, icon names) for each appfilter in a ZIP.

    Members are read in memory and size-checked first; nothing is extracted.
    """
    found: list[tuple[str, str, set[str]]] = []
    with zipfile.ZipFile(path) as archive:
        infos = archive.infolist()
        icons = {
            Path(info.filename).stem
            for info in infos
            if info.filename.lower().endswith(".png") and not info.is_dir()
        }
        for info in infos:
            name = Path(info.filename).name
            if not (name.lower().startswith("appfilter") and name.lower().endswith(".xml")):
                continue
            if info.file_size > REQUEST_ZIP_MAX_MEMBER_BYTES:
                raise ValueError(f"{path.name}:{info.filename} is larger than {REQUEST_ZIP_MAX_MEMBER_BYTES} bytes")
            text = archive.read(info).decode("utf-8-sig", errors="replace")
            found.append((f"{path.name}:{info.filename}", text, icons))
    if not found:
        raise ValueError(f"{path.name} has no appfilter XML; is it an icon request ZIP?")
    return found


def _request_zip_sources(path: Path) -> list[tuple[str, str, set[str]]]:
    """Read a request ZIP, an extracted request folder, or a folder of ZIPs."""
    if path.is_file():
        return _request_zip_read_archive(path)
    if not path.is_dir():
        raise OSError(f"{path} does not exist")
    found: list[tuple[str, str, set[str]]] = []
    for archive in sorted(path.glob("*.zip")):
        found.extend(_request_zip_read_archive(archive))
    icons = {icon.stem for icon in path.glob("*.png")}
    for xml_path in sorted(path.glob("appfilter*.xml")):
        if xml_path.stat().st_size > REQUEST_ZIP_MAX_MEMBER_BYTES:
            raise ValueError(f"{xml_path.name} is larger than {REQUEST_ZIP_MAX_MEMBER_BYTES} bytes")
        found.append((xml_path.name, xml_path.read_text(encoding="utf-8-sig", errors="replace"), icons))
    if not found:
        raise ValueError(f"{path} has no request ZIPs or appfilter XML")
    return found


def _request_zip_records(
    sources: list[tuple[str, str, set[str]]],
    by_component: dict[str, str],
    by_package: dict[str, list[tuple[str, str]]],
    existing_by_base: dict[str, str],
) -> list[dict[str, object]]:
    merged: dict[str, dict[str, object]] = {}
    for source, text, icons in sources:
        for entry in _request_zip_entries(text):
            component = entry["component_info"]
            record = merged.get(component)
            if record is None:
                package_name, _ = _parse_component(component)
                record = {
                    "app_name": entry["app_name"] or package_name,
                    "package": package_name,
                    "component_info": component,
                    "suggested_drawable": entry["suggested_drawable"],
                    "icon_included": False,
                    "requests": 0,
                    "sources": [],
                }
                merged[component] = record
            record["requests"] = int(record["requests"]) + 1
            record["sources"].append(source)  # type: ignore[union-attr]
            if entry["suggested_drawable"] in icons:
                record["icon_included"] = True

    records: list[dict[str, object]] = []
    for component, record in merged.items():
        package_name = str(record["package"])
        covered_by = by_component.get(component, "")
        if covered_by:
            status = "already-covered"
            drawable = covered_by
            reason = "exact component already mapped"
        else:
            status = "ready-to-map"
            package_hits = by_package.get(package_name) or []
            base = re.sub(r"[^a-z0-9_]", "", str(record["suggested_drawable"]).lower())
            if package_hits:
                drawable = package_hits[0][1]
                reason = f"new launcher activity; {package_name} already uses {drawable}"
            elif base in existing_by_base:
                drawable = existing_by_base[base]
                reason = f"existing artwork matches the requested name '{base}'"
            else:
                drawable = "TODO_DRAWABLE"
                reason = "needs new artwork"
        records.append(
            {
                **record,
                "status": status,
                "covered_by": f"{component} -> {covered_by}" if covered_by else "",
                "candidate_drawable": drawable,
                "candidate_reason": reason,
                "candidate_appfilter_item": "" if covered_by else _af_item(drawable, component).strip(),
                # Keys match the icon request form's field labels.
                "request_record": {
                    "App name": str(record["app_name"]),
                    "Package name or ComponentInfo (optional)": component,
                    "Anything else": "Imported from an in-app request email.",
                },
            }
        )
    order = {"ready-to-map": 0, "already-covered": 1}
    return sorted(
        records,
        key=lambda item: (order.get(str(item["status"]), 2), -int(item["requests"]), str(item["app_name"]).lower()),
    )


def _coverage_local_evidence(
    package_name: str,
    components: set[str],
    by_component: dict[str, str],
    by_package: dict[str, list[tuple[str, str]]],
) -> str:
    for component in sorted(components):
        drawable = by_component.get(component)
        if drawable:
            return f"{component} -> {drawable}"
    mappings = by_package.get(package_name) or []
    if mappings:
        component, drawable = mappings[0]
        return f"{component} -> {drawable}"
    return ""


def _coverage_score(candidate: dict[str, object]) -> int:
    requests = candidate["requests"]  # type: ignore[index]
    source_counts = candidate["source_counts"]  # type: ignore[index]
    components = candidate["components"]  # type: ignore[index]
    request_count = len(requests)
    public_source_count = len(source_counts)
    public_component_count = sum(int(count) for count in source_counts.values())  # type: ignore[union-attr]
    score = request_count * 50
    score += public_source_count * 18
    score += min(public_component_count, 20) * 2
    if request_count and public_source_count:
        score += 15
    if candidate.get("existing_drawable"):
        score += 6
    if len(components) > 1:
        score += min(len(components) - 1, 10)
    return score


def _coverage_component_guess(candidate: dict[str, object]) -> str:
    components = sorted(candidate["components"])  # type: ignore[index]
    if components:
        suffix = f" (+{len(components) - 1} more)" if len(components) > 1 else ""
        return components[0] + suffix
    return "needs ComponentInfo"


def _coverage_signal_summary(candidate: dict[str, object]) -> str:
    parts: list[str] = []
    requests = sorted(int(number) for number in candidate["requests"])  # type: ignore[index]
    if requests:
        parts.append("requests " + ",".join(f"#{number}" for number in requests))
    source_counts = candidate["source_counts"]  # type: ignore[index]
    for source, count in sorted(source_counts.items()):  # type: ignore[union-attr]
        parts.append(f"{source} x{count}")
    return "; ".join(parts) or "none"


def _coverage_build_candidates(
    signals: list[dict[str, object]],
    by_component: dict[str, str],
    by_package: dict[str, list[tuple[str, str]]],
) -> tuple[list[dict[str, object]], int]:
    existing_by_base = _coverage_existing_drawables_by_base()
    candidates: dict[str, dict[str, object]] = {}

    for signal in signals:
        package_name = str(signal.get("package") or "")
        if not package_name:
            continue
        candidate = candidates.setdefault(
            package_name,
            {
                "package": package_name,
                "titles": set(),
                "components": set(),
                "drawables": set(),
                "requests": set(),
                "request_urls": [],
                "source_counts": {},
                "covered_by": "",
                "existing_drawable": "",
                "score": 0,
            },
        )
        title = str(signal.get("title") or "")
        component = str(signal.get("component") or "")
        drawable = str(signal.get("drawable") or "")
        if title:
            candidate["titles"].add(title)  # type: ignore[union-attr]
        if component:
            candidate["components"].add(component)  # type: ignore[union-attr]
        if drawable:
            candidate["drawables"].add(drawable)  # type: ignore[union-attr]

        if signal.get("kind") == "request":
            number = int(signal.get("number") or 0)
            if number:
                candidate["requests"].add(number)  # type: ignore[union-attr]
            url = str(signal.get("url") or "")
            if url:
                candidate["request_urls"].append(url)  # type: ignore[union-attr]
        else:
            source = str(signal.get("source") or "public")
            source_counts = candidate["source_counts"]  # type: ignore[index]
            source_counts[source] = int(source_counts.get(source, 0)) + 1  # type: ignore[union-attr]

    covered_count = 0
    for candidate in candidates.values():
        package_name = str(candidate["package"])
        components = candidate["components"]  # type: ignore[index]
        covered_by = _coverage_local_evidence(package_name, components, by_component, by_package)  # type: ignore[arg-type]
        candidate["covered_by"] = covered_by
        if covered_by:
            covered_count += 1

        for key in _coverage_candidate_keys(candidate):
            existing = existing_by_base.get(key)
            if existing:
                candidate["existing_drawable"] = existing
                break
        candidate["score"] = _coverage_score(candidate)

    ordered = sorted(
        candidates.values(),
        key=lambda item: (-int(item["score"]), str(item["package"])),
    )
    return ordered, covered_count


def _print_bullets(items: list[str] | tuple[str, ...], indent: str = "  - ") -> None:
    for item in items:
        print(f"{indent}{item}")


def _gradle_wrapper() -> Path:
    return REPO_ROOT / ("gradlew.bat" if os.name == "nt" else "gradlew")


def _format_bytes(size: int) -> str:
    mib = size / (1024 * 1024)
    return f"{mib:.2f} MiB ({size:,} bytes)"


def _gradle_env() -> dict[str, str]:
    env = os.environ.copy()
    if not env.get("JAVA_HOME"):
        android_studio_jbr = Path("C:/Program Files/Android/Android Studio/jbr")
        if android_studio_jbr.exists():
            env["JAVA_HOME"] = str(android_studio_jbr)
    if not env.get("ANDROID_HOME"):
        local_appdata = env.get("LOCALAPPDATA")
        if local_appdata:
            android_sdk = Path(local_appdata) / "Android" / "Sdk"
            if android_sdk.exists():
                env["ANDROID_HOME"] = str(android_sdk)
    return env


def _declared_maven_repositories() -> tuple[list[dict[str, str]], list[str]]:
    build_gradle = REPO_ROOT / "build.gradle"
    text = _read(build_gradle)
    declared: list[dict[str, str]] = []
    errors: list[str] = []

    for repo in MAVEN_REPOSITORIES:
        if repo["declaration"] in text:
            declared.append(repo)

    known_urls = {repo["url"] for repo in MAVEN_REPOSITORIES}
    known_urls.add("https://jitpack.io")
    for match in re.finditer(r"maven\s*\{\s*url\s*=?\s*['\"]([^'\"]+)['\"]", text, re.DOTALL):
        url = match.group(1).rstrip("/")
        if url not in known_urls:
            errors.append(f"undocumented Maven repository in build.gradle: {url}")

    return declared, errors


def _gradle_dependency_report() -> tuple[int, str, str]:
    gradle = _gradle_wrapper()
    if not gradle.exists():
        return 1, "", f"Gradle wrapper not found: {gradle}"

    command = [
        str(gradle),
        "--console",
        "plain",
        ":app:dependencies",
        "--configuration",
        "releaseRuntimeClasspath",
        "buildEnvironment",
        "--no-daemon",
    ]
    result = subprocess.run(
        command,
        cwd=REPO_ROOT,
        env=_gradle_env(),
        capture_output=True,
        text=True,
    )
    return result.returncode, result.stdout, result.stderr


def _parse_gradle_artifacts(report: str) -> dict[tuple[str, str, str], set[str]]:
    artifacts: dict[tuple[str, str, str], set[str]] = {}
    current_scope = ""
    coord_re = re.compile(r"^([A-Za-z0-9_.\-$]+):([A-Za-z0-9_.\-$]+):([^\s()]+)")

    for raw_line in report.splitlines():
        line = raw_line.strip()
        if line.startswith("releaseRuntimeClasspath "):
            current_scope = "releaseRuntimeClasspath"
            continue
        if line == "classpath":
            current_scope = "buildscriptClasspath"
            continue
        if not current_scope or "(c)" in line:
            continue

        marker = re.search(r"(?:\+---|\\---)\s+(.+)", line)
        if not marker:
            continue
        dep_text = marker.group(1)
        dep_text = dep_text.split(" (*)", 1)[0].split(" (n)", 1)[0].strip()
        original, _, resolved = dep_text.partition(" -> ")
        original = original.strip()
        if not original:
            continue
        if resolved:
            resolved_parts = resolved.strip().split()
            if not resolved_parts:
                continue
            target = resolved_parts[0]
        else:
            original_parts = original.split()
            if not original_parts:
                continue
            target = original_parts[0]
        if target.count(":") < 2:
            target_match = coord_re.match(original)
            if not target_match:
                continue
            group, name, _ = target_match.groups()
            target = f"{group}:{name}:{target}"

        match = coord_re.match(target)
        if not match:
            continue
        version = match.group(3)
        if "{" in version or "}" in version:
            continue
        artifact = (match.group(1), match.group(2), version)
        artifacts.setdefault(artifact, set()).add(current_scope)

    return artifacts


def _maven_pom_url(repo: dict[str, str], group: str, artifact: str, version: str) -> str:
    path = "/".join(group.split("."))
    return f"{repo['url'].rstrip('/')}/{path}/{artifact}/{version}/{artifact}-{version}.pom"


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


def _repo_probe_order(
    group: str,
    declared_repos: list[dict[str, str]],
) -> list[dict[str, str]]:
    allow_jitpack = group.startswith(JITPACK_HINT_PREFIXES)
    if group.startswith("androidx.") or group.startswith("com.android.") or group.startswith("com.google.android."):
        preferred = ("google", "mavenCentral")
    elif allow_jitpack:
        preferred = ("mavenCentral", "jitpack", "google")
    else:
        preferred = ("mavenCentral", "google")

    declared_by_id = {repo["id"]: repo for repo in declared_repos}
    ordered: list[dict[str, str]] = []
    for repo_id in preferred:
        repo = declared_by_id.get(repo_id)
        if repo is not None:
            ordered.append(repo)
    for repo in declared_repos:
        if repo["id"] == "jitpack" and not allow_jitpack:
            continue
        if repo not in ordered:
            ordered.append(repo)
    return ordered


def _pom_metadata(pom_xml: str) -> tuple[str, str]:
    try:
        root = ET.fromstring(pom_xml)
    except ET.ParseError:
        return "missing", "missing"

    def text_at(path: str) -> str:
        node = root.find(path)
        return (node.text or "").strip() if node is not None else ""

    licenses = [
        (node.text or "").strip()
        for node in root.findall(".//{*}licenses/{*}license/{*}name")
        if (node.text or "").strip()
    ]
    license_text = ", ".join(dict.fromkeys(licenses)) if licenses else "missing"
    source_url = (
        text_at(".//{*}scm/{*}url")
        or text_at(".//{*}scm/{*}connection")
        or text_at(".//{*}url")
        or "missing"
    )
    return license_text, source_url


def _resolve_maven_artifact(
    artifact: tuple[str, str, str],
    declared_repos: list[dict[str, str]],
    timeout: float,
) -> dict[str, str]:
    group, name, version = artifact
    misses: list[str] = []
    for repo in _repo_probe_order(group, declared_repos):
        url = _maven_pom_url(repo, group, name, version)
        pom, error = _fetch_text(url, timeout)
        if pom is None:
            misses.append(f"{repo['id']}:{error}")
            continue
        license_text, source_url = _pom_metadata(pom)
        return {
            "coordinate": f"{group}:{name}:{version}",
            "repository": repo["id"],
            "repository_name": repo["name"],
            "pom_url": url,
            "license": license_text,
            "source": source_url,
            "status": "OK",
        }

    return {
        "coordinate": f"{group}:{name}:{version}",
        "repository": "unresolved",
        "repository_name": "unresolved",
        "pom_url": "missing",
        "license": "missing",
        "source": "missing",
        "status": "; ".join(misses) if misses else "no declared repositories",
    }


_PRERELEASE_VERSION_RE = re.compile(
    r"(?:^|[.\-+_])(?:alpha|beta|rc|dev|preview|eap|snapshot|milestone|m\d|canary)",
    re.IGNORECASE,
)


def _is_stable_version(version: str) -> bool:
    return bool(version) and _PRERELEASE_VERSION_RE.search(version) is None


def _version_sort_key(version: str) -> tuple[int, int, int, int, str]:
    numbers = [int(value) for value in re.findall(r"\d+", version)]
    padded = (numbers + [0, 0, 0, 0])[:4]
    return (*padded, version.lower())


def _latest_stable_version(versions: list[str]) -> str:
    stable = [version for version in versions if _is_stable_version(version)]
    if not stable:
        return ""
    return sorted(stable, key=_version_sort_key)[-1]


def _maven_metadata_url(repo: dict[str, str], group: str, artifact: str) -> str:
    path = "/".join(group.split("."))
    return f"{repo['url'].rstrip('/')}/{path}/{artifact}/maven-metadata.xml"


def _maven_metadata_versions(
    group: str,
    artifact: str,
    repositories: list[str],
    timeout: float,
) -> tuple[str, str, str]:
    misses: list[str] = []
    for repo_id in repositories:
        repo = MAVEN_REPOSITORY_BY_ID.get(repo_id)
        if repo is None:
            misses.append(f"{repo_id}: unknown repository")
            continue
        url = _maven_metadata_url(repo, group, artifact)
        content, error = _fetch_text(url, timeout)
        if content is None:
            misses.append(f"{repo_id}: {error}")
            continue
        try:
            root = ET.fromstring(content)
        except ET.ParseError as exc:
            misses.append(f"{repo_id}: malformed metadata ({exc})")
            continue
        versions = [
            (node.text or "").strip()
            for node in root.findall(".//{*}version")
            if (node.text or "").strip()
        ]
        latest = _latest_stable_version(versions)
        if latest:
            return latest, f"{repo['name']} ({url})", ""
        misses.append(f"{repo_id}: no stable versions in metadata")
    return "", "", "; ".join(misses)


def _pypi_versions(package: str, timeout: float) -> tuple[str, str]:
    url = f"https://pypi.org/pypi/{package}/json"
    content, error = _fetch_text(url, timeout)
    if content is None:
        return "", error or "unavailable"
    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        return "", f"invalid PyPI JSON: {exc}"
    releases = data.get("releases")
    if isinstance(releases, dict):
        latest = _latest_stable_version([str(version) for version in releases])
        if latest:
            return latest, url
    info = data.get("info")
    version = str(info.get("version") or "") if isinstance(info, dict) else ""
    return (version, url) if version else ("", "PyPI JSON did not include versions")


def _requirement_spec(package: str) -> tuple[str, str]:
    if not REQUIREMENTS_TXT.exists():
        return "", ""
    pattern = re.compile(
        r"^\s*" + re.escape(package) + r"\s*([<>=!~]=?)\s*([A-Za-z0-9_.!+\-]+)",
        re.IGNORECASE,
    )
    for line in REQUIREMENTS_TXT.read_text(encoding="utf-8").splitlines():
        stripped = line.split("#", 1)[0].strip()
        if not stripped:
            continue
        match = pattern.match(stripped)
        if match:
            return stripped, match.group(2)
    return "", ""


def _installed_python_distribution(package: str) -> str:
    try:
        return importlib.metadata.version(package)
    except importlib.metadata.PackageNotFoundError:
        return ""


def _dependency_specs() -> tuple[list[dict[str, str]], list[str]]:
    errors: list[str] = []

    def version_constant(name: str) -> str:
        return _required_match(
            f"Versions.{name}",
            VERSIONS_KT,
            rf'const\s+val\s+{re.escape(name)}\s*=\s*"([^"]+)"',
            errors,
        )

    agp = version_constant("gradle")
    kotlin = version_constant("kotlin")
    blueprint = version_constant("blueprint")
    pillow_requirement, pillow_minimum = _requirement_spec("Pillow")
    pillow_installed = _installed_python_distribution("Pillow")
    if not pillow_requirement:
        errors.append("requirements.txt: missing Pillow requirement")

    deps = [
        {
            "id": "agp",
            "name": "Android Gradle Plugin",
            "ecosystem": "Maven",
            "package": "com.android.tools.build:gradle",
            "current": agp,
            "advisory_version": agp,
            "scope": "buildscript",
            "repositories": "google,mavenCentral",
        },
        {
            "id": "kotlin",
            "name": "Kotlin Gradle Plugin",
            "ecosystem": "Maven",
            "package": "org.jetbrains.kotlin:kotlin-gradle-plugin",
            "current": kotlin,
            "advisory_version": kotlin,
            "scope": "buildscript",
            "repositories": "mavenCentral,google",
        },
        {
            "id": "blueprint",
            "name": "Blueprint dashboard",
            "ecosystem": "Maven",
            "package": "dev.jahir:Blueprint",
            "current": blueprint,
            "advisory_version": blueprint,
            "scope": "releaseRuntimeClasspath",
            "repositories": "mavenCentral,jitpack",
        },
        {
            "id": "pillow",
            "name": "Pillow",
            "ecosystem": "PyPI",
            "package": "Pillow",
            "current": pillow_installed or pillow_minimum,
            "advisory_version": pillow_installed or pillow_minimum,
            "scope": "local tooling",
            "repositories": "pypi",
            "requirement": pillow_requirement,
            "installed": pillow_installed,
        },
    ]
    return deps, errors


def _dependency_latest(dep: dict[str, str], timeout: float) -> tuple[str, str, str]:
    if dep["ecosystem"] == "PyPI":
        latest, source = _pypi_versions(dep["package"], timeout)
        return latest, source, "" if latest else source
    group, artifact = dep["package"].split(":", 1)
    latest, source, error = _maven_metadata_versions(
        group,
        artifact,
        [repo.strip() for repo in dep["repositories"].split(",") if repo.strip()],
        timeout,
    )
    return latest, source, error


def _is_newer_version(latest: str, current: str) -> bool:
    if not latest or not current:
        return False
    return _version_sort_key(latest) > _version_sort_key(current)


def _gradle_wrapper_version(properties_path: Path = GRADLE_WRAPPER_PROPERTIES) -> str:
    if not properties_path.exists():
        return ""
    match = re.search(
        r"gradle-([0-9]+(?:\.[0-9]+){1,3})-(?:bin|all)\.zip",
        properties_path.read_text(encoding="utf-8"),
    )
    return match.group(1) if match else ""


def _gradle_latest_version(timeout: float) -> tuple[str, str, str]:
    content, error = _fetch_text(GRADLE_SERVICES_VERSIONS_URL, timeout)
    if content is None:
        return "", "", error or "unavailable"
    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        return "", "", f"invalid Gradle versions JSON: {exc}"
    if not isinstance(data, list):
        return "", "", "Gradle versions response was not a list"
    versions = [
        str(item.get("version") or "")
        for item in data
        if isinstance(item, dict)
        and item.get("version")
        and not item.get("snapshot")
        and not item.get("nightly")
        and not item.get("releaseNightly")
    ]
    latest = _latest_stable_version(versions)
    return (latest, GRADLE_SERVICES_VERSIONS_URL, "") if latest else ("", "", "no stable Gradle versions")


def _toolchain_update_records(timeout: float) -> tuple[list[dict[str, object]], list[str]]:
    deps, errors = _dependency_specs()
    records: list[dict[str, object]] = []
    metadata_errors: list[str] = []

    for dep in deps:
        latest, source, error = _dependency_latest(dep, timeout)
        if error:
            metadata_errors.append(f"{dep['name']}: {error}")
        current = dep.get("current", "")
        status = "unknown"
        if latest and current:
            status = "update available" if _is_newer_version(latest, current) else "current"
        records.append(
            {
                **dep,
                "latest": latest,
                "latest_source": source,
                "status": status,
                "target_file": (
                    "requirements.txt" if dep["id"] == "pillow"
                    else "buildSrc/src/main/java/Versions.kt"
                ),
            }
        )

    current_gradle = _gradle_wrapper_version()
    latest_gradle, gradle_source, gradle_error = _gradle_latest_version(timeout)
    if gradle_error:
        metadata_errors.append(f"Gradle wrapper: {gradle_error}")
    gradle_status = "unknown"
    if latest_gradle and current_gradle:
        gradle_status = "update available" if _is_newer_version(latest_gradle, current_gradle) else "current"
    gradle_record: dict[str, object] = {
        "id": "gradle-wrapper",
        "name": "Gradle wrapper",
        "ecosystem": "Gradle",
        "package": "gradle-wrapper",
        "current": current_gradle,
        "latest": latest_gradle,
        "latest_source": gradle_source,
        "status": gradle_status,
        "scope": "local build",
        "target_file": "gradle/wrapper/gradle-wrapper.properties",
    }
    if gradle_status == "update available" and _gradle_wrapper_pins_checksum():
        checksum, checksum_error = _gradle_distribution_sha256(latest_gradle, timeout)
        if checksum_error:
            metadata_errors.append(f"Gradle wrapper: {checksum_error}")
        else:
            gradle_record["distribution_sha256"] = checksum
    records.append(gradle_record)
    return records, errors + metadata_errors


def _gradle_wrapper_distribution_type(properties_path: Path = GRADLE_WRAPPER_PROPERTIES) -> str:
    if not properties_path.exists():
        return "bin"
    match = re.search(r"gradle-[0-9.]+-(bin|all)\.zip", properties_path.read_text(encoding="utf-8"))
    return match.group(1) if match else "bin"


def _gradle_wrapper_pins_checksum(properties_path: Path = GRADLE_WRAPPER_PROPERTIES) -> bool:
    if not properties_path.exists():
        return False
    return re.search(r"(?m)^distributionSha256Sum=", properties_path.read_text(encoding="utf-8")) is not None


def _gradle_distribution_sha256(version: str, timeout: float) -> tuple[str, str]:
    url = (
        "https://services.gradle.org/distributions/"
        f"gradle-{version}-{_gradle_wrapper_distribution_type()}.zip.sha256"
    )
    content, error = _fetch_text(url, timeout)
    if content is None:
        return "", f"distribution checksum unavailable from {url}: {error}"
    checksum = content.strip().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", checksum):
        return "", f"distribution checksum from {url} is not a SHA-256 hex digest"
    return checksum, ""


def _toolchain_planned_updates(records: list[dict[str, object]]) -> list[dict[str, object]]:
    return [record for record in records if record.get("status") == "update available"]


def _toolchain_replace_version_constant(workspace: Path, name: str, version: str) -> None:
    path = workspace / VERSIONS_KT.relative_to(REPO_ROOT)
    # Bytes in and out: text mode would rewrite every LF as CRLF on Windows.
    content = path.read_bytes().decode("utf-8")
    pattern = rf'(const\s+val\s+{re.escape(name)}\s*=\s*")([^"]+)(")'
    updated, count = re.subn(pattern, rf"\g<1>{version}\3", content)
    if count != 1:
        raise ValueError(f"{_display_path(path)}: could not update Versions.{name}")
    path.write_bytes(updated.encode("utf-8"))


def _toolchain_replace_requirement(workspace: Path, package: str, version: str) -> None:
    path = workspace / REQUIREMENTS_TXT.relative_to(REPO_ROOT)
    content = path.read_bytes().decode("utf-8")
    pattern = re.compile(rf"(?im)^(\s*{re.escape(package)}\s*)([<>=!~]=?)([A-Za-z0-9_.!+\-]+)(.*)$")

    def replace(match: re.Match[str]) -> str:
        return f"{match.group(1)}>= {version}{match.group(4)}".replace(">= ", ">=")

    updated, count = pattern.subn(replace, content)
    if count != 1:
        raise ValueError(f"{_display_path(path)}: could not update {package} requirement")
    path.write_bytes(updated.encode("utf-8"))


def _toolchain_replace_gradle_wrapper(workspace: Path, version: str, sha256: str = "") -> None:
    path = workspace / GRADLE_WRAPPER_PROPERTIES.relative_to(REPO_ROOT)
    content = path.read_bytes().decode("utf-8")
    updated, count = re.subn(
        r"gradle-[0-9]+(?:\.[0-9]+){1,3}-(bin|all)\.zip",
        f"gradle-{version}-\\1.zip",
        content,
    )
    if count != 1:
        raise ValueError(f"{_display_path(path)}: could not update Gradle wrapper distributionUrl")
    # A pinned checksum must move with the URL, or the wrapper refuses the new download.
    if re.search(r"(?m)^distributionSha256Sum=", updated):
        if not sha256:
            raise ValueError(f"{_display_path(path)}: pinned distributionSha256Sum needs the new distribution's checksum")
        updated = re.sub(r"(?m)^distributionSha256Sum=[^\r\n]*", f"distributionSha256Sum={sha256}", updated)
    path.write_bytes(updated.encode("utf-8"))


def _toolchain_apply_updates(workspace: Path, updates: list[dict[str, object]]) -> list[str]:
    errors: list[str] = []
    version_constants = {
        "agp": "gradle",
        "kotlin": "kotlin",
        "blueprint": "blueprint",
    }
    for record in updates:
        dep_id = str(record["id"])
        latest = str(record.get("latest") or "")
        if not latest:
            errors.append(f"{record['name']}: latest version unavailable")
            continue
        try:
            if dep_id in version_constants:
                _toolchain_replace_version_constant(workspace, version_constants[dep_id], latest)
            elif dep_id == "pillow":
                _toolchain_replace_requirement(workspace, "Pillow", latest)
            elif dep_id == "gradle-wrapper":
                _toolchain_replace_gradle_wrapper(workspace, latest, str(record.get("distribution_sha256") or ""))
        except (OSError, ValueError) as exc:
            errors.append(str(exc))
    return errors


def _toolchain_worktree_add(workspace: Path) -> tuple[int, str, str]:
    result = subprocess.run(
        ["git", "worktree", "add", "--detach", str(workspace), "HEAD"],
        cwd=REPO_ROOT,
        text=True,
        capture_output=True,
    )
    return result.returncode, result.stdout, result.stderr


def _toolchain_worktree_remove(workspace: Path) -> None:
    subprocess.run(
        ["git", "worktree", "remove", "--force", str(workspace)],
        cwd=REPO_ROOT,
        text=True,
        capture_output=True,
    )


def _toolchain_gradle_command(workspace: Path, gradle: Path, tasks: list[str]) -> list[str]:
    """The rehearsal's Gradle command line.

    Upgraded artifacts have no entry in gradle/verification-metadata.xml, so
    the rehearsal writes their hashes into the temporary worktree's copy
    instead of failing verification. A real upgrade regenerates the file as
    CONTRIBUTING.md describes and reviews the diff.
    """
    command = [str(gradle)]
    if (workspace / "gradle" / "verification-metadata.xml").exists():
        command += ["--write-verification-metadata", "sha256"]
    return [*command, *tasks, "--no-daemon"]


def _toolchain_run_step(label: str, command: list[str], workspace: Path) -> int:
    print(f"\nrehearsal: {label}")
    print("  " + " ".join(command))
    env = _gradle_env() if command and Path(command[0]).name.lower().startswith("gradlew") else None
    result = subprocess.run(command, cwd=workspace, env=env)
    if result.returncode != 0:
        print(f"  blocker: {label} exited {result.returncode}", file=sys.stderr)
    return result.returncode


def _osv_vuln_ids(result: object) -> list[str]:
    if not isinstance(result, dict):
        return []
    vulns = result.get("vulns")
    if not isinstance(vulns, list):
        return []
    ids: list[str] = []
    for vuln in vulns:
        if isinstance(vuln, dict):
            vuln_id = str(vuln.get("id") or "")
            if vuln_id:
                ids.append(vuln_id)
    return ids


def _repo_python_sources() -> list[Path]:
    skip = {".git", ".gradle", "build", "node_modules", ".venv", "venv", "icons_raw"}
    sources: list[Path] = []
    for path in REPO_ROOT.rglob("*.py"):
        if skip.intersection(path.relative_to(REPO_ROOT).parts):
            continue
        sources.append(path)
    return sources


def _split_unreachable_advisories(
    dep_id: str,
    advisory_ids: list[str],
    sources: list[Path] | None = None,
) -> tuple[list[str], list[dict[str, str]]]:
    known = UNREACHABLE_ADVISORIES.get(dep_id, {})
    if not known or not advisory_ids:
        return list(advisory_ids), []
    texts: list[tuple[Path, str]] | None = None
    reachable: list[str] = []
    unreachable: list[dict[str, str]] = []
    for advisory_id in advisory_ids:
        entry = known.get(advisory_id)
        if entry is None:
            reachable.append(advisory_id)
            continue
        if texts is None:
            texts = [
                (path, path.read_text(encoding="utf-8", errors="replace"))
                for path in (_repo_python_sources() if sources is None else sources)
            ]
        pattern = re.compile(entry["uses"], re.MULTILINE)
        users = [path for path, text in texts if pattern.search(text)]
        if users:
            reachable.append(advisory_id)
            continue
        unreachable.append({"id": advisory_id, "reason": entry["reason"]})
    return reachable, unreachable


def _osv_query(deps: list[dict[str, str]], timeout: float) -> tuple[dict[str, list[str]], str]:
    query_deps = [dep for dep in deps if dep.get("advisory_version")]
    if not query_deps:
        return {}, "no dependency versions available for OSV query"
    payload = {
        "queries": [
            {
                "package": {
                    "ecosystem": dep["ecosystem"],
                    "name": dep["package"],
                },
                "version": dep["advisory_version"],
            }
            for dep in query_deps
        ]
    }
    request = urllib.request.Request(
        OSV_QUERYBATCH_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "User-Agent": "iOSIconPack-dependency-audit",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace").strip()
        return {}, f"OSV HTTP {exc.code}: {detail}"
    except urllib.error.URLError as exc:
        return {}, f"OSV unavailable: {exc.reason}"
    except (TimeoutError, json.JSONDecodeError) as exc:
        return {}, f"OSV query failed: {exc}"

    results = data.get("results") if isinstance(data, dict) else None
    if not isinstance(results, list):
        return {}, "OSV response did not include results"
    advisories: dict[str, list[str]] = {}
    for dep, result in zip(query_deps, results):
        advisories[dep["id"]] = _osv_vuln_ids(result)
    return advisories, ""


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


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def cmd_add(args: argparse.Namespace) -> int:
    drawable: str = args.drawable.removesuffix(".png").removesuffix(ICON_SUFFIX)
    components: list[str] = args.component

    if not _drawable_exists(drawable):
        print(
            f"error: no drawable file found for '{drawable}'.\n"
            f"  Place the lossless WebP icon at:\n"
            f"    {DRAWABLE_HDPI / (drawable + ICON_SUFFIX)}\n"
            f"  or a vector drawable at:\n"
            f"    {DRAWABLE_VEC / (drawable + '.xml')}",
            file=sys.stderr,
        )
        return 1

    af = _read(APPFILTER_RES)
    dw = _read(DRAWABLE_XML_RES)
    am = _am_load()

    added = 0
    for comp in components:
        norm = _norm_component(comp)
        if _af_has_component(af, comp):
            print(f"  skip (already in appfilter): {norm}")
            continue
        af = _af_insert(af, drawable, comp)
        _, act = _parse_component(comp)
        if not _am_has(am, act):
            am = _am_insert(am, act, drawable)
        added += 1
        print(f"  + appfilter/appmap: {norm} -> {drawable}")

    # Appfilter-only icons exist on disk and in mappings, never in drawable.xml.
    if not drawable.startswith(APPFILTER_ONLY_PREFIXES):
        if not _dw_has(dw, drawable):
            dw = _dw_insert(dw, drawable)
            cat = _category_title(drawable) or "unknown era"
            print(f"  + drawable.xml [{cat}]: {drawable}")
        else:
            print(f"  = drawable.xml: {drawable} already listed")
    else:
        print(f"  = drawable.xml: skipped appfilter-only drawable {drawable}")

    _write_appfilter(af)
    _write_pair(DRAWABLE_XML_RES, DRAWABLE_XML_ASSET, dw)
    _sync_icon_pack_xml(dw)
    _write(APPMAP_XML, am)
    print(f"  wrote {APPMAP_XML.relative_to(REPO_ROOT)}")
    print(f"\nDone: {added} component(s) added for '{drawable}'.")
    return 0


def cmd_link(args: argparse.Namespace) -> int:
    drawable: str = args.drawable.removesuffix(".png").removesuffix(ICON_SUFFIX)
    components: list[str] = args.component

    af = _read(APPFILTER_RES)
    am = _am_load()

    added = 0
    for comp in components:
        norm = _norm_component(comp)
        if _af_has_component(af, comp):
            print(f"  skip (already in appfilter): {norm}")
            continue
        af = _af_insert(af, drawable, comp)
        _, act = _parse_component(comp)
        if not _am_has(am, act):
            am = _am_insert(am, act, drawable)
        added += 1
        print(f"  + {norm} -> {drawable}")

    _write_appfilter(af)
    _write(APPMAP_XML, am)
    print(f"  wrote {APPMAP_XML.relative_to(REPO_ROOT)}")
    print(f"\nDone: {added} component(s) linked to '{drawable}'.")
    return 0


def cmd_remove(args: argparse.Namespace) -> int:
    components: list[str] = args.component or []
    drawable: str | None = getattr(args, "drawable", None)
    prune: bool = args.prune

    if not components and not drawable:
        print("error: supply at least one --component or --drawable.", file=sys.stderr)
        return 1

    af = _read(APPFILTER_RES)
    dw = _read(DRAWABLE_XML_RES)
    am = _am_load()
    removed = 0

    # Collect activities being removed so we can check if they're still
    # referenced by other appfilter entries after all removals are done.
    removed_activities: set[str] = set()

    # Remove explicit components.
    for comp in components:
        norm = _norm_component(comp)
        af, found = _af_remove_component(af, comp)
        if found:
            _, act = _parse_component(comp)
            removed_activities.add(act)
            removed += 1
            print(f"  - {norm}")
        else:
            print(f"  skip (not found): {norm}")

    # Remove all components for a specific drawable.
    if drawable:
        for comp in _af_components_for_drawable(af, drawable):
            af, found = _af_remove_component(af, comp)
            if found:
                _, act = _parse_component(comp)
                removed_activities.add(act)
                removed += 1
                print(f"  - {comp}")

    # Only remove appmap entries for activities no longer referenced in appfilter.
    for act in removed_activities:
        if f'class="{act}"' not in af:
            am, _ = _am_remove(am, act)

    if drawable and prune:
        # Only remove from drawable.xml if no more appfilter entries reference it.
        remaining = _af_components_for_drawable(af, drawable)
        if remaining:
            print(
                f"  skip prune: {drawable} still has {len(remaining)} "
                "component(s) in appfilter"
            )
        else:
            dw, pruned = _dw_remove(dw, drawable)
            if pruned:
                print(f"  - drawable.xml: {drawable}")
            else:
                print(f"  skip prune: {drawable} not found in drawable.xml")

    _write_appfilter(af)
    _write_pair(DRAWABLE_XML_RES, DRAWABLE_XML_ASSET, dw)
    _write(APPMAP_XML, am)
    print(f"  wrote {APPMAP_XML.relative_to(REPO_ROOT)}")
    print(f"\nDone: {removed} component(s) removed.")
    return 0


def cmd_sync(args: argparse.Namespace) -> int:  # noqa: ARG001
    pairs = [
        (APPFILTER_RES, APPFILTER_ASSET),
        (DRAWABLE_XML_RES, DRAWABLE_XML_ASSET),
    ]
    for res, asset in pairs:
        if not res.exists():
            print(f"  missing: {res.relative_to(REPO_ROOT)}", file=sys.stderr)
            continue
        shutil.copy2(res, asset)
        print(f"  synced: {asset.relative_to(REPO_ROOT)}")
    print("\nSync complete.")
    return 0


def cmd_launcher_compat_check(args: argparse.Namespace) -> int:  # noqa: ARG001
    errors: list[str] = []
    filters = _manifest_filters(errors)
    core_missing = _launcher_core_resources_present()
    if core_missing:
        errors.extend(f"launcher core resource missing: {item}" for item in core_missing)
    errors.extend(_home_apply_card_errors())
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


def cmd_check(args: argparse.Namespace) -> int:  # noqa: ARG001
    rc = 0
    for script in ("validate_appfilter.py", "validate_drawables.py"):
        validator = REPO_ROOT / "scripts" / script
        if not validator.exists():
            print(f"warning: validator not found: {script}", file=sys.stderr)
            continue
        result = subprocess.run([sys.executable, str(validator)])
        if result.returncode != 0:
            rc = result.returncode
    localization_rc = cmd_localization_check(
        argparse.Namespace(
            skip_pseudo_locale=False,
            pseudo_report=None,
            fail_on_warnings=False,
            warning_limit=20,
        )
    )
    if localization_rc != 0:
        rc = localization_rc
    gallery = REPO_ROOT / "scripts" / "gen_gallery.py"
    if gallery.exists():
        for flag in ("--check", "--a11y-check"):
            result = subprocess.run([sys.executable, str(gallery), flag])
            if result.returncode != 0:
                rc = result.returncode
    wallpapers = REPO_ROOT / "scripts" / "gen_wallpapers.py"
    if wallpapers.exists():
        result = subprocess.run([sys.executable, str(wallpapers), "--check"])
        if result.returncode != 0:
            rc = result.returncode
    for generator in ("gen_fallback_icons.py", "gen_appearances.py"):
        script = REPO_ROOT / "scripts" / generator
        if script.exists():
            result = subprocess.run([sys.executable, str(script), "--check"])
            if result.returncode != 0:
                rc = result.returncode
    preview_rc = cmd_preview_regression(
        argparse.Namespace(
            baseline=str(PREVIEW_REGRESSION_BASELINE),
            current_output=None,
            diff_limit=20,
            skip_tint_contrast=False,
            update_baseline=False,
        )
    )
    if preview_rc != 0:
        rc = preview_rc
    release_rc = cmd_release_check(args)
    if release_rc != 0:
        rc = release_rc
    launcher_rc = cmd_launcher_compat_check(args)
    if launcher_rc != 0:
        rc = launcher_rc
    return rc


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


def cmd_release_check(args: argparse.Namespace) -> int:  # noqa: ARG001
    errors, version_name, expected_tag = _release_metadata_errors()
    if errors:
        print("release metadata check: FAIL", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    print(f"release metadata check: OK ({version_name}, {expected_tag})")
    return 0


def cmd_release_channel_check(args: argparse.Namespace) -> int:
    status = _release_channel_status(args.repo)
    if args.write_status:
        status_path = _repo_relative_path(args.write_status)
        _write_release_channel_status(status, status_path)
        print(f"release channel status wrote {_display_path(status_path)}")

    errors = list(status.get("errors") or [])
    version_name = str(status.get("version_name") or "")
    expected_tag = str(status.get("expected_tag") or "")
    if errors:
        print("release channel check: FAIL", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    print(f"release channel check: OK ({args.repo}, {version_name}, {expected_tag})")
    return 0


def cmd_developer_verification_check(args: argparse.Namespace) -> int:
    errors: list[str] = []
    metadata = _current_app_metadata(errors)
    app_id = metadata["app_id"]
    version_name = metadata["version_name"]
    version_code = metadata["version_code"]
    apk = _repo_relative_path(args.apk) if args.apk else _default_release_apk(version_name)

    signer_errors: list[str] = []
    signer_sha = _apk_signer_sha256(apk, signer_errors) if apk.exists() else ""
    if not apk.exists():
        errors.append(f"release APK not found: {_display_path(apk)}")

    expected_sha = _normalize_sha256(os.environ.get("IOSICONS_RELEASE_CERT_SHA256"))
    if expected_sha and signer_sha and signer_sha != expected_sha:
        errors.append(f"release APK signer SHA-256 mismatch: {signer_sha} != {expected_sha}")

    missing_publish_env = [name for name in PUBLISH_SIGNING_ENV if not os.environ.get(name, "").strip()]
    operator_actions: list[str] = []
    if missing_publish_env:
        operator_actions.append(
            "Official signing/verification identity is not fully local: missing "
            + ", ".join(missing_publish_env)
        )
    if not expected_sha:
        operator_actions.append("Record the production signing certificate SHA-256 in IOSICONS_RELEASE_CERT_SHA256.")

    print("Android developer verification readiness")
    print(f"  package: {app_id or 'unknown'}")
    print(f"  version: {version_name or 'unknown'} ({version_code or 'unknown'})")
    print(f"  sdk: min {metadata['min_sdk'] or 'unknown'}, target {metadata['target_sdk'] or 'unknown'}")
    print(f"  APK: {_display_path(apk)}")
    print(f"  APK signer SHA-256: {signer_sha or 'unavailable'}")
    if expected_sha:
        print("  release certificate env: present")
    else:
        print("  release certificate env: missing")

    print("\nDetected install channels")
    _print_bullets(_published_channel_summary(app_id))

    print("\nAndroid verification timeline")
    print(
        "  - Initial enforcement: "
        f"{VERIFICATION_INITIAL_DATE} in {', '.join(VERIFICATION_INITIAL_COUNTRIES)}"
    )
    print(f"  - Global rollout target: {VERIFICATION_GLOBAL_ROLLOUT} and beyond")
    print("  - ADB installs remain available for development and test devices")

    print("\nStores in the initial Android verification rollout")
    _print_bullets(VERIFICATION_INITIAL_STORES)

    print("\nNext actions")
    _print_bullets(
        [
            "Create or use an Android Developer Console account for non-Play distribution.",
            f"Register package name {app_id or '<package>'} with the APK signed by the production key.",
            "For Google Play distribution, confirm Play Console verification and app registration status.",
            "For Samsung, Xiaomi, OPPO, vivo, Honor, or Transsion distribution, complete store account verification before the regional enforcement date.",
            "For GitHub Releases, Obtainium, and F-Droid users, prepare registration before the 2027 global rollout even though GitHub/Obtainium are not in the initial listed stores.",
        ]
    )

    print("\nSources")
    _print_bullets([ANDROID_VERIFICATION_GUIDE, ANDROID_VERIFICATION_FAQ])

    if operator_actions:
        print("\nOperator actions required")
        _print_bullets(operator_actions)

    if signer_errors:
        errors.extend(signer_errors)

    if errors:
        print("\ndeveloper verification check: FAIL", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    if args.strict and operator_actions:
        print("\ndeveloper verification check: ACTION REQUIRED", file=sys.stderr)
        for action in operator_actions:
            print(f"  - {action}", file=sys.stderr)
        return 1

    status = "ACTION REQUIRED" if operator_actions else "OK"
    print(f"\ndeveloper verification check: {status}")
    return 0


def cmd_request_audit(args: argparse.Namespace) -> int:
    errors: list[str] = []
    if args.input:
        try:
            raw_issues = _load_issues_from_file(_repo_relative_path(args.input))
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"request audit: cannot read input: {exc}", file=sys.stderr)
            return 1
        source = args.input
    else:
        raw_issues = _fetch_icon_request_issues(args.repo, errors)
        source = f"GitHub {args.repo} open icon-request issues"

    if errors:
        print("request audit: FAIL", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    appfilter = _read(APPFILTER_RES)
    by_component, by_package = _af_component_index(appfilter)
    requests = [
        _normalize_issue(issue)
        for issue in raw_issues
        if _is_icon_request(issue) or args.input
    ]

    groups: dict[str, list[dict[str, object]]] = {}
    for request in requests:
        key = str(request.get("component") or request.get("package") or request.get("title") or request.get("number"))
        groups.setdefault(key, []).append(request)

    already_covered: list[tuple[dict[str, object], str]] = []
    needs_component: list[dict[str, object]] = []
    ready: list[dict[str, object]] = []
    system_apps: list[dict[str, object]] = []
    malformed: list[dict[str, object]] = []

    for request in requests:
        package_name = str(request.get("package") or "")
        component = str(request.get("component") or "")
        if component and component in by_component:
            already_covered.append((request, f"{component} -> {by_component[component]}"))
        elif package_name and package_name in by_package:
            component_hit, drawable = by_package[package_name][0]
            already_covered.append((request, f"{component_hit} -> {drawable}"))
        elif component:
            ready.append(request)
        elif ANDROID_PACKAGE_RE.match(package_name):
            needs_component.append(request)
        elif request.get("source") == "system" and str(request.get("device") or "").strip():
            # No package yet, but brand and model say which stock app to look up.
            system_apps.append(request)
        else:
            malformed.append(request)

    duplicates = {
        key: values
        for key, values in groups.items()
        if key and len(values) > 1
    }

    def issue_label(issue: dict[str, object]) -> str:
        number = int(issue.get("number") or 0)
        app_name = str(issue.get("app_name") or issue.get("title") or "Unknown app")
        package_name = str(issue.get("package") or "no package")
        return f"#{number} {app_name} ({package_name})"

    print("icon request audit")
    print(f"  source: {source}")
    print(f"  requests: {len(requests)}")
    print(f"  already-covered: {len(already_covered)}")
    print(f"  duplicate groups: {len(duplicates)}")
    print(f"  needs ComponentInfo: {len(needs_component)}")
    print(f"  ready to map: {len(ready)}")
    print(f"  system apps by phone model: {len(system_apps)}")
    print(f"  malformed: {len(malformed)}")

    if already_covered:
        print("\nAlready covered")
        for request, evidence in already_covered:
            print(f"  - {issue_label(request)}: {evidence}")

    if duplicates:
        print("\nDuplicate request groups")
        for key, values in sorted(duplicates.items()):
            joined = ", ".join(f"#{int(item.get('number') or 0)}" for item in values)
            print(f"  - {key}: {joined}")

    if needs_component:
        print("\nNeeds ComponentInfo")
        for request in needs_component:
            print(f"  - {issue_label(request)}")

    if ready:
        print("\nReady to map")
        for request in ready:
            print(f"  - {issue_label(request)}: {request['component']}")

    if system_apps:
        print("\nSystem apps by phone model")
        for request in system_apps:
            print(f"  - {issue_label(request)}: {request['device']}")

    if malformed:
        print("\nMalformed request forms")
        for request in malformed:
            print(f"  - {issue_label(request)}")

    return 0


def cmd_package_inventory_import(args: argparse.Namespace) -> int:
    input_path = _repo_relative_path(args.input)
    try:
        records, source_format = _inventory_load(input_path)
    except OSError as exc:
        print(f"package inventory import: cannot read input: {exc}", file=sys.stderr)
        return 1

    appfilter = _read(APPFILTER_RES)
    by_component, by_package = _af_component_index(appfilter)
    classified = _inventory_classify_records(records, by_component, by_package)
    if not args.include_covered:
        classified = [record for record in classified if record["status"] != "covered"]

    status_counts: dict[str, int] = {}
    for record in classified:
        status = str(record["status"])
        status_counts[status] = status_counts.get(status, 0) + 1

    payload = {
        "schema": 1,
        "source": str(input_path),
        "source_format": source_format,
        "network": False,
        "input_records": len(records),
        "emitted_records": len(classified),
        "status_counts": status_counts,
        "records": classified,
    }

    if args.json_output:
        output_path = _repo_relative_path(args.json_output)
        _write(output_path, json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
        print(f"package inventory import: wrote {_display_path(output_path)}")

    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True))
        return 0

    rows = classified[: max(1, int(args.limit))]
    print("package inventory import")
    print(f"  source: {_display_path(input_path)} ({source_format})")
    print("  network upload: disabled")
    print(f"  parsed records: {len(records)}")
    print(f"  emitted records: {len(classified)}")
    print(
        "  statuses: "
        + ", ".join(f"{status}={count}" for status, count in sorted(status_counts.items()))
        if status_counts
        else "  statuses: none"
    )

    if not rows:
        print("\nNo missing request records found.")
        return 0

    print("\nCandidate request records")
    for index, record in enumerate(rows, start=1):
        marker = " work-profile?" if record["work_profile_ambiguous"] else ""
        print(f"  {index:>2}. {record['app_name']} ({record['package']}) [{record['status']}]{marker}")
        if record["component_info"]:
            print(f"      component: {record['component_info']}")
        else:
            print("      component: needs ComponentInfo")
        if record["users"]:
            print("      users/profiles: " + ", ".join(str(user) for user in record["users"]))
        if record["candidate_appfilter_item"]:
            print(f"      appfilter: {record['candidate_appfilter_item']}")
        print(f"      issue fields: {record['request_record']}")
    if len(classified) > len(rows):
        print(f"  ... {len(classified) - len(rows)} more record(s); rerun with --limit {len(classified)} for all")
    return 0


def cmd_request_zip_import(args: argparse.Namespace) -> int:
    input_path = _repo_relative_path(args.input)
    try:
        sources = _request_zip_sources(input_path)
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        print(f"request zip import: cannot read input: {exc}", file=sys.stderr)
        return 1

    by_component, by_package = _af_component_index(_read(APPFILTER_RES))
    records = _request_zip_records(sources, by_component, by_package, _coverage_existing_drawables_by_base())
    status_counts: dict[str, int] = {}
    for record in records:
        status = str(record["status"])
        status_counts[status] = status_counts.get(status, 0) + 1

    payload = {
        "schema": 1,
        "source": str(input_path),
        "network": False,
        "request_files": [source for source, _, _ in sources],
        "requested_components": len(records),
        "status_counts": status_counts,
        "records": records,
    }
    if args.json_output:
        output_path = _repo_relative_path(args.json_output)
        _write(output_path, json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
        print(f"request zip import: wrote {_display_path(output_path)}")
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True))
        return 0

    print("request zip import")
    print(f"  source: {_display_path(input_path)} ({len(sources)} request file(s))")
    print("  network upload: disabled")
    print(f"  requested components: {len(records)}")
    for status in ("ready-to-map", "already-covered"):
        print(f"  {status}: {status_counts.get(status, 0)}")

    ready = [record for record in records if record["status"] == "ready-to-map"]
    covered = [record for record in records if record["status"] == "already-covered"]
    if ready:
        print("\nReady to map")
        for record in ready:
            extras = [f"{record['requests']} request(s)"]
            if record["icon_included"]:
                extras.append("icon included")
            print(f"  - {record['app_name']} ({record['package']}) [{', '.join(extras)}]")
            print(f"      appfilter: {record['candidate_appfilter_item']}")
            print(f"      why: {record['candidate_reason']}")
    if covered:
        print("\nAlready covered")
        for record in covered:
            print(f"  - {record['app_name']}: {record['covered_by']}")
    return 0


def cmd_coverage_gap(args: argparse.Namespace) -> int:
    errors: list[str] = []
    warnings: list[str] = []
    signals: list[dict[str, object]] = []

    if args.input:
        try:
            raw_issues = _load_issues_from_file(_repo_relative_path(args.input))
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"coverage gap: cannot read issue input: {exc}", file=sys.stderr)
            return 1
        issue_source = args.input
    elif args.no_requests:
        raw_issues = []
        issue_source = "disabled"
    else:
        raw_issues = _fetch_icon_request_issues(args.repo, errors)
        issue_source = f"GitHub {args.repo} open icon-request issues"

    if errors:
        print("coverage gap: FAIL", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    signals.extend(_coverage_issue_signals(raw_issues, include_all=bool(args.input)))

    source_specs: list[tuple[str, str]] = []
    if not args.no_public_sources:
        source_specs.extend((item["name"], item["url"]) for item in COVERAGE_GAP_PUBLIC_SOURCES)
    for spec in args.source:
        source_specs.append(_coverage_parse_source_spec(spec))

    loaded_sources: list[str] = []
    for name, locator in source_specs:
        try:
            content = _coverage_read_source(locator, args.timeout)
            parsed = _coverage_parse_appfilter_source(name, locator, content)
        except (OSError, urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError) as exc:
            message = f"{name}: {exc}"
            if args.strict_sources:
                print(f"coverage gap: source failed: {message}", file=sys.stderr)
                return 1
            warnings.append(message)
            continue
        signals.extend(parsed)
        loaded_sources.append(f"{name} ({len(parsed)} signal{'s' if len(parsed) != 1 else ''})")

    appfilter = _read(APPFILTER_RES)
    by_component, by_package = _af_component_index(appfilter)
    candidates, covered_count = _coverage_build_candidates(signals, by_component, by_package)
    missing = [candidate for candidate in candidates if not candidate.get("covered_by")]
    rows = candidates if args.include_covered else missing
    rows = rows[: max(1, args.top)]

    if args.json:
        payload = {
            "issue_source": issue_source,
            "loaded_sources": loaded_sources,
            "warnings": warnings,
            "local_covered_packages": len(by_package),
            "signals": len(signals),
            "candidate_count": len(candidates),
            "covered_candidate_count": covered_count,
            "missing_candidate_count": len(missing),
            "candidates": [
                {
                    "rank": index,
                    "score": int(candidate["score"]),
                    "package": candidate["package"],
                    "app_names": sorted(candidate["titles"]),  # type: ignore[arg-type]
                    "component_guess": _coverage_component_guess(candidate),
                    "existing_drawable": candidate.get("existing_drawable") or None,
                    "covered_by": candidate.get("covered_by") or None,
                    "signals": _coverage_signal_summary(candidate),
                    "request_urls": candidate["request_urls"],
                }
                for index, candidate in enumerate(rows, start=1)
            ],
        }
        print(json.dumps(payload, indent=2, sort_keys=True))
        return 0

    print("coverage gap score")
    print(f"  issue source: {issue_source}")
    print(f"  public sources loaded: {len(loaded_sources)} of {len(source_specs)}")
    for source in loaded_sources:
        print(f"    - {source}")
    print(f"  local packages covered: {len(by_package)}")
    print(f"  raw signals: {len(signals)}")
    print(f"  candidates: {len(candidates)} total, {len(missing)} missing, {covered_count} already covered")
    if warnings:
        print("  source warnings:")
        for warning in warnings:
            print(f"    - {warning}")

    if not rows:
        print("\nNo coverage gaps found from the selected sources.")
        return 0

    heading = "Top packages" if args.include_covered else "Top missing packages"
    print(f"\n{heading}")
    for index, candidate in enumerate(rows, start=1):
        titles = sorted(candidate["titles"])  # type: ignore[arg-type]
        title = titles[0] if titles else str(candidate["package"]).split(".")[-1]
        existing = str(candidate.get("existing_drawable") or "none")
        covered = str(candidate.get("covered_by") or "")
        print(f"  {index:>2}. score {int(candidate['score']):>3}  {candidate['package']}")
        print(f"      app: {title}")
        print(f"      component: {_coverage_component_guess(candidate)}")
        print(f"      existing drawable: {existing}")
        if covered:
            print(f"      covered by: {covered}")
        print(f"      signals: {_coverage_signal_summary(candidate)}")

    return 0


def cmd_maven_provenance_check(args: argparse.Namespace) -> int:
    strict_fdroid = bool(getattr(args, "strict_fdroid", False))
    declared_repos, errors = _declared_maven_repositories()
    if not declared_repos:
        errors.append("no documented Maven repositories found in build.gradle")

    print("maven provenance check")
    if strict_fdroid:
        print("  strict F-Droid mode: enabled")
    print("  declared repositories:")
    for repo in declared_repos:
        print(f"    - {repo['name']} ({repo['url']})")
        print(f"      reason: {repo['reason']}")

    if errors:
        print("\nmaven provenance check: FAIL", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    rc, stdout, stderr = _gradle_dependency_report()
    if rc != 0:
        print("\nmaven provenance check: Gradle dependency report failed", file=sys.stderr)
        if stderr.strip():
            print(stderr.strip(), file=sys.stderr)
        if stdout.strip():
            print(stdout.strip(), file=sys.stderr)
        return rc

    artifacts = _parse_gradle_artifacts(stdout)
    if not artifacts:
        print("\nmaven provenance check: FAIL", file=sys.stderr)
        print("  - no artifacts parsed from Gradle dependency report", file=sys.stderr)
        return 1

    resolved: list[dict[str, str]] = []
    sorted_artifacts = sorted(artifacts)
    workers = max(1, args.jobs)
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {
            executor.submit(_resolve_maven_artifact, artifact, declared_repos, args.timeout): artifact
            for artifact in sorted_artifacts
        }
        for future in concurrent.futures.as_completed(futures):
            metadata = future.result()
            scopes = sorted(artifacts[futures[future]])
            metadata["scopes"] = ",".join(scopes)
            resolved.append(metadata)

    resolved.sort(key=lambda item: item["coordinate"])

    repo_counts: dict[str, int] = {}
    for item in resolved:
        repo_counts[item["repository"]] = repo_counts.get(item["repository"], 0) + 1

    print(f"  resolved artifacts: {len(resolved)}")
    print("  repository usage:")
    for repo_id, count in sorted(repo_counts.items()):
        print(f"    - {repo_id}: {count}")

    jitpack_used = any(item["repository"] == "jitpack" for item in resolved)
    jitpack_declared = any(repo["id"] == "jitpack" for repo in declared_repos)
    if jitpack_used:
        print("  JitPack rationale: Blueprint 2.6.0 transitives require JitPack-hosted artifacts.")

    print("\nArtifacts")
    for item in resolved:
        print(
            f"  - {item['coordinate']} [{item['scopes']}] "
            f"repo={item['repository']} license={item['license']} source={item['source']}"
        )

    metadata_gaps = [
        item
        for item in resolved
        if item["repository"] != "unresolved"
        and (item["license"] == "missing" or item["source"] == "missing")
    ]
    missing_metadata = [item["coordinate"] for item in metadata_gaps]
    unresolved = [
        f"{item['coordinate']} ({item['status']})"
        for item in resolved
        if item["repository"] == "unresolved"
    ]
    jitpack_items = [item for item in resolved if item["repository"] == "jitpack"]
    allowed_metadata_gaps: list[tuple[dict[str, str], str]] = []
    unallowlisted_metadata_gaps: list[dict[str, str]] = []
    allowed_jitpack: list[tuple[dict[str, str], str]] = []
    unreviewed_jitpack: list[dict[str, str]] = []

    errors = []
    if unresolved:
        errors.append(f"{len(unresolved)} artifact POM(s) could not be resolved from declared repositories")
    if jitpack_declared and not jitpack_used:
        errors.append("JitPack is declared but no resolved artifact required it; remove the repository or update the documented rationale")

    if strict_fdroid:
        metadata = _current_app_metadata(errors)
        fdroid_text = _read(FDROID_METADATA) if FDROID_METADATA.exists() else ""
        strict_fields = {
            "RepoType": r"^RepoType:\s*(\S+)",
            "Repo": r"^Repo:\s*(\S+)",
            "AutoUpdateMode": r"^AutoUpdateMode:\s*(.+)$",
            "UpdateCheckMode": r"^UpdateCheckMode:\s*(.+)$",
            "CurrentVersion": r"^CurrentVersion:\s*'?([^'\r\n]+)'?",
            "CurrentversionCode": r"^CurrentversionCode:\s*(\d+)",
        }
        fdroid_values: dict[str, str] = {}
        for label, pattern in strict_fields.items():
            match = re.search(pattern, fdroid_text, re.MULTILINE)
            if match:
                fdroid_values[label] = match.group(1).strip()
            else:
                errors.append(f"F-Droid metadata: missing {label}")

        expected_fdroid = {
            "RepoType": "git",
            "Repo": "https://github.com/SysAdminDoc/iOSIconPack",
            "AutoUpdateMode": "Version v%v",
            "UpdateCheckMode": "Tags",
            "CurrentVersion": metadata["version_name"],
            "CurrentversionCode": metadata["version_code"],
        }
        for label, expected in expected_fdroid.items():
            actual = fdroid_values.get(label, "")
            if actual and expected and actual != expected:
                errors.append(f"F-Droid metadata {label}: {actual} != {expected}")

        for item in metadata_gaps:
            coordinate = item["coordinate"]
            scopes = set(item.get("scopes", "").split(","))
            reason = FDROID_MISSING_METADATA_ALLOWLIST.get(coordinate, "")
            if reason and (
                scopes == {"buildscriptClasspath"}
                or coordinate in FDROID_RUNTIME_MISSING_METADATA_ALLOWLIST
            ):
                allowed_metadata_gaps.append((item, reason))
            else:
                unallowlisted_metadata_gaps.append(item)

        for item in jitpack_items:
            coordinate = item["coordinate"]
            reason = FDROID_JITPACK_EXCEPTIONS.get(coordinate, "")
            if reason:
                allowed_jitpack.append((item, reason))
            else:
                unreviewed_jitpack.append(item)

        if unallowlisted_metadata_gaps:
            errors.append(f"{len(unallowlisted_metadata_gaps)} unallowlisted artifact(s) have missing license/source metadata")
        if unreviewed_jitpack:
            errors.append(f"{len(unreviewed_jitpack)} JitPack artifact(s) are not in the reviewed Blueprint exception list")

        print("\nStrict F-Droid metadata")
        for label in strict_fields:
            print(f"  - {label}: {fdroid_values.get(label, 'missing')}")

        print("\nStrict F-Droid JitPack exceptions")
        if allowed_jitpack:
            for item, reason in allowed_jitpack:
                print(f"  - {item['coordinate']} [{item['scopes']}]: {reason}")
        else:
            print("  - none")

        print("\nStrict F-Droid missing-metadata allowlist")
        if allowed_metadata_gaps:
            for item, reason in allowed_metadata_gaps[: args.warning_limit]:
                print(f"  - {item['coordinate']} [{item['scopes']}]: {reason}")
            if len(allowed_metadata_gaps) > args.warning_limit:
                print(f"  - ... {len(allowed_metadata_gaps) - args.warning_limit} more")
        else:
            print("  - none")

        if unallowlisted_metadata_gaps:
            print("\nUnallowlisted missing metadata")
            for item in unallowlisted_metadata_gaps[: args.warning_limit]:
                print(
                    f"  - {item['coordinate']} [{item['scopes']}] "
                    f"repo={item['repository']} license={item['license']} source={item['source']}"
                )
            if len(unallowlisted_metadata_gaps) > args.warning_limit:
                print(f"  - ... {len(unallowlisted_metadata_gaps) - args.warning_limit} more")

        if unreviewed_jitpack:
            print("\nUnreviewed JitPack artifacts")
            for item in unreviewed_jitpack[: args.warning_limit]:
                print(f"  - {item['coordinate']} [{item['scopes']}]")
            if len(unreviewed_jitpack) > args.warning_limit:
                print(f"  - ... {len(unreviewed_jitpack) - args.warning_limit} more")

    if missing_metadata:
        print("\nMetadata warnings")
        for coordinate in missing_metadata[: args.warning_limit]:
            print(f"  - {coordinate}: missing license or source URL in POM")
        if len(missing_metadata) > args.warning_limit:
            print(f"  - ... {len(missing_metadata) - args.warning_limit} more")

    if unresolved:
        print("\nUnresolved artifacts")
        for item in unresolved[: args.warning_limit]:
            print(f"  - {item}")
        if len(unresolved) > args.warning_limit:
            print(f"  - ... {len(unresolved) - args.warning_limit} more")

    if errors:
        print("\nmaven provenance check: FAIL", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    print("\nmaven provenance check: OK")
    return 0


def cmd_dependency_audit(args: argparse.Namespace) -> int:
    deps, errors = _dependency_specs()
    metadata_errors: list[str] = []
    records: list[dict[str, object]] = []

    for dep in deps:
        latest, source, error = _dependency_latest(dep, args.timeout)
        if error:
            metadata_errors.append(f"{dep['name']}: {error}")
        current = dep.get("current", "")
        status = "unknown"
        if latest and current:
            status = "current" if latest == current else "update available"
        records.append(
            {
                **dep,
                "latest": latest,
                "latest_source": source,
                "status": status,
                "advisories": [],
            }
        )

    advisory_error = ""
    if args.skip_osv:
        advisory_error = "OSV advisory query skipped by --skip-osv"
    else:
        advisories, advisory_error = _osv_query(deps, args.timeout)
        for record in records:
            reachable, unreachable = _split_unreachable_advisories(
                str(record["id"]),
                advisories.get(str(record["id"]), []),
            )
            record["advisories"] = reachable
            record["unreachable_advisories"] = unreachable

    vulnerable = [
        record for record in records
        if record.get("advisories")
    ]

    if args.json:
        payload = {
            "dependencies": records,
            "metadata_errors": errors + metadata_errors,
            "advisory_error": advisory_error,
            "vulnerable": [
                {
                    "id": record["id"],
                    "package": record["package"],
                    "version": record["advisory_version"],
                    "advisories": record["advisories"],
                }
                for record in vulnerable
            ],
        }
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        print("dependency advisory audit")
        print(f"  metadata timeout: {args.timeout:.1f}s")
        print(f"  OSV: {'skipped' if args.skip_osv else OSV_QUERYBATCH_URL}")
        print("\nDependencies")
        for record in records:
            current = str(record.get("current") or "missing")
            latest = str(record.get("latest") or "unavailable")
            status = str(record.get("status") or "unknown")
            requirement = str(record.get("requirement") or "")
            installed = str(record.get("installed") or "")
            details = []
            if requirement:
                details.append(f"requirement {requirement}")
            if installed:
                details.append(f"installed {installed}")
            detail_text = f" ({'; '.join(details)})" if details else ""
            print(
                f"  - {record['name']}: current {current}, latest stable {latest}, "
                f"{status}{detail_text}"
            )
            print(f"    package: {record['ecosystem']} {record['package']} [{record['scope']}]")
            if record.get("latest_source"):
                print(f"    latest source: {record['latest_source']}")
            advisory_ids = record.get("advisories") or []
            if advisory_ids:
                print(f"    advisories: {', '.join(str(item) for item in advisory_ids)}")
            elif not args.skip_osv:
                print("    advisories: none")
            for item in record.get("unreachable_advisories") or []:
                print(f"    unreachable: {item['id']} ({item['reason']})")

        if errors or metadata_errors:
            print("\nMetadata errors")
            for error in errors + metadata_errors:
                print(f"  - {error}")
        if advisory_error:
            print("\nAdvisory check")
            print(f"  - {advisory_error}")
        if vulnerable:
            print("\nKnown vulnerable dependencies")
            for record in vulnerable:
                print(
                    f"  - {record['package']} {record['advisory_version']}: "
                    + ", ".join(str(item) for item in record["advisories"])
                )

    if errors or metadata_errors:
        return 1
    if advisory_error and not args.skip_osv:
        return 1
    if vulnerable:
        return 1
    if not args.json:
        print("\ndependency advisory audit: OK")
    return 0


def cmd_toolchain_upgrade_rehearsal(args: argparse.Namespace) -> int:
    records, errors = _toolchain_update_records(float(args.timeout))
    updates = _toolchain_planned_updates(records)
    only = {item.strip() for value in (args.only or []) for item in value.split(",") if item.strip()}
    if only:
        unknown = sorted(only - {str(record["id"]) for record in records})
        if unknown:
            print(f"toolchain upgrade rehearsal: unknown --only id(s): {', '.join(unknown)}", file=sys.stderr)
            return 2
        updates = [record for record in updates if str(record["id"]) in only]

    if args.json:
        payload = {
            "execute": bool(args.execute),
            "dependencies": records,
            "metadata_errors": errors,
            "planned_updates": updates,
        }
        print(json.dumps(payload, indent=2, sort_keys=True))
        return 1 if errors else 0

    print("toolchain upgrade rehearsal")
    print(f"  metadata timeout: {float(args.timeout):.1f}s")
    print(f"  mode: {'execute in temporary worktree' if args.execute else 'dry-run'}")
    print("\nCore toolchain")
    for record in records:
        current = str(record.get("current") or "missing")
        latest = str(record.get("latest") or "unavailable")
        status = str(record.get("status") or "unknown")
        print(f"  - {record['name']}: {current} -> {latest} ({status})")
        if record.get("latest_source"):
            print(f"    source: {record['latest_source']}")
        print(f"    target: {record.get('target_file')}")

    if errors:
        print("\nMetadata blockers", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    if not updates:
        print("\nNo stable updates available; rehearsal complete.")
        return 0

    print("\nPlanned temporary updates")
    for record in updates:
        print(f"  - {record['name']}: {record['current']} -> {record['latest']}")

    if not args.execute:
        print("\nDry run only; no files were modified. Add --execute to test in a temporary worktree.")
        return 0

    parent = Path(tempfile.mkdtemp(prefix="iosicons-toolchain-rehearsal-"))
    workspace = parent / "repo"
    keep_workspace = bool(args.keep_workspace)
    rc = 0
    try:
        add_rc, add_stdout, add_stderr = _toolchain_worktree_add(workspace)
        if add_rc != 0:
            print("\nworktree blocker", file=sys.stderr)
            detail = (add_stderr or add_stdout).strip()
            print(f"  - {detail or 'git worktree add failed'}", file=sys.stderr)
            return add_rc or 1

        apply_errors = _toolchain_apply_updates(workspace, updates)
        if apply_errors:
            print("\napply blockers", file=sys.stderr)
            for error in apply_errors:
                print(f"  - {error}", file=sys.stderr)
            return 1

        print(f"\nTemporary workspace: {workspace}")
        if not args.skip_check:
            check_rc = _toolchain_run_step(
                "repository check after temporary upgrades",
                [sys.executable, "scripts/icontool.py", "check"],
                workspace,
            )
            if check_rc != 0:
                rc = check_rc

        if not args.skip_gradle:
            gradle = "gradlew.bat" if os.name == "nt" else "./gradlew"
            gradle_tasks = list(args.gradle_task or ["test", "lintRelease", "assembleRelease"])
            gradle_rc = _toolchain_run_step(
                "Gradle build/lint after temporary upgrades",
                _toolchain_gradle_command(workspace, workspace / gradle, gradle_tasks),
                workspace,
            )
            if gradle_rc != 0 and rc == 0:
                rc = gradle_rc

        if rc == 0:
            print("\ntoolchain upgrade rehearsal: OK")
        else:
            print("\ntoolchain upgrade rehearsal: blockers found", file=sys.stderr)
        return rc
    finally:
        if keep_workspace:
            print(f"\nKept temporary workspace: {workspace}")
        else:
            _toolchain_worktree_remove(workspace)
            shutil.rmtree(parent, ignore_errors=True)


def cmd_publish_check(args: argparse.Namespace) -> int:
    metadata_errors, version_name, expected_tag = _release_metadata_errors()
    apk = _repo_relative_path(args.apk) if args.apk else _default_release_apk(version_name)
    errors = metadata_errors + _publish_signing_errors(apk)

    if errors:
        print("publish release check: FAIL", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    print(f"publish release check: OK ({version_name}, {expected_tag}, {_display_path(apk)})")
    return 0


PREFLIGHT_DEFAULT_TASKS = ("test", "lintRelease", "assembleRelease")
# HomeCardsTest taps the home cards on a connected emulator or device. A browser picker
# shipped in v1.2.1 to v1.2.6 because no gate went through a real tap.
PREFLIGHT_DEVICE_TASK = "connectedDebugAndroidTest"


def _preflight_release_apk(version_name: str) -> Path:
    """The release APK preflight sizes. Without a keystore, as in a fresh clone, AGP
    names it -release-unsigned.apk; when both names exist the newer one is this build's."""
    signed = _default_release_apk(version_name)
    unsigned = signed.with_name(signed.name.replace("-release.apk", "-release-unsigned.apk"))
    built = [path for path in (signed, unsigned) if path.exists()]
    return max(built, key=lambda path: path.stat().st_mtime) if built else signed


def _preflight_gradle_tasks(args: argparse.Namespace) -> list[str]:
    tasks = list(args.gradle_task or PREFLIGHT_DEFAULT_TASKS)
    if getattr(args, "device", False) and PREFLIGHT_DEVICE_TASK not in tasks:
        tasks.append(PREFLIGHT_DEVICE_TASK)
    return tasks


def cmd_preflight(args: argparse.Namespace) -> int:
    print("preflight: repository validators")
    check_rc = cmd_check(args)
    if check_rc != 0:
        return check_rc

    gradle = _gradle_wrapper()
    if not gradle.exists():
        print(f"preflight: Gradle wrapper missing: {_display_path(gradle)}", file=sys.stderr)
        return 1

    tasks = _preflight_gradle_tasks(args)
    command = [str(gradle), *tasks, "--no-daemon"]
    print("\npreflight: " + " ".join([gradle.name, *tasks, "--no-daemon"]))
    result = subprocess.run(command, cwd=REPO_ROOT, env=_gradle_env())
    if result.returncode != 0:
        return result.returncode

    metadata_errors, version_name, _ = _release_metadata_errors()
    if metadata_errors:
        print("preflight: release metadata changed during build", file=sys.stderr)
        for error in metadata_errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    apk = _repo_relative_path(args.apk) if args.apk else _preflight_release_apk(version_name)
    if not apk.exists():
        print(f"preflight: release APK not found: {_display_path(apk)}", file=sys.stderr)
        return 1

    size = apk.stat().st_size
    limit = int(args.max_apk_mb * 1024 * 1024)
    print(f"\npreflight: release APK size {_format_bytes(size)}")
    print(f"preflight: size budget {args.max_apk_mb:.2f} MiB")
    if size > limit:
        print(f"preflight: FAIL size budget exceeded by {_format_bytes(size - limit)}", file=sys.stderr)
        return 1

    print("preflight: OK")
    return 0


def cmd_rebuild(args: argparse.Namespace) -> int:
    """Sync drawable.xml with files on disk.

    Scans drawable-xxxhdpi/ for PNG files and drawable/ for vector XMLs,
    then adds any that are missing from drawable.xml to the correct era
    category section.  tp_* and ph_* icons are always excluded (they live only in
    appfilter.xml by design).

    With --prune, also removes drawable.xml entries whose file no longer
    exists on disk.
    """
    prune: bool = args.prune
    dry_run: bool = getattr(args, "dry_run", False)

    dw = _read(DRAWABLE_XML_RES)

    # Drawables currently listed in drawable.xml
    in_xml: set[str] = set(re.findall(r'<item\s+drawable="([^"]+)"', dw))

    # Drawables that exist on disk (PNGs + vector drawables, non-appfilter-only, non-launcher)
    on_disk: set[str] = set()
    for f in _preview_png_paths():
        name = f.stem
        if (
            not name.startswith(APPFILTER_ONLY_PREFIXES)
            and _era_prefix(name)
            and not _is_dynamic_variant(name)
        ):
            on_disk.add(name)
    for f in DRAWABLE_VEC.glob("*.xml"):
        name = f.stem
        skip_prefixes = ("ic_launcher", "ic_", TP_PREFIX, PLACEHOLDER_PREFIX, "background", "foreground")
        skip_suffixes = ("_mono", "_themed")
        if (
            not any(name.startswith(p) for p in skip_prefixes)
            and not name.endswith(skip_suffixes)
            and not _is_dynamic_variant(name)
            and (_era_prefix(name) or name.startswith(GLYPH_PREFIX))
        ):
            on_disk.add(name)

    missing: list[str] = sorted(on_disk - in_xml)
    stale: list[str] = sorted(in_xml - on_disk) if prune else []

    if not missing and not stale:
        print("drawable.xml is already in sync with disk. Nothing to do.")
        if not dry_run:
            _sync_icon_pack_xml(dw)
            _sync_appfilter_dynamic_entries()
            _sync_grayscale_icon_map()
        return 0

    if missing:
        print(f"Adding {len(missing)} missing drawable(s):")
    for drawable in missing:
        cat = _category_title(drawable) or "unknown era"
        if dry_run:
            print(f"  + [{cat}] {drawable}")
        else:
            if not _dw_has(dw, drawable):
                dw = _dw_insert(dw, drawable)
                print(f"  + [{cat}] {drawable}")

    if stale:
        print(f"\nRemoving {len(stale)} stale entry(ies):")
    for drawable in stale:
        if dry_run:
            print(f"  - [stale] {drawable}")
        else:
            dw, _ = _dw_remove(dw, drawable)
            print(f"  - [removed] {drawable}")

    if dry_run:
        counts = f"{len(missing)} to add"
        if prune:
            counts += f", {len(stale)} to remove"
        print(f"\nDry-run complete: {counts}. No files written.")
        return 0

    _write_pair(DRAWABLE_XML_RES, DRAWABLE_XML_ASSET, dw)
    _sync_icon_pack_xml(dw)
    _sync_appfilter_dynamic_entries()
    _sync_grayscale_icon_map()
    print(f"\nDone: {len(missing)} added, {len(stale)} removed.")
    return 0


def cmd_placeholder(args: argparse.Namespace) -> int:
    """Generate a deterministic ph_* placeholder and optional component mapping."""
    command = [
        sys.executable,
        str(REPO_ROOT / "scripts" / "gen_placeholders.py"),
        "--drawable",
        args.drawable,
        "--label",
        args.label,
    ]
    for component in args.component:
        command.extend(["--component", component])
    if args.color:
        command.extend(["--color", args.color])
    if args.output:
        command.extend(["--output", args.output])
    if args.force:
        command.append("--force")
    if args.dry_run:
        command.append("--dry-run")
    return subprocess.run(command, cwd=REPO_ROOT).returncode


def cmd_widget_export(args: argparse.Namespace) -> int:
    """Export widget-ready catalog assets for Kustom/KWGT and Rainmeter."""
    command = [
        sys.executable,
        str(REPO_ROOT / "scripts" / "export_widget_catalog.py"),
        "--output",
        args.output,
        "--format",
        args.format,
        "--rainmeter-preview-count",
        str(args.rainmeter_preview_count),
    ]
    if args.include_placeholders:
        command.append("--include-placeholders")
    if args.check:
        command.append("--check")
    return subprocess.run(command, cwd=REPO_ROOT).returncode


def cmd_wallpaper_generate(args: argparse.Namespace) -> int:
    """Generate or validate bundled wallpaper assets."""
    command = [sys.executable, str(REPO_ROOT / "scripts" / "gen_wallpapers.py")]
    if args.force:
        command.append("--force")
    if args.check:
        command.append("--check")
    return subprocess.run(command, cwd=REPO_ROOT).returncode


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


def cmd_stats(args: argparse.Namespace) -> int:  # noqa: ARG001
    """Print icon pack statistics: counts by era, top apps by mapping count."""
    # ── per-era icon counts from disk ─────────────────────────────────────────
    era_counts: dict[str, int] = {}
    for f in _preview_png_paths():
        prefix = _era_prefix(f.stem)
        if prefix and not _is_dynamic_variant(f.stem):
            era_counts[prefix] = era_counts.get(prefix, 0) + 1

    # ── unique component counts per drawable (from appfilter.xml) ────────────
    # Counted per unique component so a repeated row never inflates the
    # published totals (README, store listings and gallery use this number).
    by_component, by_package = _af_component_index(_read(APPFILTER_RES))
    mapping_counts: dict[str, int] = {}
    for name in by_component.values():
        mapping_counts[name] = mapping_counts.get(name, 0) + 1

    total_pngs     = sum(era_counts.values())
    total_mappings = len(by_component)

    # ── era name lookup ───────────────────────────────────────────────────────
    prefix_to_name: dict[str, str] = {
        "ios14_":    "iOS 14",
        "ios15_":    "iOS 15",
        "ios16_":    "iOS 16",
        "ios17_":    "iOS 17",
        "ios18_":    "iOS 18",
        "ios18dark_": "iOS 18 Dark",
        "ios18tint_": "iOS 18 Tinted",
        "ios26_lg_": "iOS 26 Liquid Glass",
        "ios26clear_": "iOS 26 Clear",
        "ios26tint_": "iOS 26 Tinted",
        "ios27_": "iOS 27",
        "tp_":       "Third Party",
    }

    print("=" * 42)
    print("iOS Icon Pack: Stats")
    print("=" * 42)
    print(f"{'Era':<24} {'Icons':>6}  {'Mappings':>8}")
    print("-" * 42)

    for prefix in ERA_PREFIXES:
        name        = prefix_to_name.get(prefix, prefix.rstrip("_"))
        icon_count  = era_counts.get(prefix, 0)
        map_count   = sum(v for k, v in mapping_counts.items() if k.startswith(prefix))
        print(f"  {name:<22} {icon_count:>6}  {map_count:>8}")

    print("-" * 42)
    print(f"  {'TOTAL':<22} {total_pngs:>6}  {total_mappings:>8}")
    print()
    print(f"Unique appfilter components: {total_mappings} across {len(by_package)} packages")
    print()

    # ── top N drawables by mapping count ─────────────────────────────────────
    top_n: int = getattr(args, "top", 10)
    top = sorted(mapping_counts.items(), key=lambda x: x[1], reverse=True)[:top_n]
    print(f"Top {top_n} drawables by appfilter mapping count:")
    for i, (name, count) in enumerate(top, 1):
        print(f"  {i:>2}. {name:<32} {count:>3} mapping{'s' if count != 1 else ''}")

    return 0

def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="icontool",
        description=__doc__.splitlines()[1].strip(),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="\n".join(__doc__.splitlines()[3:]),
    )
    sub = p.add_subparsers(dest="command", metavar="COMMAND", required=True)

    # --- add ---
    add_p = sub.add_parser(
        "add",
        help="Add a new icon (asset must already exist in drawable-xxxhdpi or drawable/)",
    )
    add_p.add_argument(
        "drawable",
        help="Drawable name without extension, e.g. ios18_safari or tp_spotify",
    )
    add_p.add_argument(
        "--component", "-c",
        action="append",
        required=True,
        metavar="PKG/ACTIVITY",
        help="ComponentInfo to map (repeatable). Accept 'pkg/act' or full ComponentInfo{} form.",
    )
    add_p.set_defaults(func=cmd_add)

    # --- link ---
    link_p = sub.add_parser(
        "link",
        help="Alias an existing drawable to additional component(s) without touching drawable.xml",
    )
    link_p.add_argument("drawable", help="Existing drawable name")
    link_p.add_argument(
        "--component", "-c",
        action="append",
        required=True,
        metavar="PKG/ACTIVITY",
        help="Additional ComponentInfo(s) to map (repeatable).",
    )
    link_p.set_defaults(func=cmd_link)

    # --- remove ---
    rm_p = sub.add_parser(
        "remove",
        help="Remove component mappings from appfilter.xml (and optionally drawable.xml)",
    )
    rm_p.add_argument(
        "--component", "-c",
        action="append",
        metavar="PKG/ACTIVITY",
        help="ComponentInfo to remove (repeatable).",
    )
    rm_p.add_argument(
        "--drawable", "-d",
        default=None,
        help="Remove ALL appfilter entries for this drawable name.",
    )
    rm_p.add_argument(
        "--prune",
        action="store_true",
        help="Also remove the drawable from drawable.xml (requires --drawable; "
             "skipped if other components still reference it).",
    )
    rm_p.set_defaults(func=cmd_remove)

    # --- rebuild ---
    rb_p = sub.add_parser(
        "rebuild",
        help="Sync drawable.xml with files on disk (add missing entries, optionally prune stale ones)",
    )
    rb_p.add_argument(
        "--prune",
        action="store_true",
        help="Also remove drawable.xml entries whose PNG/vector no longer exists on disk.",
    )
    rb_p.add_argument(
        "--dry-run", "-n",
        action="store_true",
        help="Preview changes without writing any files.",
    )
    rb_p.set_defaults(func=cmd_rebuild)

    # --- sync ---
    sync_p = sub.add_parser(
        "sync",
        help="Copy res/xml/ appfilter.xml and drawable.xml to assets/ (fixes drift)",
    )
    sync_p.set_defaults(func=cmd_sync)

    # --- check ---
    check_p = sub.add_parser(
        "check",
        help="Run drawable, appfilter, and release metadata validators",
    )
    check_p.set_defaults(func=cmd_check)

    # --- placeholder ---
    placeholder_p = sub.add_parser(
        "placeholder",
        help="Generate a deterministic ph_* letter-tile placeholder and optional mapping",
    )
    placeholder_p.add_argument(
        "--drawable",
        required=True,
        help="Drawable name; ph_ is added when omitted.",
    )
    placeholder_p.add_argument(
        "--label",
        required=True,
        help="App label used for placeholder initials and color.",
    )
    placeholder_p.add_argument(
        "--component", "-c",
        action="append",
        default=[],
        metavar="PKG/ACTIVITY",
        help="ComponentInfo to map through icontool add (repeatable).",
    )
    placeholder_p.add_argument(
        "--color",
        default=None,
        help="Optional #RRGGBB background base color.",
    )
    placeholder_p.add_argument(
        "--output",
        default=None,
        help="Write a preview PNG to this path instead of the app catalog.",
    )
    placeholder_p.add_argument(
        "--force",
        action="store_true",
        help="Overwrite an existing placeholder PNG.",
    )
    placeholder_p.add_argument(
        "--dry-run", "-n",
        action="store_true",
        help="Print planned output without writing files.",
    )
    placeholder_p.set_defaults(func=cmd_placeholder)

    # --- widget-export ---
    widget_export_p = sub.add_parser(
        "widget-export",
        help="Export KWGT/Kustom and Rainmeter-ready icon catalog assets",
    )
    widget_export_p.add_argument(
        "--output",
        default="build/widget-catalog/iOSIconPack-widget-catalog.zip",
        help="Output zip path (default: build/widget-catalog/iOSIconPack-widget-catalog.zip).",
    )
    widget_export_p.add_argument(
        "--format",
        choices=("all", "kwgt", "rainmeter"),
        default="all",
        help="Export layout to include (default: all).",
    )
    widget_export_p.add_argument(
        "--include-placeholders",
        action="store_true",
        help="Include ph_* placeholder PNGs when present.",
    )
    widget_export_p.add_argument(
        "--rainmeter-preview-count",
        type=int,
        default=32,
        help="Number of icons in the Rainmeter sample grid (default: 32).",
    )
    widget_export_p.add_argument(
        "--check",
        action="store_true",
        help="Validate an existing export zip instead of generating one.",
    )
    widget_export_p.set_defaults(func=cmd_widget_export)

    # --- wallpaper-generate ---
    wallpaper_p = sub.add_parser(
        "wallpaper-generate",
        help="Generate or check bundled original wallpaper assets",
    )
    wallpaper_p.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing generated wallpaper assets.",
    )
    wallpaper_p.add_argument(
        "--check",
        action="store_true",
        help="Validate generated wallpaper assets and JSON.",
    )
    wallpaper_p.set_defaults(func=cmd_wallpaper_generate)

    # --- style-prototypes ---
    style_p = sub.add_parser(
        "style-prototypes",
        help="Generate local sharp, line, and filled themed-icon style prototypes",
    )
    style_p.add_argument(
        "--output",
        default="build/style-prototypes",
        help="Output directory for generated prototypes (default: build/style-prototypes).",
    )
    style_p.add_argument(
        "--drawable",
        action="append",
        default=[],
        help="Limit generation to a drawable base name such as ios18_safari; repeatable.",
    )
    style_p.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Generate only the first N matching sources for quick review (default: all).",
    )
    style_p.add_argument(
        "--check",
        action="store_true",
        help="Validate prototype generation without writing output files.",
    )
    style_p.set_defaults(func=cmd_style_prototypes)

    # --- localization-check ---
    localization_p = sub.add_parser(
        "localization-check",
        help="Verify Crowdin config, Android resources, and pseudo-locale expansion",
    )
    localization_p.add_argument(
        "--skip-pseudo-locale",
        action="store_true",
        help="Run only the Crowdin/translatable-boundary validator.",
    )
    localization_p.add_argument(
        "--pseudo-report",
        default=None,
        help="Optional JSON report path for pseudo-locale diagnostics.",
    )
    localization_p.add_argument(
        "--fail-on-warnings",
        action="store_true",
        help="Treat pseudo-locale clipping-risk warnings as failures.",
    )
    localization_p.add_argument(
        "--warning-limit",
        type=int,
        default=20,
        help="Maximum pseudo-locale warnings/errors to print (default: 20).",
    )
    localization_p.set_defaults(func=cmd_localization_check)

    # --- pseudo-locale-check ---
    pseudo_p = sub.add_parser(
        "pseudo-locale-check",
        help="Generate temporary expanded/RTL pseudo-locales and report clipping risks",
    )
    pseudo_p.add_argument(
        "--report",
        default=None,
        help="Optional JSON report path, e.g. build/pseudo-locale-report.json.",
    )
    pseudo_p.add_argument(
        "--fail-on-warnings",
        action="store_true",
        help="Treat clipping-risk warnings as failures.",
    )
    pseudo_p.add_argument(
        "--warning-limit",
        type=int,
        default=20,
        help="Maximum warnings/errors to print (default: 20).",
    )
    pseudo_p.set_defaults(func=cmd_pseudo_locale_check)

    # --- launcher-compat-check ---
    launcher_p = sub.add_parser(
        "launcher-compat-check",
        help="Verify launcher intent filters and core icon-pack XML resources",
    )
    launcher_p.set_defaults(func=cmd_launcher_compat_check)

    # --- release-check ---
    release_p = sub.add_parser(
        "release-check",
        help="Verify versionName, README, F-Droid metadata, changelog, and git tag alignment",
    )
    release_p.set_defaults(func=cmd_release_check)

    # --- release-channel-check ---
    release_channel_p = sub.add_parser(
        "release-channel-check",
        help="Verify GitHub Releases latest tag, expected APK asset, and release tag drift",
    )
    release_channel_p.add_argument(
        "--repo",
        default=GITHUB_REPO,
        help=f"GitHub owner/repo to inspect (default: {GITHUB_REPO})",
    )
    release_channel_p.add_argument(
        "--write-status",
        default="",
        help=(
            "Write deterministic release-channel status JSON "
            f"(default path suggestion: {_display_path(RELEASE_CHANNEL_STATUS)})"
        ),
    )
    release_channel_p.set_defaults(func=cmd_release_channel_check)

    # --- preview-regression ---
    preview_p = sub.add_parser(
        "preview-regression",
        help="Diff icon renders and themed-icon tint contrast against local gates",
    )
    preview_p.add_argument(
        "--baseline",
        default=str(PREVIEW_REGRESSION_BASELINE.relative_to(REPO_ROOT)),
        help="Baseline JSON path (default: scripts/preview_regression_baseline.json)",
    )
    preview_p.add_argument(
        "--current-output",
        default=None,
        help="Optional path to write the current rendered-hash manifest.",
    )
    preview_p.add_argument(
        "--diff-limit",
        type=int,
        default=20,
        help="Maximum rows to print per diff section (default: 20).",
    )
    preview_p.add_argument(
        "--update-baseline",
        action="store_true",
        help="Overwrite the baseline with the current accepted renders.",
    )
    preview_p.add_argument(
        "--skip-tint-contrast",
        action="store_true",
        help="Skip Android themed-icon tint contrast/readability checks.",
    )
    preview_p.add_argument(
        "--min-era-delta",
        type=float,
        default=None,
        metavar="PCT",
        help="Fail when any era pair's mean per-pixel difference is under PCT percent "
        "(the per-pair report always prints).",
    )
    preview_p.set_defaults(func=cmd_preview_regression)

    # --- icon-quality-audit ---
    icon_quality_p = sub.add_parser(
        "icon-quality-audit",
        help="Rank shipped icons that need maintainer review before release",
    )
    icon_quality_p.add_argument(
        "--limit",
        type=int,
        default=25,
        help="Maximum findings to print (default: 25).",
    )
    icon_quality_p.add_argument(
        "--json-output",
        default=None,
        help="Optional path to write the full ranked queue as JSON.",
    )
    icon_quality_p.add_argument(
        "--fail-on",
        choices=("critical", "high", "medium", "low", "off"),
        default="critical",
        help="Lowest severity that should make the command fail (default: critical).",
    )
    icon_quality_p.add_argument(
        "--max-findings",
        type=int,
        default=None,
        help="Fail when total findings exceed this count.",
    )
    icon_quality_p.add_argument(
        "--source-min-px",
        type=int,
        default=ICON_QUALITY_SOURCE_MIN_PX,
        help=f"Minimum accepted raw source dimension in px (default: {ICON_QUALITY_SOURCE_MIN_PX}).",
    )
    icon_quality_p.add_argument(
        "--weak-contrast-ratio",
        type=float,
        default=ICON_QUALITY_WEAK_CONTRAST_RATIO,
        help=f"Internal luminance contrast review threshold (default: {ICON_QUALITY_WEAK_CONTRAST_RATIO}).",
    )
    icon_quality_p.add_argument(
        "--low-alpha-coverage",
        type=float,
        default=ICON_QUALITY_LOW_ALPHA_COVERAGE,
        help=f"Visible alpha coverage review threshold (default: {ICON_QUALITY_LOW_ALPHA_COVERAGE}).",
    )
    icon_quality_p.add_argument(
        "--corner-opaque-px",
        type=int,
        default=ICON_QUALITY_CORNER_OPAQUE_PX,
        help=f"Opaque pixels per corner before review (default: {ICON_QUALITY_CORNER_OPAQUE_PX}).",
    )
    icon_quality_p.add_argument(
        "--squircle-leak-ratio",
        type=float,
        default=ICON_QUALITY_SQUIRCLE_LEAK_RATIO,
        help=f"Visible pixels outside squircle mask before review (default: {ICON_QUALITY_SQUIRCLE_LEAK_RATIO}).",
    )
    icon_quality_p.set_defaults(func=cmd_icon_quality_audit)

    # --- docs-visual-smoke ---
    docs_visual_p = sub.add_parser(
        "docs-visual-smoke",
        help="Render docs pages across desktop/mobile and dark/light themes, then exercise controls",
    )
    docs_visual_p.add_argument(
        "--screenshot-dir",
        default=None,
        help="Optional directory for captured screenshots, e.g. build/docs-visual-smoke.",
    )
    docs_visual_p.set_defaults(func=cmd_docs_visual_smoke)

    # --- developer-verification-check ---
    developer_verification_p = sub.add_parser(
        "developer-verification-check",
        help="Report Android developer verification readiness for sideload/store distribution",
    )
    developer_verification_p.add_argument(
        "--apk",
        default=None,
        help="Release APK to inspect (default: app/build/outputs/apk/release/<applicationId>-<version>-release.apk)",
    )
    developer_verification_p.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero when operator verification/signing actions are still required",
    )
    developer_verification_p.set_defaults(func=cmd_developer_verification_check)

    # --- request-audit ---
    request_audit_p = sub.add_parser(
        "request-audit",
        help="Audit icon-request issues against appfilter coverage without mutating GitHub",
    )
    request_audit_p.add_argument(
        "--repo",
        default=GITHUB_REPO,
        help=f"GitHub owner/repo to fetch when --input is omitted (default: {GITHUB_REPO})",
    )
    request_audit_p.add_argument(
        "--input",
        default=None,
        help="Read saved GitHub issue JSON from this file instead of fetching live issues",
    )
    request_audit_p.set_defaults(func=cmd_request_audit)

    # --- package-inventory-import ---
    package_inventory_p = sub.add_parser(
        "package-inventory-import",
        help="Convert a local ADB/package inventory into icon-request records without network upload",
    )
    package_inventory_p.add_argument(
        "--input",
        required=True,
        help="ADB text dump or saved JSON package inventory to import.",
    )
    package_inventory_p.add_argument(
        "--json",
        action="store_true",
        help="Print the full imported request records as JSON.",
    )
    package_inventory_p.add_argument(
        "--json-output",
        default=None,
        help="Optional path to write the full imported request records as JSON.",
    )
    package_inventory_p.add_argument(
        "--include-covered",
        action="store_true",
        help="Include packages already covered by local appfilter mappings.",
    )
    package_inventory_p.add_argument(
        "--limit",
        type=int,
        default=25,
        help="Maximum records to print in console mode (default: 25).",
    )
    package_inventory_p.set_defaults(func=cmd_package_inventory_import)

    # --- request-zip-import ---
    request_zip_p = sub.add_parser(
        "request-zip-import",
        help="Turn emailed in-app request ZIPs into request records and appfilter rows, offline",
    )
    request_zip_p.add_argument(
        "--input",
        required=True,
        help="An IconRequest-*.zip, its extracted folder, or a folder of request ZIPs.",
    )
    request_zip_p.add_argument(
        "--json",
        action="store_true",
        help="Print the full request records as JSON.",
    )
    request_zip_p.add_argument(
        "--json-output",
        default=None,
        help="Optional path to write the full request records as JSON.",
    )
    request_zip_p.set_defaults(func=cmd_request_zip_import)

    # --- coverage-gap ---
    coverage_gap_p = sub.add_parser(
        "coverage-gap",
        help="Score high-value missing package coverage from requests and public icon packs",
    )
    coverage_gap_p.add_argument(
        "--repo",
        default=GITHUB_REPO,
        help=f"GitHub owner/repo to fetch requests from when --input is omitted (default: {GITHUB_REPO})",
    )
    coverage_gap_p.add_argument(
        "--input",
        default=None,
        help="Read saved GitHub issue JSON from this file instead of fetching live request issues",
    )
    coverage_gap_p.add_argument(
        "--source",
        action="append",
        default=[],
        metavar="NAME=URL_OR_PATH",
        help="Add a public package source to score; accepts icon-pack appfilter XML (repeatable).",
    )
    coverage_gap_p.add_argument(
        "--no-public-sources",
        action="store_true",
        help="Skip the built-in Arcticons, Delta Icons, and Lawnicons appfilter sources.",
    )
    coverage_gap_p.add_argument(
        "--no-requests",
        action="store_true",
        help="Skip live GitHub request issues when --input is omitted.",
    )
    coverage_gap_p.add_argument(
        "--include-covered",
        action="store_true",
        help="Include packages that are already covered locally.",
    )
    coverage_gap_p.add_argument(
        "--strict-sources",
        action="store_true",
        help="Fail instead of warning when a public package source cannot be read.",
    )
    coverage_gap_p.add_argument(
        "--timeout",
        type=float,
        default=15.0,
        help="Seconds to wait for each remote package source (default: 15).",
    )
    coverage_gap_p.add_argument(
        "--top",
        type=int,
        default=25,
        help="Number of ranked packages to print (default: 25).",
    )
    coverage_gap_p.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON instead of text.",
    )
    coverage_gap_p.set_defaults(func=cmd_coverage_gap)

    # --- maven-provenance-check ---
    maven_provenance_p = sub.add_parser(
        "maven-provenance-check",
        help="List resolved Gradle artifacts with Maven repository, license, and source provenance",
    )
    maven_provenance_p.add_argument(
        "--timeout",
        type=float,
        default=4.0,
        help="Seconds to wait for each POM request (default: 4)",
    )
    maven_provenance_p.add_argument(
        "--jobs",
        type=int,
        default=16,
        help="Parallel POM fetch workers (default: 16)",
    )
    maven_provenance_p.add_argument(
        "--warning-limit",
        type=int,
        default=25,
        help="Maximum missing-metadata/unresolved rows to print per section (default: 25)",
    )
    maven_provenance_p.add_argument(
        "--strict-fdroid",
        action="store_true",
        help="Fail on unallowlisted missing metadata and unreviewed JitPack artifacts for F-Droid review.",
    )
    maven_provenance_p.set_defaults(func=cmd_maven_provenance_check)

    # --- dependency-audit ---
    dependency_audit_p = sub.add_parser(
        "dependency-audit",
        help="Check core dependency versions and OSV advisories before release",
    )
    dependency_audit_p.add_argument(
        "--timeout",
        type=float,
        default=15.0,
        help="Seconds to wait for Maven, PyPI, and OSV requests (default: 15)",
    )
    dependency_audit_p.add_argument(
        "--skip-osv",
        action="store_true",
        help="Skip OSV advisory lookup; useful for offline version-only diagnostics.",
    )
    dependency_audit_p.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON instead of text.",
    )
    dependency_audit_p.set_defaults(func=cmd_dependency_audit)

    # --- toolchain-upgrade-rehearsal ---
    rehearsal_p = sub.add_parser(
        "toolchain-upgrade-rehearsal",
        help="Dry-run or execute core toolchain upgrades in a temporary git worktree",
    )
    rehearsal_p.add_argument(
        "--timeout",
        type=float,
        default=15.0,
        help="Seconds to wait for Maven, PyPI, and Gradle metadata (default: 15).",
    )
    rehearsal_p.add_argument(
        "--execute",
        action="store_true",
        help="Apply available updates in a temporary detached worktree and run checks.",
    )
    rehearsal_p.add_argument(
        "--keep-workspace",
        action="store_true",
        help="Keep the temporary worktree after --execute for manual inspection.",
    )
    rehearsal_p.add_argument(
        "--gradle-task",
        action="append",
        default=None,
        help="Gradle task to run in execute mode (repeatable; default: test, lintRelease, assembleRelease).",
    )
    rehearsal_p.add_argument(
        "--skip-check",
        action="store_true",
        help="Skip scripts/icontool.py check in execute mode.",
    )
    rehearsal_p.add_argument(
        "--skip-gradle",
        action="store_true",
        help="Skip Gradle tasks in execute mode.",
    )
    rehearsal_p.add_argument(
        "--only",
        action="append",
        default=None,
        help="Limit planned updates to these ids (repeatable or comma-separated: agp, kotlin, blueprint, pillow, gradle-wrapper).",
    )
    rehearsal_p.add_argument(
        "--json",
        action="store_true",
        help="Emit the update plan as JSON instead of text.",
    )
    rehearsal_p.set_defaults(func=cmd_toolchain_upgrade_rehearsal)

    # --- publish-check ---
    publish_p = sub.add_parser(
        "publish-check",
        help="Verify official signing env vars and APK signer fingerprint for a publish release",
    )
    publish_p.add_argument(
        "--apk",
        default=None,
        help="Release APK to verify (default: app/build/outputs/apk/release/<applicationId>-<version>-release.apk)",
    )
    publish_p.set_defaults(func=cmd_publish_check)

    # --- preflight ---
    preflight_p = sub.add_parser(
        "preflight",
        help="Run local validators, Gradle test/lint/release packaging, and APK size gate",
    )
    preflight_p.add_argument(
        "--apk",
        default=None,
        help="Release APK to inspect after Gradle tasks complete (default: app/build/outputs/apk/release/<applicationId>-<version>-release.apk)",
    )
    preflight_p.add_argument(
        "--max-apk-mb",
        type=float,
        default=13.0,
        help="Maximum release APK size in MiB (default: 13.0)",
    )
    preflight_p.add_argument(
        "--gradle-task",
        action="append",
        default=None,
        help="Gradle task to run before size check (repeatable; default: test, lintRelease, assembleRelease)",
    )
    preflight_p.add_argument(
        "--device",
        action="store_true",
        help=f"Also run the instrumented tests ({PREFLIGHT_DEVICE_TASK}) on the connected emulator or device",
    )
    preflight_p.set_defaults(func=cmd_preflight)

    # --- stats ---
    stats_p = sub.add_parser(
        "stats",
        help="Print icon and mapping counts by era, and top drawables by mapping count",
    )
    stats_p.add_argument(
        "--top", "-t",
        type=int,
        default=10,
        metavar="N",
        help="Number of top drawables to show (default: 10)",
    )
    stats_p.set_defaults(func=cmd_stats)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
