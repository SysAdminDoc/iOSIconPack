# Roadmap: v1.2.7, updated 2026-12-24

Actionable work only. Completed work is recorded in CHANGELOG.md. Operator-gated items are kept in the local Roadmap_Blocked.md notes.

## Research-Driven Additions

Evidence for every item is in RESEARCH.md (2026-12-24). Every item from that pass has shipped; CHANGELOG.md lists them under Unreleased.

Items below come from the 2026-12-27 pass. Evidence for each is in RESEARCH.md (2026-12-27).

### P0

- [ ] P0 — Mark the sets no release ships yet on the gallery and in the README
  Why: Pages serves master, so the gallery and README show five sets (285 icons) that v1.2.7 doesn't contain. People who install from the README link don't get them.
  Evidence: `git ls-tree v1.2.7` has 0 `ios27_` files. `docs/index.html` shows 57 icons each for iOS 27, iOS 18 Dark, iOS 18 Tinted, iOS 26 Clear and iOS 26 Tinted. The README says "seven visual eras". `gen_gallery.py` `_release_channel_notice()` only checks `release-channel.json`. RESEARCH.md Executive Summary 1.
  Touches: scripts/gen_gallery.py, docs/index.html (generated), README.md, tests/test_docs_visual_smoke.py or a new gallery test
  Acceptance: The gallery labels every set or icon missing from the latest release tag as "In the next release". The label is computed from the tag's tree, not kept by hand. The README says which looks the current release has. `gen_gallery.py --check` fails when the labels are stale. A test covers a set that exists on master but not in the tag.
  Complexity: M

### P1

- [ ] P1 — Grant read access explicitly when sharing the request ZIP
  Why: Android 18 stops granting it automatically for ACTION_SEND, so the mail app couldn't open the attached request ZIP.
  Evidence: developer.android.com Android 17 behavior-changes-all, "Restrict implicit URI grants". Blueprint's `EmailBuilder` (javap) puts the ZIP in EXTRA_STREAM without FLAG_GRANT_READ_URI_PERMISSION and grants the URI only to the chooser.
  Touches: app/src/main/kotlin/com/sysadmindoc/iosicons/MainActivity.kt (the `startActivity` rewrite), a JVM test beside LauncherIntentsTest
  Acceptance: Chooser and SEND intents that carry a content URI from the pack's FileProvider get FLAG_GRANT_READ_URI_PERMISSION before they start. A debug build with StrictMode `detectImplicitUriPermissionGrant()` logs no violation when sending a request on an API 36 emulator. A unit test covers the rewrite.
  Complexity: S

- [ ] P1 — Show the pack's credits on the About screen
  Why: Frames hides every designer credit unless five arrays have the same length, so the screen says "listed above" over an empty list.
  Evidence: `about_setup.xml` has 2 titles, 2 descriptions and 2 links, empty photos and no `credits_buttons`. Frames 3.8.0 `AboutActivity.getDesignerAboutItems` compares the lengths (javap). The emulator's About screen shows no pack credits.
  Touches: app/src/main/res/values/about_setup.xml, scripts/icontool_lib/audits.py (new check)
  Acceptance: About lists the SysAdminDoc and Blueprint entries on an emulator. `icontool check` fails when the five `credits_*` arrays differ in length.
  Complexity: S

- [ ] P1 — Tell Lawnchair 16 users to put the pack first among themed icon sources
  Why: By default, Lawnchair 16 prefers an app's own monochrome icon over the pack's monochrome layer.
  Evidence: Lawnchair PR #7701 (merged 2026-12-18) sets the default order to "Supported apps", then "Themed icon pack", with `pref_prioritizeThemedIconSource` false. It shipped in 16 Beta 1 (2026-12-23). The README only says to pick the pack as the source.
  Touches: README.md, app/src/main/res/values/strings.xml (`launcher_apply_lawnchair_notice`)
  Acceptance: The README and the Lawnchair apply notice tell Lawnchair 16 users to move "Themed icon pack" above "Supported apps". The steps are checked against a Lawnchair 16 build on an emulator.
  Complexity: S

