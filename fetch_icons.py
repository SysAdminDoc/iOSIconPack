#!/usr/bin/env python3
"""Fetch real iOS app icons from Apple's iTunes Lookup API and store them as lossless WebP.

Every App Store source is pinned to an app id or bundle id, and a lookup that
returns a different app is refused. Settings is not on the App Store, so its
gear is drawn locally by `_render_settings_art`.

Downloads 1024x1024 originals into `icons_raw/`, resizes to 192x192 for the
xxxhdpi bucket, applies a per-era color grade or Liquid Glass material pass,
and writes them as lossless WebP under
`app/src/main/res/drawable-xxxhdpi/` using the canonical
`ios{ver}_{name}` / `tp_{name}` naming convention. Lossless WebP keeps every
pixel of the old PNG output at about two thirds of the size.

A SHA-256 hash cache (`icons_raw/.hash_cache.json`) skips redundant re-downloads
when the raw source file has not changed since the last run.

Usage:

    python3 fetch_icons.py                        # fetch everything
    python3 fetch_icons.py --only safari,photos   # fetch a subset
    python3 fetch_icons.py --dry-run              # show what would change
    python3 fetch_icons.py --validate             # list icons that exist on
                                                  # disk but have no appfilter
                                                  # mapping (dead weight)
    python3 fetch_icons.py --tp-only              # just third-party apps
    python3 fetch_icons.py --era ios18            # one era (repeatable)
    python3 fetch_icons.py --era ios27            # just the iOS 27 glass pass
    python3 fetch_icons.py --list                 # list all known icon names
    python3 fetch_icons.py --write-provenance     # refresh icon provenance JSON
    python3 fetch_icons.py --provenance-check     # verify provenance JSON
    python3 fetch_icons.py --calendar-days        # redraw ios18_calendar_1..31
    python3 fetch_icons.py --clock-face           # redraw ios18_clock_dynamic_face
    python3 fetch_icons.py --convert-png          # turn PNGs dropped into
                                                  # drawable-xxxhdpi into
                                                  # pixel-identical lossless WebP

Dependencies: Pillow. Install via `pip install -r requirements.txt` before
running — the script will NOT bootstrap pip on its own, per project policy.
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import json
import math
import os
import re
import sys
import tempfile
import time
from pathlib import Path
from http.client import HTTPException
from urllib.parse import quote_plus, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

try:
    from PIL import (
        Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps,
    )
except ImportError:
    sys.stderr.write(
        "fetch_icons.py: Pillow is required. Install with:\n"
        "    python3 -m pip install -r requirements.txt\n"
    )
    sys.exit(1)

# --- Paths --------------------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent
RAW_DIR = SCRIPT_DIR / "icons_raw"
PACK_DIR = SCRIPT_DIR / "app" / "src" / "main" / "res" / "drawable-xxxhdpi"
APPFILTER_XML = SCRIPT_DIR / "app" / "src" / "main" / "res" / "xml" / "appfilter.xml"
PROVENANCE_JSON = SCRIPT_DIR / "app" / "src" / "main" / "assets" / "icon_provenance.json"
DRAWABLE_DIR = SCRIPT_DIR / "app" / "src" / "main" / "res" / "drawable"
RAW_DIR.mkdir(parents=True, exist_ok=True)
PACK_DIR.mkdir(parents=True, exist_ok=True)

# Shipped icons are lossless WebP. PNG is still read so a contributor's
# dropped-in PNG can be found and converted by `--convert-png`.
ICON_SUFFIX = ".webp"
RASTER_SUFFIXES = (".webp", ".png")

# --- App catalogue ------------------------------------------------------

APPLE_APP_IDS = {
    "safari": 1146562112,
    "messages": 1146560473,
    "photos": 1584215428,
    "music": 1108187390,
    "mail": 1108187098,
    "maps": 915056765,
    "weather": 1069513131,
    "notes": 1110145109,
    "calendar": 1108185179,
    "facetime": 1110145091,
    "health": 1242545199,
    "files": 1232058109,
    "wallet": 1160481993,
    "clock": 1584215688,
    "calculator": 1069511488,
    "compass": 1067456176,
    "appstore": 1108187803,
    "phone": 1146562108,
    "camera": 1584216193,
    "contacts": 1069512615,
    "reminders": 1108187841,
    "voice_memos": 1069512134,
    "podcasts": 525463029,
    "books": 364709193,
    "home": 1110145103,
    "find_my": 1514844621,
    "tv": 1174078549,
    "fitness": 1208224953,
    "translate": 1514844618,
}
# Settings is not on the App Store, so its art is drawn by
# `_render_settings_art` instead of downloaded.
GENERATED_ICONS = ("settings",)

# Third-party apps are looked up by their exact App Store bundle id. The old
# search-term lookup preferred any Apple-published hit, which shipped Apple
# Mail as Gmail, Safari as Google Search and Apple Music as Spotify.
THIRD_PARTY = {
    "instagram": "com.burbn.instagram",
    "whatsapp": "net.whatsapp.WhatsApp",
    "telegram": "ph.telegra.Telegraph",
    "discord": "com.hammerandchisel.discord",
    "spotify": "com.spotify.client",
    "netflix": "com.netflix.Netflix",
    "youtube": "com.google.ios.youtube",
    "twitter": "com.atebits.Tweetie2",
    "tiktok": "com.zhiliaoapp.musically",
    "snapchat": "com.toyopagroup.picaboo",
    "facebook": "com.facebook.Facebook",
    "chrome": "com.google.chrome.ios",
    "gmail": "com.google.Gmail",
    "google_maps": "com.google.Maps",
    "uber": "com.ubercab.UberClient",
    "reddit": "com.reddit.Reddit",
    "slack": "com.tinyspeck.chatlyio",
    "zoom": "us.zoom.videomeetings",
    "pinterest": "pinterest",
    "amazon": "com.amazon.Amazon",
    "paypal": "com.yourcompany.PPClient",
    "venmo": "net.kortina.labs.Venmo",
    "robinhood": "com.robinhood.release.Robinhood",
    "strava": "com.strava.stravaride",
    "shazam": "com.shazam.Shazam",
}

# Apps that should exist as per-era variants (`ios18_instagram`,
# `ios17_instagram`, `ios26_lg_instagram`, etc.) so the dashboard and per-era
# APK builds can show more than Apple stock icons.
ERA_APP_VARIANTS = {
    **THIRD_PARTY,
    "google_search": "com.google.GoogleMobile",
    "google_drive": "com.google.Drive",
    "google_docs": "com.google.Docs",
    "google_sheets": "com.google.Sheets",
    "google_slides": "com.google.Slides",
    "google_photos": "com.google.photos",
    "google_meet": "com.google.Tachyon",
    "google_calendar": "com.google.calendar",
    "google_keep": "com.google.Keep",
    "google_translate": "com.google.Translate",
    "google_one": "com.google.one",
    "google_classroom": "com.google.Classroom",
}

ERAS = ("ios18", "ios17", "ios16", "ios15", "ios14")
# Glass passes drawn over the App Store art instead of a plain color grade.
GLASS_ERAS = ("ios26_lg", "ios27")
# Apple's other home-screen appearances. scripts/gen_appearances.py draws them
# from the iOS 18 art and its monochrome glyph; nothing is fetched for them.
APPEARANCE_SETS: dict[str, str] = {
    "ios18dark": "iOS 18 Dark: the iOS 18 foreground keyed off its tile, over Apple's dark backdrop",
    "ios18tint": "iOS 18 Tinted: the iOS 18 monochrome glyph in the tint color on a dark squircle",
    "ios26clear": "iOS 26 Clear: the iOS 26 monochrome glyph as white glass on a translucent frosted squircle",
    "ios26tint": "iOS 26 Tinted: the iOS 26 monochrome glyph in the tint color on dark tinted glass",
}
# Apple lets people pick the tint; the pack draws its tinted sets in this amber.
APPEARANCE_TINT = (255, 204, 112)
LIQUID_GLASS_SUBSET = set(APPLE_APP_IDS) | set(GENERATED_ICONS) | set(ERA_APP_VARIANTS)

# Per-era color grade parameters applied to every resized icon.
# Keys match ERAS + GLASS_ERAS + "tp" (third-party, no grade).
# Tuple: (saturation_factor, contrast_factor, brightness_factor)
# 1.0 = identity for each channel.
ERA_GRADES: dict[str, tuple[float, float, float]] = {
    "ios18":    (1.05, 1.08, 1.00),   # slightly punchy, high contrast
    "ios17":    (0.92, 0.98, 1.02),   # desaturated, flat, airy
    "ios16":    (0.95, 1.00, 1.00),   # clean, slightly muted
    "ios15":    (1.08, 1.05, 0.98),   # warm, vibrant
    "ios14":    (1.12, 1.05, 0.97),   # richest saturation, warm shadows
    "ios26_lg": (0.88, 0.95, 1.05),   # pre-grade before Liquid Glass material
    "ios27":    (0.88, 0.95, 1.05),   # same pre-grade under the iOS 27 glass
    "tp":       (1.00, 1.00, 1.00),   # no grade — preserve brand colors
}

LICENSE_NOTE = (
    "Source URL is provenance metadata, not a license grant; app icons and "
    "trademarks remain with their respective owners."
)
GENERATED_LICENSE_NOTE = (
    "Original artwork drawn by fetch_icons.py and released under the "
    "repository's MIT license."
)
GENERATED_SOURCE_URL = "https://github.com/SysAdminDoc/iOSIconPack/blob/main/fetch_icons.py"

# --- Hash cache ---------------------------------------------------------

HASH_CACHE_PATH = RAW_DIR / ".hash_cache.json"


def _load_cache() -> dict[str, str]:
    if HASH_CACHE_PATH.exists():
        try:
            return json.loads(HASH_CACHE_PATH.read_text("utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return {}


def _save_cache(cache: dict[str, str]) -> None:
    try:
        HASH_CACHE_PATH.write_text(json.dumps(cache, indent=2, sort_keys=True), "utf-8")
    except OSError:
        pass


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _bundle_lookup_url(bundle_id: str) -> str:
    return f"https://itunes.apple.com/lookup?bundleId={quote_plus(bundle_id)}&country=us"


def _source_api_url(name: str) -> str:
    if name in GENERATED_ICONS:
        return GENERATED_SOURCE_URL
    if name in APPLE_APP_IDS:
        return f"https://itunes.apple.com/lookup?id={APPLE_APP_IDS[name]}&country=us"
    return _bundle_lookup_url(ERA_APP_VARIANTS.get(name) or name)


def _source_provider(name: str) -> str:
    if name in GENERATED_ICONS:
        return "fetch_icons.py generated art"
    return "Apple iTunes Lookup API"


def _source_query(name: str) -> str:
    if name in GENERATED_ICONS:
        return f"generated:{name}"
    if name in APPLE_APP_IDS:
        return str(APPLE_APP_IDS[name])
    return ERA_APP_VARIANTS.get(name) or name


# --- HTTP helpers -------------------------------------------------------

HTTP_HEADERS = {"User-Agent": "Mozilla/5.0 (iOSIconPack fetch_icons)"}
# Lookup JSON comes from the iTunes Lookup API only, and the artwork it names
# from Apple's mzstatic CDN shards (is1-ssl through is5-ssl serve the same art).
LOOKUP_HOSTS = frozenset({"itunes.apple.com"})
ARTWORK_HOST_RE = re.compile(r"is[1-5]-ssl\.mzstatic\.com")
MAX_LOOKUP_BYTES = 2 * 1024 * 1024
MAX_ARTWORK_BYTES = 8 * 1024 * 1024
IMAGE_SIGNATURES = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")


class DownloadRefused(Exception):
    """A response that must not be written to the raw icon cache."""


def _is_lookup_url(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme == "https" and (parts.hostname or "") in LOOKUP_HOSTS


def _is_artwork_url(url: str) -> bool:
    parts = urlsplit(url)
    return parts.scheme == "https" and bool(ARTWORK_HOST_RE.fullmatch(parts.hostname or ""))


def _read_capped(resp, limit: int, sink=None) -> tuple[int, bytes]:
    """Read *resp* in chunks, refusing anything past *limit* bytes.

    Returns the byte count and the first 8 bytes (for signature checks); the
    body goes to *sink* when given, otherwise it is returned whole.
    """
    declared = resp.headers.get("Content-Length") if resp.headers else None
    if declared and declared.strip().isdigit() and int(declared) > limit:
        raise DownloadRefused(f"declares {int(declared)} bytes, over the {limit}-byte cap")
    total = 0
    head = b""
    body = bytearray()
    while True:
        chunk = resp.read(65536)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise DownloadRefused(f"exceeds the {limit}-byte cap")
        if len(head) < 8:
            head += chunk[:8 - len(head)]
        if sink is None:
            body += chunk
        else:
            sink.write(chunk)
    return total, bytes(body) if sink is None else head


def _fetch_json(url: str) -> dict | None:
    if not _is_lookup_url(url):
        print(f"    FAILED: refusing lookup outside the iTunes API: {url}", file=sys.stderr)
        return None
    for attempt in range(3):
        try:
            req = Request(url, headers=HTTP_HEADERS)
            with urlopen(req, timeout=15) as resp:
                if not _is_lookup_url(resp.geturl()):
                    raise DownloadRefused(f"redirected outside the iTunes API to {resp.geturl()}")
                _, body = _read_capped(resp, MAX_LOOKUP_BYTES)
            data = json.loads(body.decode("utf-8"))
            if not isinstance(data, dict):
                raise DownloadRefused("lookup response is not a JSON object")
            return data
        except DownloadRefused as exc:
            print(f"    FAILED: {exc}", file=sys.stderr)
            return None
        except (OSError, HTTPException, UnicodeDecodeError, json.JSONDecodeError) as exc:
            if attempt < 2:
                time.sleep(1)
            else:
                print(f"    FAILED: {exc}", file=sys.stderr)
                return None
    return None


def _download(url: str, dst: Path, cache: dict[str, str] | None = None) -> bool:
    """Download *url* to *dst*. Skips if cached SHA-256 matches remote file.

    Only PNG or JPEG artwork from Apple's CDN, under MAX_ARTWORK_BYTES, is
    accepted; any refusal or network/disk error removes the temp file.
    """
    if not _is_artwork_url(url):
        print(f"    download refused: {url} is not on Apple's artwork CDN", file=sys.stderr)
        return False
    tmp_path: Path | None = None
    try:
        req = Request(url, headers=HTTP_HEADERS)
        # Stream into a temp file first so we can compare hashes before committing.
        with tempfile.NamedTemporaryFile(dir=dst.parent, delete=False, suffix=".tmp") as tmp:
            tmp_path = Path(tmp.name)
            with urlopen(req, timeout=30) as resp:
                if not _is_artwork_url(resp.geturl()):
                    raise DownloadRefused(f"redirected off Apple's artwork CDN to {resp.geturl()}")
                _, head = _read_capped(resp, MAX_ARTWORK_BYTES, tmp)
        if not head.startswith(IMAGE_SIGNATURES):
            raise DownloadRefused("response is not a PNG or JPEG image")
        new_hash = _sha256_file(tmp_path)
        if cache is not None and cache.get(str(dst)) == new_hash and dst.exists():
            tmp_path.unlink(missing_ok=True)
            print("    cached (unchanged)")
            return True
        tmp_path.replace(dst)
        if cache is not None:
            cache[str(dst)] = new_hash
        return True
    except DownloadRefused as exc:
        print(f"    download refused: {exc}", file=sys.stderr)
    except (OSError, HTTPException) as exc:
        # URLError, TimeoutError, connection resets and disk errors are all OSError.
        print(f"    download failed: {exc}", file=sys.stderr)
    if tmp_path is not None:
        tmp_path.unlink(missing_ok=True)
    return False


def _upgrade_artwork_url(url: str) -> str:
    return re.sub(r"\d+x\d+\w*\.", "1024x1024bb.", url)


def _icon_by_id(app_id: int) -> str | None:
    data = _fetch_json(f"https://itunes.apple.com/lookup?id={app_id}&country=us")
    if not data or data.get("resultCount", 0) == 0:
        return None
    art = data["results"][0].get("artworkUrl512") or data["results"][0].get("artworkUrl100")
    return _upgrade_artwork_url(art) if art else None


def _icon_by_bundle(bundle_id: str) -> str | None:
    """Return 1024px artwork for exactly *bundle_id*, or None.

    A result for any other app is refused, so a store-side mix-up fails the
    fetch instead of shipping the wrong app's icon.
    """
    data = _fetch_json(_bundle_lookup_url(bundle_id))
    if not data:
        return None
    for result in data.get("results") or []:
        if (result.get("bundleId") or "").lower() != bundle_id.lower():
            continue
        art = result.get("artworkUrl512") or result.get("artworkUrl100")
        return _upgrade_artwork_url(art) if art else None
    return None


def _source_key(raw: Path) -> str:
    return f"source:{raw}"


def _raw_is_current(raw: Path, icon_url: str, cache: dict[str, str] | None) -> bool:
    """True when *raw* exists and was downloaded from *icon_url*.

    Without this a raw file was never refreshed once it existed, so a fixed
    source kept serving the wrong app's cached art.
    """
    if not raw.exists():
        return False
    if cache is None:
        return True
    return cache.get(_source_key(raw)) == icon_url


def _remember_source(raw: Path, icon_url: str, cache: dict[str, str] | None) -> None:
    if cache is not None:
        cache[_source_key(raw)] = icon_url


def _fetch_raw(raw: Path, icon_url: str, cache: dict[str, str] | None) -> bool:
    if _raw_is_current(raw, icon_url, cache):
        return True
    if not _download(icon_url, raw, cache):
        return False
    _remember_source(raw, icon_url, cache)
    return True


# --- Pipeline -----------------------------------------------------------

def _apply_era_grade(img: Image.Image, era: str) -> Image.Image:
    """Apply per-era Saturation / Contrast / Brightness adjustments."""
    sat, con, bri = ERA_GRADES.get(era, ERA_GRADES["tp"])
    if sat != 1.0:
        img = ImageEnhance.Color(img).enhance(sat)
    if con != 1.0:
        img = ImageEnhance.Contrast(img).enhance(con)
    if bri != 1.0:
        img = ImageEnhance.Brightness(img).enhance(bri)
    return img


def _squircle_mask(size: int) -> Image.Image:
    """Return an antialiased iOS-style rounded-square alpha mask."""
    scale = 4
    hi_size = size * scale
    radius = int(size * 0.235 * scale)
    mask = Image.new("L", (hi_size, hi_size), 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle(
        (0, 0, hi_size - 1, hi_size - 1),
        radius=radius,
        fill=255,
    )
    return mask.resize((size, size), Image.Resampling.LANCZOS)


def _alpha_scaled(mask: Image.Image, opacity: float) -> Image.Image:
    return mask.point(lambda value: int(value * opacity))


def _vertical_gradient(
    size: int,
    top: tuple[int, int, int, int],
    bottom: tuple[int, int, int, int],
) -> Image.Image:
    img = Image.new("RGBA", (size, size))
    px = img.load()
    for y in range(size):
        t = y / max(1, size - 1)
        row = tuple(int(top[i] * (1 - t) + bottom[i] * t) for i in range(4))
        for x in range(size):
            px[x, y] = row
    return img


def _diagonal_gloss(size: int) -> Image.Image:
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    px = layer.load()
    for y in range(size):
        for x in range(size):
            diagonal = (x + y) / (2 * max(1, size - 1))
            band = max(0.0, 1.0 - abs(diagonal - 0.32) / 0.28)
            corner = max(0.0, 1.0 - diagonal)
            alpha = int(88 * band + 42 * corner)
            if alpha:
                px[x, y] = (255, 255, 255, min(alpha, 118))
    return layer


def _edge_shadow(size: int) -> Image.Image:
    shadow = _vertical_gradient(
        size,
        (0, 0, 0, 0),
        (16, 42, 64, 58),
    )
    shadow.putalpha(ImageChops.multiply(shadow.getchannel("A"), _squircle_mask(size)))
    return shadow


def _liquid_glass_transform(img: Image.Image, size: int) -> Image.Image:
    """Apply the iOS 26 Liquid Glass material treatment."""
    base = img.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
    mask = _squircle_mask(size)

    backdrop = base.resize((max(1, size // 3), max(1, size // 3)), Image.Resampling.BICUBIC)
    backdrop = backdrop.resize((size, size), Image.Resampling.BICUBIC)
    backdrop = backdrop.filter(ImageFilter.GaussianBlur(radius=size * 0.075))
    backdrop = ImageEnhance.Color(backdrop).enhance(0.58)
    backdrop = ImageEnhance.Contrast(backdrop).enhance(0.82)
    backdrop = ImageEnhance.Brightness(backdrop).enhance(1.25)
    backdrop = Image.blend(
        backdrop,
        Image.new("RGBA", (size, size), (210, 240, 255, 255)),
        0.14,
    )

    material = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    backdrop.putalpha(mask)
    material.alpha_composite(backdrop)

    detail = _apply_era_grade(base, "ios26_lg")
    detail = ImageEnhance.Contrast(detail).enhance(0.96)
    detail.putalpha(_alpha_scaled(mask, 0.70))
    material.alpha_composite(detail)

    frost = Image.new("RGBA", (size, size), (255, 255, 255, 46))
    frost.putalpha(_alpha_scaled(mask, 0.12))
    material.alpha_composite(frost)

    gloss = _diagonal_gloss(size)
    gloss.putalpha(ImageChops.multiply(gloss.getchannel("A"), mask))
    material.alpha_composite(gloss)

    material.alpha_composite(_edge_shadow(size))

    rim = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(rim)
    radius = int(size * 0.235)
    draw.rounded_rectangle(
        (2, 2, size - 3, size - 3),
        radius=radius,
        outline=(255, 255, 255, 118),
        width=max(1, size // 96),
    )
    draw.rounded_rectangle(
        (5, 5, size - 6, size - 6),
        radius=max(1, radius - 3),
        outline=(16, 54, 82, 40),
        width=1,
    )
    material.alpha_composite(rim)
    material.putalpha(mask)
    alpha = material.getchannel("A")
    material = ImageOps.posterize(material.convert("RGB"), 6).convert("RGBA")
    material.putalpha(alpha)
    return material


# iOS 27 glass, from WWDC26 session 102: "a darkened edge along with brighter
# specular highlights", and glass that "more effectively diffuses complex
# content behind it". Built on the Liquid Glass pass above.
IOS27_BACKDROP_BLUR = 0.10      # fraction of the icon size (Liquid Glass: 0.075)
IOS27_BACKDROP_INSET = 0.035    # keep the App Store art's white corners out of the blur
IOS27_DETAIL_OPACITY = 0.64     # artwork drawn over the glass (Liquid Glass: 0.70)
IOS27_EDGE_DEPTH = 0.045
IOS27_EDGE_OPACITY = 0.5
IOS27_RIM_WIDTH = 0.018
IOS27_RIM_ALPHA = (70, 255)     # rim alpha across the light axis, then along it


def _normalized(spread: Image.Image, weight: Image.Image) -> Image.Image:
    """spread * 255 / weight per pixel, rounded down and capped at 255: the blurred
    art divided by how much of the blur fell inside the squircle."""
    return Image.frombytes("L", spread.size, bytes(
        min(s * 255 // max(w, 1), 255) for s, w in zip(spread.tobytes(), weight.tobytes())
    ))


def _diffused_backdrop(base: Image.Image, size: int) -> Image.Image:
    """Blur only the art inside the squircle (a normalized blur), so the
    white corners App Store art keeps outside its tile never bleed in."""
    k = 2 * max(1, round(size * IOS27_BACKDROP_INSET)) + 1
    inside = _squircle_mask(size).filter(ImageFilter.MinFilter(k))
    radius = size * IOS27_BACKDROP_BLUR
    weight = inside.filter(ImageFilter.GaussianBlur(radius))
    channels = []
    for channel in base.convert("RGB").split():
        spread = ImageChops.multiply(channel, inside).filter(ImageFilter.GaussianBlur(radius))
        channels.append(_normalized(spread, weight))
    return Image.merge("RGB", channels).convert("RGBA")


def _edge_darkening(size: int, mask: Image.Image) -> Image.Image:
    """A dark band along the inside of the squircle, as deep at the corners
    as on the straight edges."""
    inset = max(1, round(size * IOS27_EDGE_DEPTH))
    inner = Image.new("L", (size, size), 0)
    inner.paste(_squircle_mask(size - 2 * inset), (inset, inset))
    inner = inner.filter(ImageFilter.GaussianBlur(inset * 0.7))
    band = ImageChops.subtract(mask, inner)
    layer = Image.new("RGBA", (size, size), (10, 16, 28, 0))
    layer.putalpha(band.point(lambda value: int(value * IOS27_EDGE_OPACITY)))
    return layer


def _specular_rim(size: int) -> Image.Image:
    """A white rim lit from the top left, brightest there and on the
    opposite corner."""
    scale = 4
    big = size * scale
    ring = Image.new("L", (big, big), 0)
    width = max(scale, round(size * IOS27_RIM_WIDTH * scale))
    ImageDraw.Draw(ring).rounded_rectangle(
        (scale, scale, big - 1 - scale, big - 1 - scale),
        radius=int(size * 0.235 * scale),
        outline=255,
        width=width,
    )
    ring = ring.resize((size, size), Image.Resampling.LANCZOS)
    low, high = IOS27_RIM_ALPHA
    center = (size - 1) / 2
    light = Image.new("L", (size, size))
    light.putdata([
        int(low + (high - low) * (
            ((center - x) + (center - y)) / (math.hypot(x - center, y - center) or 1.0) / math.sqrt(2)
        ) ** 2)
        for y in range(size)
        for x in range(size)
    ])
    layer = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    layer.putalpha(ImageChops.multiply(ring, light))
    return layer


def _ios27_glass_transform(img: Image.Image, size: int) -> Image.Image:
    """Apply the iOS 27 glass: stronger diffusion behind the art, a darkened
    edge and a brighter specular rim than Liquid Glass."""
    base = img.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
    mask = _squircle_mask(size)

    backdrop = _diffused_backdrop(base, size)
    backdrop = ImageEnhance.Color(backdrop).enhance(0.62)
    backdrop = ImageEnhance.Contrast(backdrop).enhance(0.85)
    backdrop = ImageEnhance.Brightness(backdrop).enhance(1.08)
    backdrop = Image.blend(backdrop, Image.new("RGBA", (size, size), (214, 236, 255, 255)), 0.12)
    material = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    backdrop.putalpha(mask)
    material.alpha_composite(backdrop)

    detail = _apply_era_grade(base, "ios27")
    detail = ImageEnhance.Contrast(detail).enhance(1.06)
    detail.putalpha(_alpha_scaled(mask, IOS27_DETAIL_OPACITY))
    material.alpha_composite(detail)

    frost = Image.new("RGBA", (size, size), (255, 255, 255, 46))
    frost.putalpha(_alpha_scaled(mask, 0.10))
    material.alpha_composite(frost)

    gloss = _diagonal_gloss(size)
    gloss.putalpha(
        ImageChops.multiply(gloss.getchannel("A"), mask).point(lambda value: min(255, int(value * 1.25)))
    )
    material.alpha_composite(gloss)

    material.alpha_composite(_edge_darkening(size, mask))
    material.alpha_composite(_specular_rim(size))
    material.putalpha(mask)
    alpha = material.getchannel("A")
    material = ImageOps.posterize(material.convert("RGB"), 6).convert("RGBA")
    material.putalpha(alpha)
    return material


# Settings gear geometry, as fractions of the icon size.
SETTINGS_GEAR_TEETH = 36
SETTINGS_GEAR_ROOT = 0.372
SETTINGS_GEAR_TIP = 0.418


def _column_gradient(
    size: int,
    top: tuple[int, int, int],
    bottom: tuple[int, int, int],
) -> Image.Image:
    column = Image.new("RGBA", (1, size))
    column.putdata([
        tuple(int(top[c] + (bottom[c] - top[c]) * y / max(1, size - 1)) for c in range(3)) + (255,)
        for y in range(size)
    ])
    return column.resize((size, size), Image.Resampling.NEAREST)


def _gear_points(
    center: float,
    root: float,
    tip: float,
    teeth: int,
) -> list[tuple[float, float]]:
    # Per tooth period: flat root, flank up, flat tip, flank down.
    profile = ((0.0, root), (0.2, root), (0.4, root), (0.5, tip), (0.7, tip), (0.9, tip))
    period = 2 * math.pi / teeth
    points = []
    for tooth in range(teeth):
        for frac, radius in profile:
            angle = -math.pi / 2 + (tooth + frac - 0.45) * period
            points.append((center + radius * math.cos(angle), center + radius * math.sin(angle)))
    return points


def _disc(draw: ImageDraw.ImageDraw, center: float, radius: float, fill: int = 255) -> None:
    draw.ellipse((center - radius, center - radius, center + radius, center + radius), fill=fill)


# Tile, gear, face, wheel and hub gradients (top, bottom). The glass palette is
# a lighter tile with a darker gear so the Liquid Glass frost pass keeps the
# gear readable, matching the lighter iOS 26 Settings icon.
SETTINGS_PALETTES = {
    "classic": (
        ((182, 182, 188), (126, 126, 132)),
        ((84, 84, 90), (46, 46, 50)),
        ((150, 150, 156), (226, 226, 232)),
        ((92, 92, 98), (52, 52, 56)),
        ((206, 206, 212), (150, 150, 156)),
    ),
    "glass": (
        ((246, 246, 250), (196, 196, 204)),
        ((58, 58, 64), (22, 22, 26)),
        ((196, 196, 204), (250, 250, 252)),
        ((70, 70, 76), (28, 28, 32)),
        ((238, 238, 244), (178, 178, 186)),
    ),
}


def _render_settings_art(size: int = 1024, style: str = "classic") -> Image.Image:
    """Draw the Settings icon: a gray gear on a gray tile, full-bleed and opaque."""
    tile, gear, face_grad, wheel_grad, hub_grad = SETTINGS_PALETTES[style]
    hi = size * 2
    c = hi / 2
    canvas = _column_gradient(hi, *tile)

    def paint(mask: Image.Image, top: tuple[int, int, int], bottom: tuple[int, int, int]) -> None:
        canvas.paste(_column_gradient(hi, top, bottom), (0, 0), mask)

    teeth = _gear_points(c, hi * SETTINGS_GEAR_ROOT, hi * SETTINGS_GEAR_TIP, SETTINGS_GEAR_TEETH)

    shadow = Image.new("L", (hi, hi), 0)
    ImageDraw.Draw(shadow).polygon([(x, y + hi * 0.012) for x, y in teeth], fill=90)
    paint(shadow.filter(ImageFilter.GaussianBlur(hi * 0.01)), (60, 60, 64), (40, 40, 44))

    outer = Image.new("L", (hi, hi), 0)
    ImageDraw.Draw(outer).polygon(teeth, fill=255)
    paint(outer, *gear)

    face = Image.new("L", (hi, hi), 0)
    _disc(ImageDraw.Draw(face), c, hi * 0.318)
    paint(face, *face_grad)

    wheel = Image.new("L", (hi, hi), 0)
    draw = ImageDraw.Draw(wheel)
    _disc(draw, c, hi * 0.262)
    _disc(draw, c, hi * 0.212, fill=0)
    spoke = hi * 0.024
    for k in range(6):
        angle = -math.pi / 2 + k * math.pi / 3
        dx, dy = math.cos(angle), math.sin(angle)
        px, py = -dy * spoke, dx * spoke
        reach = hi * 0.24
        draw.polygon([
            (c + px, c + py),
            (c - px, c - py),
            (c + dx * reach - px, c + dy * reach - py),
            (c + dx * reach + px, c + dy * reach + py),
        ], fill=255)
    _disc(draw, c, hi * 0.092)
    paint(wheel, *wheel_grad)

    hub = Image.new("L", (hi, hi), 0)
    _disc(ImageDraw.Draw(hub), c, hi * 0.042)
    paint(hub, *hub_grad)

    return canvas.resize((size, size), Image.Resampling.LANCZOS)


def _save_icon(img: Image.Image, dst: Path) -> None:
    """Write *img* as lossless WebP.

    `exact` keeps the RGB values under fully transparent pixels, so the file
    decodes to exactly the pixels it was given.
    """
    img.save(dst, "WEBP", lossless=True, quality=100, method=6, exact=True)


def _pixels_match(a: Image.Image, b: Image.Image) -> bool:
    """True when *a* and *b* have identical RGB and identical alpha."""
    a = a.convert("RGBA")
    b = b.convert("RGBA")
    if a.size != b.size:
        return False
    # RGBA->RGB drops alpha without compositing, so this compares raw color
    # even under transparent pixels; alpha is checked as its own channel.
    if ImageChops.difference(a.convert("RGB"), b.convert("RGB")).getbbox() is not None:
        return False
    return ImageChops.difference(a.getchannel("A"), b.getchannel("A")).getbbox() is None


def _convert_png(png: Path) -> Path | None:
    """Replace *png* with a lossless WebP of the same name.

    The PNG is deleted only after the WebP decodes to identical RGB and alpha.
    Returns the WebP path, or None (PNG kept, WebP removed) on a mismatch.
    """
    webp = png.with_suffix(ICON_SUFFIX)
    with Image.open(png) as src:
        original = src.convert("RGBA")
    _save_icon(original, webp)
    with Image.open(webp) as out:
        same = _pixels_match(original, out)
    if not same:
        webp.unlink(missing_ok=True)
        return None
    png.unlink()
    return webp


def _convert_pngs(directory: Path = PACK_DIR) -> int:
    pngs = sorted(directory.glob("*.png"))
    if not pngs:
        print(f"convert-png: no PNGs in {directory}")
        return 0
    before = after = 0
    failed: list[str] = []
    for png in pngs:
        size = png.stat().st_size
        webp = _convert_png(png)
        if webp is None:
            failed.append(png.name)
            continue
        before += size
        after += webp.stat().st_size
    converted = len(pngs) - len(failed)
    saved = (1 - after / before) * 100 if before else 0.0
    print(
        f"convert-png: {converted} PNGs -> lossless WebP, pixels identical "
        f"({before:,} -> {after:,} bytes, {saved:.1f}% smaller)"
    )
    if failed:
        print(f"convert-png: kept {len(failed)} PNGs whose WebP did not match: {', '.join(failed)}",
              file=sys.stderr)
        return 1
    return 0


# --- Dynamic calendar ---------------------------------------------------
#
# Lawnchair and Kvaesitso read `<calendar component=... prefix="ios18_calendar_"/>`
# and load `<prefix><day of month>` (1-31). Launchers key on the day only, so
# the App Store art's weekday is erased rather than shown wrong six days a week.

CALENDAR_DAY_ERA = "ios18"
CALENDAR_DAY_PREFIX = f"{CALENDAR_DAY_ERA}_calendar_"
CALENDAR_DAYS = range(1, 32)
CALENDAR_DAY_RE = re.compile(r"calendar_([1-9]|[12][0-9]|3[01])")
# Weekday and day number on the 1024px Apple Calendar art, with their glow and
# shadow. Each row inside it is refilled from the face just outside it.
CALENDAR_TEXT_BOX = (300, 110, 724, 900)
CALENDAR_DIGIT_HEIGHT = 440
CALENDAR_DIGIT_MAX_WIDTH = 620


def _calendar_day(name: str) -> int | None:
    match = CALENDAR_DAY_RE.fullmatch(name)
    return int(match.group(1)) if match else None


def _refill_rows(img: Image.Image, box: tuple[int, int, int, int]) -> None:
    """Replace *box* with a per-row blend of the pixels just left and right of it."""
    left, top, right, bottom = box
    px = img.load()
    width = right - left
    for y in range(top, bottom):
        a = px[left - 1, y]
        b = px[right, y]
        for x in range(left, right):
            t = (x - left + 0.5) / width
            px[x, y] = tuple(round(a[c] * (1 - t) + b[c] * t) for c in range(4))


def _render_calendar_day(base: Image.Image, day: int) -> Image.Image:
    """Draw *day* onto the Calendar art in the style of its glossy black numeral."""
    canvas = base.convert("RGBA").resize((1024, 1024), Image.Resampling.LANCZOS)
    _refill_rows(canvas, CALENDAR_TEXT_BOX)

    text = str(day)
    font = ImageFont.load_default(size=600)  # Pillow's bundled Aileron Regular
    left, top, right, bottom = font.getbbox(text, stroke_width=3)
    scale = min(CALENDAR_DIGIT_HEIGHT / (bottom - top), CALENDAR_DIGIT_MAX_WIDTH / (right - left))
    font = ImageFont.load_default(size=round(600 * scale))
    stroke = round(3 * scale)
    left, top, right, bottom = font.getbbox(text, stroke_width=stroke)
    origin = (512 - (left + right) / 2, 530 - (top + bottom) / 2)

    glyph = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(glyph).text(origin, text, font=font, fill=255, stroke_width=stroke, stroke_fill=255)

    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    shadow.putalpha(glyph.point(lambda v: v * 70 // 255))
    shadow = shadow.filter(ImageFilter.GaussianBlur(12))
    canvas.alpha_composite(shadow, (0, 10))

    rim = _column_gradient(1024, (98, 98, 104), (52, 52, 56))
    rim.putalpha(glyph)
    canvas.alpha_composite(rim)
    body_mask = glyph.filter(ImageFilter.MinFilter(9)).filter(ImageFilter.GaussianBlur(1.5))
    body = _column_gradient(1024, (40, 40, 44), (12, 12, 14))
    body.putalpha(body_mask)
    canvas.alpha_composite(body)
    return canvas


def _render_calendar_days(raw: Path, dry_run: bool = False) -> int:
    """Write `ios18_calendar_1` ... `ios18_calendar_31` from the Calendar raw art."""
    if dry_run:
        print(f"    [dry-run] would write {CALENDAR_DAY_PREFIX}1..31")
        return len(CALENDAR_DAYS)
    with Image.open(raw) as src:
        base = src.convert("RGBA")
    written = 0
    for day in CALENDAR_DAYS:
        day_raw = RAW_DIR / _raw_name(f"calendar_{day}", CALENDAR_DAY_ERA)
        _render_calendar_day(base, day).save(day_raw, "PNG")
        if _resize(day_raw, PACK_DIR / f"{CALENDAR_DAY_PREFIX}{day}{ICON_SUFFIX}", era=CALENDAR_DAY_ERA):
            written += 1
    print(f"    calendar days: wrote {written} {CALENDAR_DAY_PREFIX}N icons")
    return written


# --- Dynamic clock ------------------------------------------------------
#
# Lawnchair and Kvaesitso turn `<dynamic-clock drawable="ios18_clock_dynamic" .../>`
# into a ticking clock. res/drawable/ios18_clock_dynamic.xml is an adaptive icon
# whose foreground layers are <rotate> vector hands; its background is the App
# Store Clock face with the hands painted out, drawn here.

CLOCK_FACE_ERA = "ios18"
CLOCK_FACE_NAME = "clock_dynamic_face"
CLOCK_FACE_DRAWABLE = f"{CLOCK_FACE_ERA}_{CLOCK_FACE_NAME}"
# On the 1024px Apple Clock art the hands pivot on the center of pixel 511.5,
# the cap covers 46px around it and the numerals sit inside a 345px radius.
CLOCK_CAP_RADIUS = 46
CLOCK_NUMERAL_RADIUS = 345
# The black hands cast a soft shadow up to about 80px out; it goes with them.
CLOCK_SHADOW_BLUR = 28
# Columns sampled for each row's background, clear of the squircle rim.
CLOCK_ROW_SPAN = (120, 904)
# The second hand hides the middle of the 6, which is redrawn from the 9
# turned upside down; these are the 9's box and the corners tried for the 6.
CLOCK_NINE_BOX = (181, 460, 258, 563)
CLOCK_SIX_CORNERS = [(x, y) for x in range(463, 484) for y in range(722, 748)]
# Mirror and rotations of the square face, tried in order for each hidden pixel.
CLOCK_SYMMETRIES = (
    Image.Transpose.FLIP_LEFT_RIGHT,
    Image.Transpose.ROTATE_90,
    Image.Transpose.ROTATE_270,
    Image.Transpose.TRANSPOSE,
    Image.Transpose.TRANSVERSE,
    Image.Transpose.FLIP_TOP_BOTTOM,
    Image.Transpose.ROTATE_180,
)


def _mask(band: Image.Image, test) -> Image.Image:
    return band.point(lambda v: 255 if test(v) else 0)


def _disc_mask(radius: float, size: int = 1024) -> Image.Image:
    disc = Image.new("L", (size, size), 0)
    c = size / 2
    ImageDraw.Draw(disc).ellipse((c - radius, c - radius, c + radius, c + radius), fill=255)
    return disc


def _clock_hand_masks(img: Image.Image) -> tuple[Image.Image, Image.Image]:
    """(hands, shadow): the hands and cap with their soft edges, and the wider
    zone where the black hands' soft shadow darkens the face."""
    r, g, b, _ = img.split()
    brightest = ImageChops.lighter(ImageChops.lighter(r, g), b)
    black = _mask(brightest, lambda v: v < 60)
    orange = ImageChops.multiply(_mask(ImageChops.subtract(r, b), lambda v: v > 110),
                                 _mask(r, lambda v: v > 180))
    hands = ImageChops.lighter(black.filter(ImageFilter.MaxFilter(13)),
                               orange.filter(ImageFilter.MaxFilter(21)))
    hands = ImageChops.lighter(hands, _disc_mask(CLOCK_CAP_RADIUS))
    shadow = _mask(black.filter(ImageFilter.GaussianBlur(CLOCK_SHADOW_BLUR)), lambda v: v > 0)
    return hands, ImageChops.lighter(hands, shadow)


