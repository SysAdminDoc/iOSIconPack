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
  docs-visual-smoke  Render docs pages across viewports/themes, test controls and label contrast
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

from .appfilter import (
    cmd_add,
    cmd_link,
    cmd_placeholder,
    cmd_rebuild,
    cmd_remove,
    cmd_stats,
    cmd_sync,
    cmd_wallpaper_generate,
    cmd_widget_export,
)
from .audits import (
    cmd_docs_visual_smoke,
    cmd_icon_quality_audit,
    cmd_launcher_compat_check,
    cmd_localization_check,
    cmd_preview_regression,
    cmd_pseudo_locale_check,
    cmd_style_prototypes,
)
from .common import (
    GITHUB_REPO,
    ICON_QUALITY_CORNER_OPAQUE_PX,
    ICON_QUALITY_LOW_ALPHA_COVERAGE,
    ICON_QUALITY_SOURCE_MIN_PX,
    ICON_QUALITY_SQUIRCLE_LEAK_RATIO,
    ICON_QUALITY_WEAK_CONTRAST_RATIO,
    PREVIEW_REGRESSION_BASELINE,
    REPO_ROOT,
    _display_path,
)
from .release import (
    PREFLIGHT_DEVICE_TASK,
    cmd_check,
    cmd_dependency_audit,
    cmd_developer_verification_check,
    cmd_maven_provenance_check,
    cmd_preflight,
    cmd_publish_check,
    cmd_release_channel_check,
    cmd_release_check,
    cmd_toolchain_upgrade_rehearsal,
)
from .requests import (
    cmd_coverage_gap,
    cmd_package_inventory_import,
    cmd_request_audit,
    cmd_request_zip_import,
)

RELEASE_CHANNEL_STATUS = REPO_ROOT / "docs/release-channel.json"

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
        help="Render docs pages across desktop/mobile and dark/light themes, exercise controls and measure era-label contrast",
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