- [ ] P1 — List every look on the request form and fix CONTRIBUTING's era text
  Why: The form offers 6 of the 11 sets, and CONTRIBUTING still describes six generations.
  Evidence: The `.github/ISSUE_TEMPLATE/icon-request.yml` dropdown has no iOS 27, Dark, Tinted or Clear option. CONTRIBUTING.md says "six icon generations" and "10 icons have LG variants". `test_icon_request_intake.py` checks labels and source options only.
  Touches: .github/ISSUE_TEMPLATE/icon-request.yml, CONTRIBUTING.md, tests/test_icon_request_intake.py, scripts/icontool_lib/requests.py (if it parses look names)
  Acceptance: The dropdown lists all 11 sets. A test fails when the dropdown and the catalog's set list differ. CONTRIBUTING's counts match the catalog.
  Complexity: S

- [ ] P1 — Merge duplicate glyph and monochrome vectors
  Why: 1,304 vector files hold 53 shapes each for glyph and mono. They use most of the 0.76 MiB left under the APK budget, repeat each glyph 11 times in the Glyph category, and make the home counts disagree.
  Evidence: Hashing `pathData` gives 53 distinct shapes for each layer, and era copies differ only in a comment. The release APK stores 1,229 resource XML entries that are byte-for-byte copies of other entries (0.65 MiB compressed). The release APK is 12.24 MiB against a 13.0 MiB budget. The home summary says "1279 icons" and the card says "Browse 652 Icons".
  Touches: scripts/gen_monochrome.py, scripts/gen_glyph_variants.py, scripts/icontool_lib/appfilter.py (rebuild), app/src/main/res/drawable/, app/src/main/res/values/ (aliases), app/src/main/res/xml/drawable.xml, app/src/main/assets/drawable.xml, app/src/main/res/xml/grayscale_icon_map.xml, app/src/main/res/values/home_setup.xml, README.md
  Acceptance: One vector exists per distinct shape. Every old `glyph_*` and `*_mono` name still resolves through an alias, so saved launcher picks and the grayscale map keep working. The Glyph category lists each shape once. The home summary and the Browse card agree. The release APK shrinks by at least 0.5 MiB. `icontool check` and `preflight` pass.
  Complexity: M

- [ ] P1 — Make glyphs readable in the light theme
  Why: White glyphs disappear on the light dashboard background.
  Evidence: On an API 36 emulator, Appearance → Light leaves the Glyph category nearly invisible. Blueprint has no per-category background. iOS 26 Clear needed the same kind of fix.
  Touches: scripts/gen_glyph_variants.py (border stroke), app/src/main/res/drawable/glyph_*, tests/test_tint_contrast.py
  Acceptance: Every glyph meets 3:1 non-text contrast against both the dark and the light dashboard background, enforced by a test. Screenshots of the Glyph category in both themes are attached to the change. Easiest after the vector merge.
  Complexity: S

### P2

- [ ] P2 — Give `iconback_tile` transparent corners
  Why: Lawnchair PR #7697 and KISS draw `iconback` without shaping it. The opaque square tile would show as a white square behind unmapped apps.
  Evidence: `iconback_tile.webp` is 192×192 and fully opaque (pixel probe). Lawnchair PR #7697 (open since 2026-12-15) layers iconback, the scaled icon, iconmask and iconupon. `iconmask_squircle.webp` is 46.1% opaque.
  Touches: scripts/gen_fallback_icons.py, app/src/main/res/drawable-nodpi/iconback_tile.webp, scripts/preview_regression_baseline.json
  Acceptance: Tile pixels outside the squircle have alpha 0. Kvaesitso's fallback rendering on an emulator is unchanged. The preview regression baseline is updated.
  Complexity: S

- [ ] P2 — Add Nova keyword components for phone makers' system apps
  Why: One row per keyword themes each phone maker's own dialer, messages, camera, browser and other system apps.
  Evidence: The teslacoil/Example_NovaTheme README lists `:BROWSER`, `:CALCULATOR`, `:CALENDAR`, `:CAMERA`, `:CLOCK`, `:CONTACTS`, `:EMAIL`, `:GALLERY`, `:PHONE` and `:SMS`. The Arcticons appfilter uses 12 keywords, and this pack uses 0. HomeTint applies keyword icons in Pixel Launcher.
  Touches: app/src/main/res/xml/appfilter.xml, app/src/main/assets/appfilter.xml, scripts/validate_appfilter.py, scripts/icontool_lib/appfilter.py, tests/test_validate_appfilter.py
  Acceptance: The appfilter maps each keyword to existing iOS 18 art. The validator accepts the known keywords, rejects unknown ones and leaves them out of the grayscale map and coverage counts. Checked in a launcher that reads keywords (Needs live validation).
  Complexity: S

