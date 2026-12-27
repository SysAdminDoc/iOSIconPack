#!/usr/bin/env python3
"""Ship Blueprint's launcher logos as lossless WebP instead of PNG.

Blueprint's AAR carries its Apply-screen launcher logos as nodpi PNGs, and the
APK stores PNGs uncompressed. app/src/main/res-blueprint/drawable-nodpi holds a
pixel-identical lossless WebP of each one under the same name, which overrides
the library's PNG and saves about 240 KiB. drawer_header.xml there replaces
Blueprint's 269 KiB drawer photo: the pack uses bottom navigation, so the drawer
it belongs to never opens.

Run this again after changing Versions.blueprint, once Gradle has downloaded the
new AAR:

  python scripts/gen_blueprint_webp.py           # rewrite the WebPs from the AAR
  python scripts/gen_blueprint_webp.py --check   # fail if they drifted from it
"""
from __future__ import annotations

import argparse
import io
import os
import re
import sys
import zipfile
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    print(
        "gen_blueprint_webp.py: Pillow is required. Install with:\n"
        "  python -m pip install -r requirements.txt",
        file=sys.stderr,
    )
    sys.exit(1)


REPO_ROOT = Path(__file__).resolve().parents[1]
VERSIONS_KT = REPO_ROOT / "buildSrc/src/main/java/Versions.kt"
OUT_DIR = REPO_ROOT / "app/src/main/res-blueprint/drawable-nodpi"
# Replaced by a plain color drawable rather than converted (see the docstring).
REPLACED = {"drawer_header"}
KEPT_FILES = {"drawer_header.xml"}
PNG_RE = re.compile(r"^res/drawable-nodpi(?:-v\d+)?/([a-z0-9_]+)\.png$")


def blueprint_version() -> str:
    match = re.search(r'blueprint\s*=\s*"([^"]+)"', VERSIONS_KT.read_text(encoding="utf-8"))
    if not match:
        raise SystemExit(f"gen_blueprint_webp.py: no Blueprint version in {VERSIONS_KT}")
    return match.group(1)


def find_aar(version: str) -> Path | None:
    gradle_home = Path(os.environ.get("GRADLE_USER_HOME", Path.home() / ".gradle"))
    folder = gradle_home / "caches/modules-2/files-2.1/dev.jahir/Blueprint" / version
    hits = sorted(folder.glob(f"*/Blueprint-{version}.aar"))
    return hits[0] if hits else None


def logos(aar: Path) -> dict[str, Image.Image]:
    images: dict[str, Image.Image] = {}
    with zipfile.ZipFile(aar) as archive:
        for name in archive.namelist():
            match = PNG_RE.match(name)
            if match and match.group(1) not in REPLACED:
                image = Image.open(io.BytesIO(archive.read(name)))
                image.load()
                images[match.group(1)] = image.convert("RGBA")
    return images


def encode(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, "WEBP", lossless=True, quality=100, method=6, exact=True)
    return buffer.getvalue()


def write(images: dict[str, Image.Image]) -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for name, image in sorted(images.items()):
        (OUT_DIR / f"{name}.webp").write_bytes(encode(image))
    stale = [p for p in OUT_DIR.iterdir() if p.name not in KEPT_FILES and p.stem not in images]
    for path in stale:
        path.unlink()
    print(f"gen_blueprint_webp: wrote {len(images)} WebP(s), removed {len(stale)} stale file(s)")
    return 0


def check(images: dict[str, Image.Image]) -> int:
    problems: list[str] = []
    for name in KEPT_FILES:
        if not (OUT_DIR / name).exists():
            problems.append(f"missing {name}")
    for name, image in sorted(images.items()):
        path = OUT_DIR / f"{name}.webp"
        if not path.exists():
            problems.append(f"missing {path.name}")
            continue
        with Image.open(path) as shipped:
            if shipped.convert("RGBA").tobytes() != image.tobytes() or shipped.size != image.size:
                problems.append(f"{path.name} differs from Blueprint's {name}.png")
    if OUT_DIR.exists():
        for path in sorted(OUT_DIR.iterdir()):
            if path.name not in KEPT_FILES and path.stem not in images:
                problems.append(f"{path.name} has no PNG in Blueprint's AAR")
    if problems:
        print("gen_blueprint_webp: FAIL (run python scripts/gen_blueprint_webp.py)", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1
    print(f"gen_blueprint_webp: OK ({len(images)} launcher logos match Blueprint's PNGs)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="Fail if the WebPs drifted from the AAR")
    parser.add_argument("--aar", type=Path, help="Blueprint AAR to read instead of the Gradle cache's")
    args = parser.parse_args(argv)

    version = blueprint_version()
    aar = args.aar or find_aar(version)
    if aar is None:
        message = f"gen_blueprint_webp: Blueprint {version} AAR is not in the Gradle cache; build the app once"
        if args.check:
            print(f"{message}. Skipped.")
            return 0
        print(message, file=sys.stderr)
        return 1
    images = logos(aar)
    if not images:
        print(f"gen_blueprint_webp: no nodpi PNGs found in {aar}", file=sys.stderr)
        return 1
    return check(images) if args.check else write(images)


if __name__ == "__main__":
    sys.exit(main())