def _clock_row_shading(img: Image.Image, clean: Image.Image) -> list[Image.Image]:
    """Face shading per RGB band. The face is a plain top-to-bottom gradient, so
    each row's background is the median of its clean pixels away from the rim."""
    width, height = img.size
    mask = clean.get_flattened_data()
    left, right = CLOCK_ROW_SPAN
    shading = []
    for band in img.convert("RGB").split():
        data = band.get_flattened_data()
        rows: list[int | None] = []
        for y in range(height):
            start = y * width
            values = sorted(data[start + x] for x in range(left, right) if mask[start + x])
            rows.append(values[len(values) // 2] if values else None)
        known = [y for y, value in enumerate(rows) if value is not None]
        filled = [rows[min(known, key=lambda k: abs(k - y))] for y in range(height)]
        column = Image.new("L", (1, height))
        column.putdata(filled)
        shading.append(column.resize((width, height), Image.Resampling.NEAREST))
    return shading


def _shifted(src: Image.Image, src_shading: list[Image.Image],
             shading: list[Image.Image]) -> Image.Image:
    """*src* moved onto the shading of the spot it fills: src - its shading + the target's."""
    # to_shade - from_shade is added where it is positive and taken away where it is
    # negative, so only the final sum is clipped to 0..255, the same as computing
    # band - from_shade + to_shade unclipped and clipping once.
    bands = [
        ImageChops.subtract(
            ImageChops.add(band, ImageChops.subtract(to_shade, from_shade)),
            ImageChops.subtract(from_shade, to_shade),
        )
        for band, from_shade, to_shade in zip(src.convert("RGB").split(), src_shading, shading)
    ]
    return Image.merge("RGB", bands)


def _render_clock_face(base: Image.Image) -> Image.Image:
    """The Clock art with its hands and their shadow removed and the 6 completed,
    as an opaque 1024px face."""
    img = base.convert("RGBA").resize((1024, 1024), Image.Resampling.LANCZOS)
    hands, shadow = _clock_hand_masks(img)
    r, g, b, alpha = img.split()
    brightest = ImageChops.lighter(ImageChops.lighter(r, g), b)
    ink = _mask(brightest, lambda v: v < 215)
    inside = _mask(alpha, lambda v: v == 255)
    numerals = ImageChops.multiply(ImageChops.multiply(ink, _disc_mask(CLOCK_NUMERAL_RADIUS)),
                                   ImageChops.invert(hands)).filter(ImageFilter.MaxFilter(25))
    clean = ImageChops.multiply(
        ImageChops.invert(ImageChops.lighter(ink.filter(ImageFilter.MaxFilter(9)), shadow)), inside)
    shading = _clock_row_shading(img, clean)
    background = Image.merge("RGB", shading)
    unusable = ImageChops.lighter(ImageChops.lighter(shadow, numerals), ImageChops.invert(inside))

    # Pixels under the hands: the same spot on the face's mirror or a rotation.
    face = img.convert("RGB")
    original = face.copy()
    need = hands
    for op in CLOCK_SYMMETRIES:
        take = ImageChops.multiply(need, ImageChops.invert(unusable.transpose(op)))
        moved = _shifted(original.transpose(op), [s.transpose(op) for s in shading], shading)
        face.paste(moved, mask=take)
        need = ImageChops.subtract(need, take)
    face.paste(background, mask=need)

    # The shadow: plain face everywhere it fell, apart from tick and numeral ink.
    r, g, b = face.split()
    ink = _mask(ImageChops.lighter(ImageChops.lighter(r, g), b), lambda v: v < 228)
    plain = ImageChops.multiply(shadow, ImageChops.invert(ink.filter(ImageFilter.MaxFilter(5))))
    face.paste(background, mask=plain)

    # The 6: its visible halves pick where the upside-down 9 lines up.
    gray = img.convert("L")
    nine = gray.crop(CLOCK_NINE_BOX).rotate(180)
    w, h = nine.size

    def mismatch(corner: tuple[int, int]) -> float:
        box = (corner[0], corner[1], corner[0] + w, corner[1] + h)
        seen = ImageChops.invert(hands.crop(box))
        diff = ImageChops.multiply(ImageChops.difference(gray.crop(box), nine), seen)
        count = sum(v // 255 for v in seen.get_flattened_data())
        return sum(diff.get_flattened_data()) / max(1, count)

    corner = min(CLOCK_SIX_CORNERS, key=mismatch)
    six_box = (corner[0], corner[1], corner[0] + w, corner[1] + h)
    nine_rgb = original.crop(CLOCK_NINE_BOX).rotate(180)
    nine_shading = [s.crop(CLOCK_NINE_BOX).rotate(180) for s in shading]
    six_shading = [s.crop(six_box) for s in shading]
    face.paste(_shifted(nine_rgb, nine_shading, six_shading), six_box, mask=hands.crop(six_box))

    # Apple's art is an opaque square, so the face is full bleed and launchers
    # cut it to their own icon shape.
    return face.convert("RGBA")


def _render_clock_face_icon(raw: Path, dry_run: bool = False) -> int:
    """Write `ios18_clock_dynamic_face` from the Clock raw art."""
    if dry_run:
        print(f"    [dry-run] would write {CLOCK_FACE_DRAWABLE}")
        return 1
    with Image.open(raw) as src:
        base = src.convert("RGBA")
    face_raw = RAW_DIR / _raw_name(CLOCK_FACE_NAME, CLOCK_FACE_ERA)
    _render_clock_face(base).save(face_raw, "PNG")
    if not _resize(face_raw, PACK_DIR / f"{CLOCK_FACE_DRAWABLE}{ICON_SUFFIX}", era=CLOCK_FACE_ERA):
        return 0
    print(f"    clock face: wrote {CLOCK_FACE_DRAWABLE}")
    return 1


def _resize(src: Path, dst: Path, size: int = 192, era: str = "tp") -> bool:
    try:
        img = Image.open(src).convert("RGBA")
        if era == "ios26_lg":
            img = _liquid_glass_transform(img, size)
        elif era == "ios27":
            img = _ios27_glass_transform(img, size)
        else:
            img = img.resize((size, size), Image.Resampling.LANCZOS)
            img = _apply_era_grade(img, era)
        _save_icon(img, dst)
        return True
    except (OSError, ValueError) as exc:
        print(f"    resize failed: {exc}", file=sys.stderr)
        return False


def _split_drawable_name(drawable: str) -> tuple[str, str]:
    if drawable.startswith("ios26_lg_"):
        return "ios26_lg", drawable.removeprefix("ios26_lg_")
    if drawable.startswith("ios27_"):
        return "ios27", drawable.removeprefix("ios27_")
    for appearance in APPEARANCE_SETS:
        if drawable.startswith(f"{appearance}_"):
            return appearance, drawable.removeprefix(f"{appearance}_")
    if drawable.startswith("tp_"):
        return "tp", drawable.removeprefix("tp_")
    for era in ERAS:
        prefix = f"{era}_"
        if drawable.startswith(prefix):
            return era, drawable.removeprefix(prefix)
    return "", drawable


def _source_role(name: str, era: str) -> str:
    if era == "tp":
        return "third_party_exact"
    if _calendar_day(name):
        return "calendar_day_variant"
    if name == CLOCK_FACE_NAME:
        return "dynamic_clock_face"
    if name in GENERATED_ICONS:
        return "generated_era_variant"
    if name in APPLE_APP_IDS:
        return "apple_stock_era_variant"
    if name in ERA_APP_VARIANTS:
        return "third_party_era_variant"
    return "unknown"


@functools.cache
def _drawable_aliases() -> dict[str, str]:
    scripts = str(SCRIPT_DIR / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    import vector_aliases

    return vector_aliases.load(DRAWABLE_DIR)


def _mono_source(name: str) -> str:
    """Repo path of the vector behind `<name>_mono`, which is usually an alias for a shared shape."""
    target = _drawable_aliases().get(f"{name}_mono", f"{name}_mono")
    return (DRAWABLE_DIR / f"{target}.xml").relative_to(SCRIPT_DIR).as_posix()


def _transform_record(era: str, name: str = "") -> dict[str, object]:
    grade = ERA_GRADES.get(era, ERA_GRADES["tp"])
    record: dict[str, object] = {
        "era": era,
        "resize": "192x192 Lanczos",
        "color_grade": {
            "saturation": grade[0],
            "contrast": grade[1],
            "brightness": grade[2],
        },
        "liquid_glass_material": era in GLASS_ERAS,
        "output_format": "WEBP lossless",
    }
    if era == "ios27":
        record["glass_variant"] = "iOS 27: darkened edge, brighter specular rim, stronger diffusion"
    if era in APPEARANCE_SETS:
        # Drawn from a shipped icon or glyph, which carries its era's grade.
        base_era = "ios26_lg" if era.startswith("ios26") else "ios18"
        record["color_grade"] = dict(zip(("saturation", "contrast", "brightness"), ERA_GRADES[base_era]))
        record["appearance"] = APPEARANCE_SETS[era]
        record["drawn_by"] = "scripts/gen_appearances.py"
        source = f"app/src/main/res/drawable-xxxhdpi/ios18_{name}{ICON_SUFFIX}"
        if era != "ios18dark":
            source = _mono_source(f"{base_era}_{name}")
        if era.endswith("tint"):
            record["tint"] = "#{:02X}{:02X}{:02X}".format(*APPEARANCE_TINT)
        record["drawn_from"] = source
    day = _calendar_day(name)
    if day:
        record["calendar_day"] = day
        record["calendar_render"] = "weekday erased, day drawn in Pillow's bundled Aileron"
    if name == CLOCK_FACE_NAME:
        record["clock_render"] = (
            "hands and their shadow painted out from the face's mirror and rotations, "
            "6 completed from the 9"
        )
    return record


def _raw_name(name: str, era: str) -> str:
    day = _calendar_day(name)
    if day:
        return f"calendar_day_{day}_1024.png"
    if name == CLOCK_FACE_NAME:
        return f"{CLOCK_FACE_NAME}_1024.png"
    if era == "tp":
        return f"tp_{name}_1024.png"
    if era in GLASS_ERAS and name in GENERATED_ICONS:
        return f"{name}_lg_1024.png"
    return f"{name}_1024.png"


def _provenance_entry(path: Path) -> dict[str, object]:
    drawable = path.stem
    era, name = _split_drawable_name(drawable)
    rel_path = path.relative_to(SCRIPT_DIR).as_posix()
    raw_path = (RAW_DIR / _raw_name(name, era)).relative_to(SCRIPT_DIR).as_posix()
    # Calendar days and the clock face are drawn from Apple's art, so they cite it.
    source = "calendar" if _calendar_day(name) else "clock" if name == CLOCK_FACE_NAME else name
    return {
        "file": rel_path,
        "sha256": _sha256_file(path),
        "provider": _source_provider(source),
        "source_url": _source_api_url(source),
        "source_query": _source_query(source),
        "source_name": source,
        "source_role": _source_role(name, era),
        "raw_artifact": raw_path,
        "license_note": GENERATED_LICENSE_NOTE if source in GENERATED_ICONS else LICENSE_NOTE,
        "transform": _transform_record(era, name),
    }


def _pack_icon_paths() -> list[Path]:
    """Shipped era and third-party icons (WebP, or a not yet converted PNG)."""
    return sorted(
        path for path in PACK_DIR.iterdir()
        if path.is_file()
        and path.suffix.lower() in RASTER_SUFFIXES
        and path.stem.startswith(("ios", "tp_"))
    )


def _provenance_manifest() -> dict[str, object]:
    entries = {path.stem: _provenance_entry(path) for path in _pack_icon_paths()}
    return {
        "schema_version": 1,
        "project": "iOSIconPack",
        "entry_count": len(entries),
        "entries": entries,
    }


def _write_provenance_manifest() -> None:
    manifest = _provenance_manifest()
    PROVENANCE_JSON.parent.mkdir(parents=True, exist_ok=True)
    with PROVENANCE_JSON.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    print(f"provenance: wrote {manifest['entry_count']} records to {PROVENANCE_JSON.relative_to(SCRIPT_DIR)}")


def _provenance_check() -> int:
    expected = json.dumps(_provenance_manifest(), indent=2, sort_keys=True) + "\n"
    try:
        actual = PROVENANCE_JSON.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"provenance: missing {PROVENANCE_JSON.relative_to(SCRIPT_DIR)} ({exc})", file=sys.stderr)
        return 1
    if actual != expected:
        print(
            "provenance: manifest is stale; run `python3 fetch_icons.py --write-provenance`",
            file=sys.stderr,
        )
        return 1
    count = len(_provenance_manifest()["entries"])  # type: ignore[arg-type]
    print(f"provenance: OK ({count} records)")
    return 0


def _process(name: str, icon_url: str | None, prefix: str, dry_run: bool,
             cache: dict[str, str] | None = None) -> bool:
    """Write one era variant; *icon_url* None means the raw is already local."""
    raw = RAW_DIR / f"{name}_1024.png"
    pack = PACK_DIR / f"{prefix}_{name}{ICON_SUFFIX}"
    if dry_run:
        print(f"    [dry-run] would write {pack.relative_to(SCRIPT_DIR)}")
        return True
    if icon_url is not None and not _fetch_raw(raw, icon_url, cache):
        return False
    era_key = prefix if prefix in ERA_GRADES else "tp"
    return _resize(raw, pack, era=era_key)


def _process_era_variants(
    name: str,
    icon_url: str | None,
    eras: tuple[str, ...],
    glass_eras: tuple[str, ...],
    dry_run: bool,
    cache: dict[str, str] | None,
) -> int:
    processed = 0
    for prefix in eras:
        if _process(name, icon_url, prefix, dry_run, cache):
            processed += 1
    if name in LIQUID_GLASS_SUBSET:
        for prefix in glass_eras:
            if _process(name, icon_url, prefix, dry_run, cache):
                processed += 1
    return processed


def _appfilter_components(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    try:
        tree = ET.parse(path)
    except ET.ParseError:
        return {}
    mapping: dict[str, str] = {}
    for item in tree.getroot().findall("item"):
        drawable = item.get("drawable")
        component = item.get("component")
        if drawable and component:
            mapping[drawable] = component
    return mapping


def _validate(only: set[str] | None = None) -> int:
    """Report icons that live on disk without a corresponding appfilter entry."""
    disk = {p.stem for p in _pack_icon_paths()}
    if only:
        disk = {s for s in disk if any(s.endswith(n) for n in only)}
    mapped = set(_appfilter_components(APPFILTER_XML).keys())
    dead = sorted(disk - mapped)
    if not dead:
        print(f"validate: OK — {len(disk)} icons, all mapped in appfilter.xml")
        return 0
    print(f"validate: {len(dead)} icons without appfilter mapping:")
    for name in dead:
        print(f"  - {name}")
    return 1


# --- CLI ----------------------------------------------------------------

def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", help="Comma-separated icon names to process")
    parser.add_argument("--tp-only", action="store_true", help="Fetch only third-party apps")
    parser.add_argument(
        "--era", action="append", choices=list(ERAS) + list(GLASS_ERAS),
        help="Limit Apple-stock fetch to specific era(s); repeatable",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print the plan; don't write files")
    parser.add_argument("--validate", action="store_true",
                        help="Report icons without appfilter entries and exit")
    parser.add_argument("--list", action="store_true",
                        help="List all known icon names and exit")
    parser.add_argument("--write-provenance", action="store_true",
                        help="Refresh app/src/main/assets/icon_provenance.json and exit")
    parser.add_argument("--provenance-check", action="store_true",
                        help="Verify icon provenance JSON matches shipped icons and exit")
    parser.add_argument("--calendar-days", action="store_true",
                        help="Redraw ios18_calendar_1..31 from icons_raw/calendar_1024.png, "
                             "refresh provenance and exit")
    parser.add_argument("--clock-face", action="store_true",
                        help="Redraw ios18_clock_dynamic_face from icons_raw/clock_1024.png, "
                             "refresh provenance and exit")
    parser.add_argument("--convert-png", action="store_true",
                        help="Convert PNGs in drawable-xxxhdpi to pixel-identical lossless WebP, "
                             "refresh provenance and exit")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    only_names: set[str] | None = (
        {n.strip() for n in args.only.split(",") if n.strip()}
        if args.only else None
    )

    if args.validate:
        return _validate(only_names)

    if args.write_provenance:
        _write_provenance_manifest()
        return 0

    if args.provenance_check:
        return _provenance_check()

    if args.calendar_days:
        written = _render_calendar_days(RAW_DIR / "calendar_1024.png")
        _write_provenance_manifest()
        return 0 if written == len(CALENDAR_DAYS) else 1

    if args.clock_face:
        written = _render_clock_face_icon(RAW_DIR / "clock_1024.png")
        _write_provenance_manifest()
        return 0 if written else 1

    if args.convert_png:
        status = _convert_pngs()
        _write_provenance_manifest()
        return status

    if args.list:
        print("Apple stock apps:")
        for name in sorted(APPLE_APP_IDS):
            print(f"  {name}")
        print("\nGenerated art:")
        for name in GENERATED_ICONS:
            print(f"  {name}")
        print("\nPer-era app variants:")
        for name in sorted(ERA_APP_VARIANTS):
            print(f"  {name}")
        print("\nThird-party apps:")
        for name in sorted(THIRD_PARTY):
            print(f"  tp_{name}")
        return 0

    eras = tuple(era for era in args.era if era not in GLASS_ERAS) if args.era else ERAS
    glass_eras = tuple(era for era in GLASS_ERAS if args.era is None or era in args.era)

    cache = _load_cache() if not args.dry_run else None
    success = 0
    failed: list[str] = []

    if not args.tp_only:
        print("--- Apple Stock Apps ---")
        for name, app_id in APPLE_APP_IDS.items():
            if only_names and name not in only_names:
                continue
            print(f"[{name}] lookup id={app_id}")
            icon_url = _icon_by_id(app_id)
            if not icon_url:
                failed.append(name)
                print(f"    SKIPPED")
                continue
            success += _process_era_variants(
                name, icon_url, eras, glass_eras, args.dry_run, cache
            )
            if name == "calendar" and CALENDAR_DAY_ERA in eras:
                success += _render_calendar_days(RAW_DIR / "calendar_1024.png", args.dry_run)
            if name == "clock" and CLOCK_FACE_ERA in eras:
                success += _render_clock_face_icon(RAW_DIR / "clock_1024.png", args.dry_run)
            time.sleep(0.3)

        for name in GENERATED_ICONS:
            if only_names and name not in only_names:
                continue
            print(f"[{name}] generated")
            if not args.dry_run:
                _render_settings_art().save(RAW_DIR / f"{name}_1024.png", "PNG")
            success += _process_era_variants(
                name, None, eras, (), args.dry_run, cache
            )
            for glass_era in glass_eras:
                lg_pack = PACK_DIR / f"{glass_era}_{name}{ICON_SUFFIX}"
                if args.dry_run:
                    print(f"    [dry-run] would write {lg_pack.relative_to(SCRIPT_DIR)}")
                    success += 1
                    continue
                lg_raw = RAW_DIR / _raw_name(name, glass_era)
                _render_settings_art(style="glass").save(lg_raw, "PNG")
                if _resize(lg_raw, lg_pack, era=glass_era):
                    success += 1
                else:
                    failed.append(lg_pack.stem)

        print("\n--- Per-Era App Variants ---")
        for name, bundle_id in ERA_APP_VARIANTS.items():
            if only_names and name not in only_names:
                continue
            print(f"[{name}] bundle={bundle_id}")
            icon_url = _icon_by_bundle(bundle_id)
            if not icon_url:
                failed.append(name)
                print("    SKIPPED")
                continue
            success += _process_era_variants(
                name, icon_url, eras, glass_eras, args.dry_run, cache
            )
            time.sleep(0.3)

    if args.tp_only or not args.era:
        print("\n--- Third-Party Apps ---")
        for name, bundle_id in THIRD_PARTY.items():
            if only_names and name not in only_names:
                continue
            print(f"[{name}] bundle={bundle_id}")
            icon_url = _icon_by_bundle(bundle_id)
            if not icon_url:
                failed.append(f"tp_{name}")
                print(f"    SKIPPED")
                continue
            raw = RAW_DIR / f"tp_{name}_1024.png"
            pack = PACK_DIR / f"tp_{name}{ICON_SUFFIX}"
            if args.dry_run:
                print(f"    [dry-run] would write {pack.relative_to(SCRIPT_DIR)}")
                success += 1
            else:
                if _fetch_raw(raw, icon_url, cache) and _resize(raw, pack, era="tp"):
                    success += 1
                else:
                    failed.append(f"tp_{name}")
            time.sleep(0.3)

    if cache is not None:
        _save_cache(cache)
    if not args.dry_run:
        _write_provenance_manifest()

    print("\n" + "=" * 60)
    print(f"{'DRY-RUN: ' if args.dry_run else ''}DONE: {success} icons processed")
    if failed:
        print(f"FAILED ({len(failed)}): {', '.join(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