- [ ] P2 — Register Motorola's icon-pack action
  Why: Moto Launcher finds packs through its own action, and the pack doesn't declare it.
  Evidence: The merged manifest lists `com.motorola.launcher3` under `<queries>` but has no `com.motorola.launcher.ACTION_ICON_PACK`. CandyBar's manifest declares it. On Blueprint #336, the Blueprint maintainer (2026-10-11) blamed "icon packs that are missing configuration files".
  Touches: app/src/main/AndroidManifest.xml
  Acceptance: The merged release manifest carries the action. `adb shell cmd package query-activities -a com.motorola.launcher.ACTION_ICON_PACK` lists the pack on an emulator.
  Complexity: S

- [ ] P2 — Unit-test the other nine apply targets
  Why: Only Lawnchair's intent building has tests. Niagara, Smart, Action, OnePlus, Projectivy, ADW, Apex, Nova and Samsung have none.
  Evidence: `LauncherApplyActivity.APPLY_TARGETS` is a private companion map, and `LauncherIntentsTest` covers Lawnchair only.
  Touches: app/src/main/kotlin/com/sysadmindoc/iosicons/LauncherApplyActivity.kt, app/src/test/kotlin/com/sysadmindoc/iosicons/
  Acceptance: A JVM test checks each target's action, package, extras and fallback.
  Complexity: S

- [ ] P2 — Send users without Lawnchair to Lawnchair's releases page
  Why: The fallback opens `market://details?id=app.lawnchair`, which is the package of Lawnchair's GitHub build.
  Evidence: In `LauncherApplyActivity`, the Lawnchair target sets `fallbackPackage = "app.lawnchair"`. In Lawnchair's build.gradle, the github flavor uses `app.lawnchair` and the other flavors use `.play` and `.nightly`. `LauncherIntents.LAWNCHAIR_PACKAGES` already detects all three when Lawnchair is installed.
  Touches: app/src/main/kotlin/com/sysadmindoc/iosicons/LauncherApplyActivity.kt, its test
  Acceptance: With no Lawnchair installed, the card opens https://github.com/LawnchairLauncher/lawnchair/releases, and a test covers it.
  Complexity: S

- [ ] P2 — Reproduce Blueprint #340 on Android 13
  Why: An upstream report says Blueprint 2.6.0, the dashboard this pack ships, crashes in R8 builds when a second icon category is opened.
  Evidence: Blueprint #340 (2026-11-17, open, no maintainer reply) shows an NPE in `IconsCategoryActivity` `getParcelableExtra` on Android 13. Not reproduced with a minified release build on an API 36 emulator.
  Touches: app/proguard-rules.pro (only if it reproduces)
  Acceptance: A release build on an API 33 emulator opens two categories in a row without crashing. If it crashes, a keep rule fixes it and the finding goes to the upstream issue.
  Complexity: S

- [ ] P2 — Add Apple stock-app icons for their Android counterparts
  Why: Contacts, Reminders, Voice Memos, Podcasts, Books, Home, Find My, TV, Fitness and Translate have no art. On the emulator, Contacts showed the Phone icon.
  Evidence: Compare on an emulator matched 15 of 21 apps, with Contacts mapped to `ios18_phone`. Apple's lookup API resolves each app by bundle ID (for example `com.apple.MobileAddressBook`, 1069512615). APK headroom is 0.76 MiB.
  Touches: fetch_icons.py, icon provenance data, app/src/main/res/drawable-xxxhdpi/, app/src/main/res/xml/appfilter.xml, app/src/main/res/xml/drawable.xml, README.md counts
  Acceptance: Each new app has art in all 11 sets with provenance entries and maps to the common Android equivalents. The APK stays under 13.0 MiB and `icontool check` passes. Comes after the vector merge.
  Complexity: L

### P3

- [ ] P3 — Support a launcher-neutral one-tap apply intent
  Why: Kvaesitso's maintainer asked for one open apply intent instead of launcher-specific ones, and invited a PR.
  Evidence: Kvaesitso #2135 (maintainer reply 2026-12-23) suggests `iconpack.intent.action.APPLY_ICON_PACK` with a `packageName` extra. The same proposal is KISS #2916.
  Touches: app/src/main/AndroidManifest.xml (`<queries>` intent), app/src/main/kotlin/com/sysadmindoc/iosicons/LauncherApplyActivity.kt, app/src/main/res/values/home_setup.xml
  Acceptance: Once a launcher ships the intent, the pack finds it with `queryIntentActivities` and offers a one-tap apply card for it. Nothing ships before that.
  Complexity: S

