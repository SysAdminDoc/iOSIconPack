"""Release metadata, publish checks, preflight, dependency audits and toolchain
upgrade rehearsals."""

from __future__ import annotations

import argparse
import concurrent.futures
import importlib.metadata
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from .audits import (
    cmd_launcher_compat_check,
    cmd_localization_check,
    cmd_preview_regression,
)
from .common import (
    PREVIEW_REGRESSION_BASELINE,
    REPO_ROOT,
    RES_XML,
    _display_path,
    _fetch_text,
    _format_bytes,
    _github_json,
    _print_bullets,
    _read,
    _repo_relative_path,
    _required_match,
    _write,
)

MYAPP_KT = REPO_ROOT / "buildSrc/src/main/java/MyApp.kt"
VERSIONS_KT = REPO_ROOT / "buildSrc/src/main/java/Versions.kt"
REQUIREMENTS_TXT = REPO_ROOT / "requirements.txt"
GRADLE_WRAPPER_PROPERTIES = REPO_ROOT / "gradle/wrapper/gradle-wrapper.properties"
README_MD = REPO_ROOT / "README.md"
FDROID_METADATA = REPO_ROOT / "fdroid/metadata/com.sysadmindoc.iosicons.yml"
CHANGELOG_XML = RES_XML / "changelog.xml"
CLAUDE_MD = REPO_ROOT / "CLAUDE.md"
ROADMAP_BLOCKED_MD = REPO_ROOT / "Roadmap_Blocked.md"
DEV_KEYSTORE = REPO_ROOT / "iosicons.jks"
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


def _gradle_wrapper() -> Path:
    return REPO_ROOT / ("gradlew.bat" if os.name == "nt" else "gradlew")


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