- [ ] P3 — List the apps the pack doesn't cover in Compare
  Why: Compare counts uncovered apps but doesn't name them, so people can't tell what to request.
  Evidence: On an emulator, Compare showed "15 of your 21 apps" and listed only the covered ones (`ShapePreviewActivity`).
  Touches: app/src/main/kotlin/com/sysadmindoc/iosicons/ShapePreviewActivity.kt, app/src/main/res/values/strings.xml
  Acceptance: Compare lists uncovered launcher apps by label, with an action that starts an icon request for them. It works offline.
  Complexity: M

- [ ] P3 — Check the request link in the GitHub Android app
  Why: Another pack found that the GitHub Android app ignores issue-form query parameters and opens a blank issue.
  Evidence: notion-glass-icons v1.1.4 changelog (2026-12-25). The home card links to `issues/new?template=icon-request.yml&labels=icon-request` (`home_setup.xml`).
  Touches: app/src/main/res/values/home_setup.xml, CONTRIBUTING.md (device tests)
  Acceptance: With the GitHub app installed, the card opens the form, or a Markdown-prefilled issue if the form doesn't load. The result is recorded in CONTRIBUTING's device tests.
  Complexity: S

- [ ] P3 — Prepare for AGP 9.6
  Why: AGP 9.6 needs build-tools 37.0.0, and the build pins 36.0.0.
  Evidence: AGP 9.6.0-rc01 (2026-12-15) release notes require Gradle 9.9.3 and build-tools 37.0.0. The build has AGP 9.5.3 and build-tools 36.0.0.
  Touches: buildSrc/src/main/java/Versions.kt, gradle/verification-metadata.xml, scripts/icontool_lib/release.py
  Acceptance: Once 9.6.0 stable ships, the build moves to it with build-tools 37.0.0 and regenerated verification metadata, and `preflight` passes.
  Complexity: S

- [ ] P3 — Raise the Pillow floor to 13.1.0 when it ships
  Why: 13.1.0 should carry the fix for the one open Pillow advisory.
  Evidence: GHSA-rr9w-vmjp-9cg9 has no patched version (13.0.0 is the latest). The draft 13.1.0 notes have a Security section. `release.py` keeps the advisory in `UNREACHABLE_ADVISORIES`.
  Touches: requirements.txt, scripts/icontool_lib/release.py, tests/test_dependency_audit.py
  Acceptance: `requirements.txt` requires `Pillow>=13.1.0`, the advisory's unreachable entry is gone, and `dependency-audit` passes.
  Complexity: S

- [ ] P3 — Ask Blueprint to support display names for icons and categories
  Why: Labels read "Ios18dark Amazon" and "IOS 18" because Blueprint formats drawable names and category titles itself.
  Evidence: Emulator labels; Blueprint's `blueprintFormat()` string extension runs on both.
  Touches: an upstream PR to jahirfiquitiva/Blueprint, then app/src/main/res/xml/drawable.xml
  Acceptance: An upstream PR adds an optional display name to drawable.xml items and categories. Once it's released, the pack sets the names and labels read "iOS 18 Dark · Amazon".
  Complexity: M

- [ ] P3 — Expand the Samsung and ColorOS setup notes
  Why: Samsung is the largest Android brand, and Theme Park has settings that spoil the icons.
  Evidence: One4Studio's guide (updated 2026-12-14) covers the Fine Lock and NiceLock route where Theme Park isn't offered. liquidglassdesign.com (2026-12-19) reports that Theme Park's Glass effect skipped some icons, and Droplet's README says to keep "Shape unmodified and Effects set to None". Arcticons' troubleshooting page says to clear the System Launcher cache on Oppo/ColorOS when icons shuffle.
  Touches: README.md, app/src/main/res/values/strings.xml (Samsung apply notice)
  Acceptance: The README's Samsung steps say to set Effects to None and keep the shape unmodified, link One4Studio's guide for phones without Theme Park, and include the ColorOS cache fix.
  Complexity: S
