# Roadmap: v1.2.6, updated 2026-12-24

Actionable work only. Completed work is recorded in CHANGELOG.md. Operator-gated items are kept in the local Roadmap_Blocked.md notes.

## Research-Driven Additions

Evidence for every item is in RESEARCH.md (2026-12-24).

### P0

- [ ] P0 — Send the Lawnchair apply card to `app.lawnchair.APPLY_ICONS`
  Why: the card fires the legacy `ch.deletescape.lawnchair.APPLY_ICONS` action, which current Lawnchair does not register. The tap probably drops into the Play-listing fallback with an "unavailable" toast.
  Evidence: Lawnchair `16-dev` `lawnchair/AndroidManifest.xml` (`ApplyIconPackActivity`, action `app.lawnchair.APPLY_ICONS`); `ApplyIconPackActivity.kt` (`EXTRA_PACKAGE_NAME = "packageName"`); `LauncherApplyActivity.kt:231-238`.
  Touches: `app/src/main/kotlin/com/sysadmindoc/iosicons/LauncherApplyActivity.kt`. Move the `APPLY_TARGETS` intent factories into a testable `internal object`. Add a new JVM test under `app/src/test/kotlin/`.
  Acceptance:
  - The `lawnchair` target first tries `app.lawnchair.APPLY_ICONS` with `setPackage("app.lawnchair")` and extra `packageName`. It falls back to the legacy action only for `ch.deletescape.lawnchair`.
  - A unit test asserts the action, package and extra.
  - On an emulator with Lawnchair 16 Beta 1, tapping the card opens Lawnchair's apply dialog with no Play fallback. Use the emulator only: Lawnchair is the live launcher on the maintainer's phone, so a tap there really applies the pack.
  Complexity: S

- [ ] P0 — Map the OEM Settings and Xiaomi stock-app launch activities, and land `StockAppsTest`
  Why: issues #3 and #4 both ask for Settings. Only `com.android.settings/com.android.settings.Settings` is mapped, so Xiaomi, Huawei and OPPO Settings stay unthemed.
  Evidence:
  - `appfilter.xml` contains none of `MainSettings`, `HWSettings`, `OppoSettings`, `TwelveKeyDialer`, `ActivityWeatherMain` or `FileExplorerTabActivity`.
  - All of them exist in Arcticons `newicons/appfilter.xml`.
  - An untracked `app/src/test/kotlin/com/sysadmindoc/iosicons/StockAppsTest.kt` on the maintainer's machine already asserts them.
  Touches: `app/src/main/res/xml/appfilter.xml`, `app/src/main/assets/appfilter.xml` and `app/src/main/res/xml/appmap.xml` (through `icontool.py link`). Finish the existing `StockAppsTest.kt` rather than recreating it.
  Acceptance:
  - `./gradlew :app:testDebugUnitTest` passes, including both `StockAppsTest` cases.
  - `python scripts/icontool.py check` passes.
  - Both appfilter copies carry the new components.
  Complexity: S

- [ ] P0 — Release v1.2.7 with the `## Unreleased` fixes
  Why: v1.2.6 has 14,554 downloads (2026-12-24) and three problems:
  - Its home cards open a browser picker. This has been the case in every tag v1.2.1–v1.2.6 since `4da75c9`.
  - It ships Apple art for Gmail, Maps, Search, Photos, Calendar, Translate and Spotify, and Shortcuts art as Settings.
  - The README already advertises Shape Preview and Compare With Your Apps, which v1.2.6 lacks.
  Evidence: `CHANGELOG.md` `## Unreleased`; `git tag --contains 4da75c9`; issues #3 and #4; GitHub releases API (asset download_count).
  Touches:
  - `buildSrc/src/main/java/MyApp.kt` (versionCode 19, versionName 1.2.7), `CHANGELOG.md`, `app/src/main/res/xml/changelog.xml`.
  - `README.md` badge and APK name, `fastlane/metadata/android/en-US/`, `fdroid/metadata/com.sysadmindoc.iosicons.yml`.
  - `docs/release-channel.json` (via `release-channel-check --write-status`).
  - The `## Current State` heading in the local working notes and the `Roadmap_Blocked.md` heading (both checked by `release-check`).
  Depends on: the two P0 items above.
  Acceptance:
  - `python scripts/icontool.py preflight` passes.
  - `release-channel-check` reports `ok: true` for v1.2.7.
  - Issues #3 and #4 get a reply that links the release.
  Complexity: S

### P1

- [ ] P1 — Expose the 367 monochrome layers to Lawnchair as a themed-icon source
  Why: the 734 `*_mono` and `*_themed` drawables are referenced by no appfilter, appmap, theme_resources or drawable.xml. So the README's "Android themed icons" feature reaches no launcher.
  Evidence: grep across the four XMLs (0 hits). Lawnchair `LawnchairIconProvider.kt` reads `grayscale_icon_map` from the chosen pack. Lawnchair `res/values/config.xml` sets `icon_packs_intent_name` = `app.lawnchair.icons.THEMED_ICON`. The Lawnicons manifest is the reference implementation.
  Touches:
  - New `app/src/main/res/xml/grayscale_icon_map.xml`: `<icon package="…" drawable="ios18_<name>_mono"/>`, generated from the default appfilter mapping.
  - `AndroidManifest.xml`: an `app.lawnchair.icons.THEMED_ICON` intent-filter on `MainActivity`.
  - `scripts/icontool.py rebuild`, `scripts/validate_drawables.py`.
  - `app/src/main/res/raw/com_sysadmindoc_iosicons_keep.xml` (`@xml/grayscale_icon_map`), README themed-icon copy.
  Acceptance:
  - Every map entry resolves to an existing `*_mono` drawable, and every mapped package also appears in appfilter. The validator fails on a fixture that breaks either rule.
  - In Lawnchair 16 Beta 1, Settings › Themed icons lists iOS Icon Pack as a source, and mapped apps show pack glyphs.
  Complexity: M

- [ ] P1 — Make the privacy and "no license checks" copy match the shipped APK
  Why: the listings say "no … in-app purchases, or license checks" and "no analytics SDKs". The v1.2.6 APK contains:
  - `com.android.billingclient` and `com.android.vending.licensing`;
  - `com.github.javiersantos.piracychecker`;
  - `com.google.android.datatransport` (CCT);
  - `com.google.android.gms` (`location`, `auth`, `signin`).
  Evidence: `apkanalyzer dex packages --defined-only` on the release APK (SHA-256 `46547dec…bc94`). Dependency chain: `dev.jahir:Frames:3.7.1` pulls `billing-ktx:8.3.0`. `MainActivity.kt` sets `billingEnabled = false`.
  Touches: `README.md` (What you get, Privacy), `fastlane/metadata/android/en-US/full_description.txt`, the `fdroid/metadata/com.sysadmindoc.iosicons.yml` Description, privacy copy generated by `scripts/gen_gallery.py`.
  Acceptance:
  - Every surface that mentions purchases or license checks says the dashboard library's billing and license-check code is bundled but disabled, with no permissions requested.
  - `gen_gallery.py --check` passes.
  Complexity: S

- [ ] P1 — Report unique mapping counts and fail on duplicate appfilter components
  Why: the 671 appfilter rows contain only 617 unique components (464 packages). Fifty-two components repeat with the same drawable, yet every listing says 671.
  Evidence: `app/src/main/assets/appfilter.xml` (`sort | uniq -d` gives 52); the README coverage table; fastlane; F-Droid yml.
  Touches: both `appfilter.xml` copies, `scripts/validate_appfilter.py`, `scripts/icontool.py stats`/`rebuild`, `scripts/gen_gallery.py`, README, fastlane, F-Droid yml.
  Acceptance:
  - The duplicates are removed.
  - `validate_appfilter.py` fails on a fixture with a repeated component.
  - Every published count equals the unique component count that `icontool.py stats` prints.
  Complexity: S

- [ ] P1 — State the artwork license boundary in the README and app description
  Why: the README says "Released under the MIT License" with no carve-out. Yet every provenance entry says the source URL "is provenance metadata, not a license grant". Apple's archived iTunes Search API documentation also allows app icons "only to promote store content".
  Evidence: `app/src/main/assets/icon_provenance.json` `license_note`; Apple's guidelines for third parties; the archived iTunes Search API documentation on developer.apple.com.
  Touches: `README.md` (License, Credits), `CONTRIBUTING.md` (provenance section), `fastlane/metadata/android/en-US/full_description.txt`.
  Acceptance: the README License section says the code is MIT and that app-icon artwork derived from App Store icons is third-party, not MIT-licensed, with trademarks belonging to their owners and no affiliation with Apple. The fastlane description carries the same sentence.
  Complexity: S

- [ ] P1 — Rewrite the icon-request form so non-technical users file usable requests
  Why: all 4 requests filed so far (#1–#4) gave package values Android can't have ("Anaf", "appfilter.xml", "Settings" twice). The form asks for `adb shell pm dump` and never mentions the in-app request, which collects ComponentInfo automatically.
  Evidence: issue bodies #1–#4; `.github/ISSUE_TEMPLATE/icon-request.yml`; Notion Glass's in-app Request tab, which opens a prefilled issue.
  Touches: `.github/ISSUE_TEMPLATE/icon-request.yml`, `scripts/icontool.py` (`request-audit` field parsing), `tests/test_icon_request_intake.py`.
  Acceptance:
  - The form leads with "use the Request tab in the app".
  - It requires either a Play Store URL or a "system app" choice plus phone brand and model.
  - `adb` moves to an optional field.
  - The form no longer names a label that is missing from the repo (RESEARCH.md, Open Question 3).
  - `request-audit` parses a fixture of the new form and places a system-app request with brand and model in its own bucket.
  - The existing intake tests pass.
  Complexity: S

- [ ] P1 — Move the Gradle wrapper to 8.14.9 with a pinned checksum, and restrict JitPack to its groups
  Why: Gradle 8.13 is end of life, and these advisories cover it:
  - GHSA-586q-8676-p43g (Kotlin DSL accessors code injection; `buildSrc` uses `kotlin-dsl`), fixed in 8.14.9.
  - GHSA-j5m7-59rp-24f5 (falls through to the next repository after a TLS failure; the build lists an unfiltered `jitpack.io` beside Google and Maven Central).
  - GHSA-3cfg-jpcr-gfp3.
  Evidence: gradle.org/releases; the three gradle/gradle advisory pages; `gradle/wrapper/gradle-wrapper.properties` (no `distributionSha256Sum`); repositories in `build.gradle` and `buildSrc/build.gradle.kts`; Gradle's "Filtering Repository Content" page (`content { includeGroup(...) }`).
  Touches:
  - `gradle/wrapper/gradle-wrapper.properties`: `distributionUrl` 8.14.9 and `distributionSha256Sum=a74b0d619ee5e00f660528209c00d653b176ff2bdd98f449573c5817c74cb8ff`.
  - `gradle/wrapper/gradle-wrapper.jar`: expected SHA-256 `ad16bca46cb71bb5887c546860d93992aeee35c1fdaf4a242b0a612375d937e0`.
  - `gradlew`, `gradlew.bat`.
  - A JitPack `content { includeGroup(...) }` filter in each `repositories` block that declares `jitpack.io` (`build.gradle`, `buildSrc/build.gradle.kts`). List the six groups in `FDROID_JITPACK_EXCEPTIONS` (`scripts/icontool.py`): `com.github.LeonardoSM04`, `com.github.MikeOrtiz`, `com.github.jahirfiquitiva`, `com.github.javiersantos`, `com.github.sarsamurmu` and `com.jahirfiquitiva`. `com.github.fondesa:kpermissions` resolves from Maven Central, so it needs no entry.
  Acceptance:
  - `./gradlew --version` reports 8.14.9.
  - A wrong checksum fails the wrapper download.
  - `icontool.py maven-provenance-check` and `preflight` pass.
  Complexity: S

- [ ] P1 — Raise the Pillow floor to 13.0.0
  Why: OSV lists 63 advisories affecting Pillow 12.3.0, the version `dependency-audit` found installed. 13.0.0 leaves only GHSA-rr9w-vmjp-9cg9 (ImageMath, not used anywhere in the repo). `fetch_icons.py` decodes downloaded images.
  Evidence: the OSV query for pillow 12.3.0 and for 13.0.0; GHSA-332p-7hrc-92wf (fixed in 13.0.0); `requirements.txt` (`Pillow>=10.0.0`); Pillow 13.0.0 release notes (Python 3.10 dropped).
  Touches: `requirements.txt`; the Python version note in `README.md` and `CONTRIBUTING.md`; `scripts/icontool.py dependency-audit` (record GHSA-rr9w as unreachable, with its reason).
  Acceptance:
  - With Pillow 13 installed, `python -m pytest tests` passes.
  - `fetch_icons.py --provenance-check` and `preview-regression` pass.
  - `dependency-audit` reports no Pillow advisory except the annotated GHSA-rr9w.
  Complexity: S

- [ ] P1 — Report how different the eras are, and describe them accurately
  Why: in five of the six eras, each app's variants come from one App Store image with a global color grade. Mean per-pixel delta is 2.33% for ios14↔ios18 and 1.00% for ios16↔ios17, against 18.78% for ios18↔ios26_lg. The README sells "Six iOS eras".
  Evidence: `icon_provenance.json` `transform.color_grade` (31 of 57 sources share one raw across all eras); the Pillow delta run in RESEARCH.md.
  Touches: `scripts/icontool.py preview-regression` (per-era-pair delta report and optional `--min-era-delta`), `README.md`, `scripts/gen_gallery.py` Compare Eras copy, fastlane, F-Droid yml.
  Acceptance:
  - `preview-regression` prints the mean delta for each era pair.
  - The README and gallery describe iOS 14–18 as color variations of current App Store art.
  - A test covers the delta report.
  Complexity: S

- [ ] P1 — Add an instrumented test that taps every home card
  Why: home-card links went to a browser picker for six tags, because the cards were verified with `am start` instead of a tap. None of the static gates exercise Blueprint's `HomeFragment` → Frames `openLink` path.
  Evidence: the 2026-11-30 `PackLinks` entry in the local working notes; commit `67699e4`; tags v1.2.1–v1.2.6 contain `4da75c9`.
  Touches: new `app/src/androidTest/kotlin/com/sysadmindoc/iosicons/HomeCardsTest.kt` (UiAutomator); `app/build.gradle` (`testInstrumentationRunner`, `androidTestImplementation`); an optional device stage in `scripts/icontool.py preflight`.
  Acceptance: `./gradlew :app:connectedDebugAndroidTest` on an API 35 or 36 emulator taps "Preview Icon Shapes", "Compare With Your Apps" and the Lawnchair apply card. It asserts that the resumed activity is never a `ResolverActivity` or browser, and the test fails when `MainActivity.startActivity` unwrapping is disabled.
  Complexity: M

- [ ] P1 — Upgrade to Blueprint 2.6.0, Kotlin 2.4.20 or later and KSP 2.3.16 through the rehearsal tool
  Why:
  - Kotlin Gradle plugin 2.2.21 is affected by GHSA-r937-wjx7-w2jp (unsafe deserialization in the Kotlin build cache), fixed in 2.4.20-Beta1.
  - Blueprint 2.6.0 (2026-10-11) needs kotlin-stdlib 2.4.20 and brings Kuper 2.7.0 and Frames 3.8.0. Frames 3.8.0 replaces the JitPack `HarmonicColorExtractor` with `dev.jahir:harmonic-colors`.
  Evidence: `icontool.py dependency-audit` output; the OSV entry for GHSA-r937; the Blueprint 2.6.0, Kuper 2.7.0 and Frames 3.8.0 POMs; Blueprint 2.6.0 release notes; Blueprint #340 ("App crashes when selecting the icon category twice").
  Touches: `buildSrc/src/main/java/Versions.kt`, `buildSrc/src/main/java/Libs.kt`, `app/build.gradle`, and `FDROID_JITPACK_EXCEPTIONS` in `scripts/icontool.py` (the `HarmonicColorExtractor` entry goes away). Run it through `scripts/icontool.py toolchain-upgrade-rehearsal --execute`. If the Blueprint AAR metadata demands compileSdk 37, do the AGP 9 item first.
  Acceptance:
  - The rehearsal passes `check` and `test lintRelease assembleRelease`.
  - `dependency-audit` shows no Kotlin advisory.
  - An emulator smoke test where an icon category is selected twice does not crash.
  - The APK stays within the 13 MiB budget.
  Complexity: M

### P2

- [ ] P2 — Drop or fill the empty `games` preview filter, and validate filter arrays
  Why: `icon_filters` lists `games`, but its string-array has no items. Blueprint uses these arrays for the Previews section, so users likely see an empty category (**Needs live validation**).
  Evidence: `app/src/main/res/values/icon_pack.xml`; Blueprint sample `icon_pack.xml` ("Make sure the filters names are the same as the other arrays").
  Touches: `app/src/main/res/values/icon_pack.xml`, `scripts/validate_drawables.py`.
  Acceptance:
  - Every `icon_filters` entry has a non-empty array.
  - The validator fails on a fixture with an empty filter.
  Complexity: S

- [ ] P2 — Publish the release certificate SHA-256 for Obtainium pinning
  Why: Obtainium verifies signing certificates and has an "Expected signing certificate hashes" setting. The README Obtainium link doesn't pre-fill it.
  Evidence: Obtainium releases (v1.6.16, "Verify APK signing certificates before installing"); Obtainium `en.json`; Obtainium `lib/app_sources/app_source.dart` (text field `allowedSigningCertHashes`, hint `AA:BB:CC:…`, checked by `isValidCertHashList`); the v1.2.6 signer from `apksigner` (`dba1aa88e37b90155fca3135ca3b781de92c225107e47c9806e75bf88055fdd8`).
  Touches: `README.md` (Obtainium and Manual install sections); both Obtainium redirect links in `README.md`, adding `allowedSigningCertHashes` to their `additionalSettings` JSON in the colon-separated form the field hint shows.
  Acceptance:
  - The README shows the SHA-256, and it matches `apksigner verify --print-certs` on the v1.2.7 APK.
  - Opening the link in Obtainium shows the hash pre-filled.
  Complexity: S

- [ ] P2 — Refresh launcher guidance: lead with Lawnchair and Kvaesitso, and date the Nova and Pixel notes
  Why:
  - Nova's original developer was reported as no longer involved on 2025-09-08. Instabridge bought Nova, and ad tracking in it was reported in 2026-01.
  - Lawnchair and Kvaesitso are FOSS and parse the pack's XML.
  - Pixel Launcher still has no third-party pack support.
  - Samsung users must re-apply in Theme Park after the pack adds icons.
  Evidence: 9to5Google 2025-09-08 and 2026-01-20; HN item 46686655; Android Authority 2026-04-15; the One4Studio Samsung guide (updated 2026-12-14); Kvaesitso `AppFilterIconPackInstaller.kt`.
  Touches: `README.md` Install section; `app/src/main/res/values/home_setup.xml` card order and descriptions; `app/src/main/res/values/strings.xml` (`launcher_apply_samsung_notice`).
  Acceptance:
  - The README lists Lawnchair and Kvaesitso first, with a dated Nova note.
  - The Samsung notice says to re-apply after pack updates.
  - The `icontool.py check` array-length guard passes.
  Complexity: S

- [ ] P2 — Convert the shipped icon PNGs to lossless WebP to free APK budget
  Why: the APK is 12.03 MiB against the 13.0 MiB `preflight` budget, and each era costs about 0.9 MiB. Lossless WebP cut the iOS 18 set from 906 KiB to 568 KiB (37.3%) with identical pixels. That frees room for the new eras below.
  Evidence: a Pillow conversion run (RESEARCH.md, Architecture Assessment); the `preflight` default `--max-apk-mb 13.0`; release asset size 12,617,333 bytes.
  Touches: `app/src/main/res/drawable-xxxhdpi/*`; `fetch_icons.py` output format; `icon_provenance.json` (re-hash with `--write-provenance`); `scripts/validate_drawables.py`, `scripts/gen_gallery.py` and `scripts/export_widget_catalog.py`, which reference `.png` paths. `scripts/preview_regression_baseline.json` is keyed by drawable name and should not change.
  Acceptance:
  - Drawable names are unchanged.
  - `preview-regression` passes without `--update-baseline`, because the pixels are identical.
  - `fetch_icons.py --provenance-check` passes.
  - `preflight` reports an APK at least 1.5 MiB smaller.
  - Icons render in Lawnchair and Nova on the emulator.
  Complexity: M

- [ ] P2 — Ship a dynamic Calendar icon showing today's date for the default era
  Why: the iOS Calendar icon shows the current date. Both Lawnchair and Kvaesitso honor `<calendar component="…" prefix="…"/>`, and the pack has no `<calendar>` entries.
  Evidence: Lawnchair `CustomIconPack.kt` (`"item", "calendar"`, which reads `prefix`); Kvaesitso `AppFilterIconPackInstaller.kt`; `appfilter.xml` (0 calendar tags); Notion Glass README (282 calendar components, with a dateless fallback icon for static theme engines such as Theme Park).
  Touches:
  - `fetch_icons.py` (render `ios18_calendar_1` through `ios18_calendar_31` from the Calendar art; launchers key on day of month only, so no weekday);
  - both `appfilter.xml` copies, with `<calendar>` for each calendar component currently mapped to `ios18_calendar` or `ios18_google_calendar`;
  - `icontool.py rebuild` (keep the day variants out of `drawable.xml`);
  - the keep rules and provenance.
  Acceptance:
  - On Lawnchair and Kvaesitso, a mapped calendar app shows today's day number and changes after midnight.
  - The validators pass.
  - The APK stays within budget.
  Complexity: M

- [ ] P2 — Add a fallback squircle back and mask for unmapped apps
  Why: unmapped apps break the iOS grid. Lawnicons #4452 ("Mask missing icons") shows the demand. Kvaesitso honors `iconback`, `iconmask`, `iconupon` and `scale`, while Lawnchair ignores them. Smart Launcher asks packs not to ship masks if they want its color features (RESEARCH.md, Open Question 4).
  Evidence: Kvaesitso `AppFilterIconPackInstaller.kt`; Lawnchair `CustomIconPack.kt` (no handling); the Smart Launcher icon-pack docs; Lawnicons #4452; Notion Glass README (unthemed apps get its glass tile behind a scaled-down original icon).
  Touches: both `appfilter.xml` copies (`<iconback>`, `<iconmask>`, `<scale factor="…"/>`); new `iconback_squircle` and `iconmask_squircle` drawables; `scripts/validate_appfilter.py`; the README launcher notes.
  Acceptance:
  - In Kvaesitso, an unmapped app renders inside the squircle back at the configured scale.
  - Lawnchair's rendering is unchanged.
  - The validator accepts the new tags.
  Complexity: M

- [ ] P2 — Import emailed in-app request ZIPs into the request queue
  Why: in-app requests are emailed (`blueprint_setup.xml` `email`, with an empty Pacific Manager key), but `request-audit` reads only GitHub issues and `package-inventory-import` reads only ADB or JSON dumps. Arcticons and Delta both parse emailed requests.
  Evidence: `app/src/main/res/values/blueprint_setup.xml`; Arcticons `Icon-Request-Dashboard` README (`email_parser.py`); Delta `update_requests.yml` (`process_emails.py`).
  Touches: `scripts/icontool.py` (new `request-zip-import --input <zip|dir>`); new `tests/test_request_zip_import.py`. First capture a real request ZIP from the emulator's Request flow and use it as the fixture.
  Acceptance:
  - Given the captured ZIP, the command emits request records with ComponentInfo and candidate appfilter rows.
  - Already-covered components land in the `already-covered` bucket.
  - Nothing is uploaded.
  Complexity: M

- [ ] P2 — Add an iOS 27 era
  Why: iOS 27 shipped on 2026-09-14 with icons Apple calls "sharper and more defined". The newest era in the pack is iOS 26, and a paid competitor already markets "Liquid Glass 27".
  Evidence: Apple Newsroom (2026-09-14); WWDC26 session 102 ("a darkened edge along with brighter specular highlights", glass that "more effectively diffuses complex content behind it", refraction "selectively used"); WWDC26 session 8012 (Icon Composer specular, refraction and translucency controls); AppixoStudio "Liquid Glass 27" (AppGoblin).
  Touches: `fetch_icons.py` (an `--era ios27` pass derived from `ios26_lg`, with a darkened edge, a brighter specular rim and stronger diffusion of the artwork behind the glass); both `drawable.xml` copies; `app/src/main/res/values/icon_pack.xml`; `scripts/set_era.py`, `scripts/gen_gallery.py`, `scripts/gen_monochrome.py` and `scripts/gen_glyph_variants.py`; provenance; the preview baseline. Depends on the WebP item, or on the era decision (Open Question 1).
  Acceptance:
  - 57 `ios27_*` icons appear in an "iOS 27" dashboard category and a gallery tab.
  - The mean delta against `ios26_lg` is reported by the era-delta check.
  - `preflight` passes within budget.
  Complexity: M

- [ ] P2 — Add iOS 18 Dark and iOS 18 Tinted appearance sets
  Why: Apple documents dark and tinted as the iOS 18 home-screen appearances, and they would make the eras visibly distinct (the current grades differ by 1–3%). Arcticons users ask for separate day and night variants (#3770).
  Evidence:
  - HIG app icons (change log 2024-06-10).
  - Xcode "Configuring your app icon": "Provide your tinted app icon as a grayscale image. Provide your dark app icon with a transparent background".
  - Arcticons #3770.
  Touches: new `scripts/gen_appearances.py`. Tinted renders the existing `*_mono` glyph in the tint color on a dark squircle. Dark puts the segmented foreground over Apple's dark backdrop. Also touches both `drawable.xml` copies (categories "iOS 18 Dark" and "iOS 18 Tinted"), `icon_pack.xml` filters, the gallery, provenance and the preview baseline. Depends on the WebP item.
  Acceptance:
  - Two categories with 57 icons each appear in the dashboard and gallery.
  - Each set's mean delta against iOS 18 default is at least 10%.
  - `preview-regression` and `preflight` pass.
  Complexity: L

- [ ] P2 — Migrate to AGP 9 and Gradle 9
  Why: Gradle 8.14 gets only critical bug and security fixes until Gradle 10 ships. AGP 9.5 (the latest is 9.5.3) is the line that supports API 37. AGP 9 removes the `kotlin-android` plugin requirement and the legacy variant API.
  Evidence: gradle.org/releases; AGP 9.0.0 release notes; the AGP release page ("The maximum API level that Android Gradle plugin 9.5 supports is API level 37"); the Gradle 9 upgrade guide (JVM 17).
  Touches: `buildSrc/src/main/java/Versions.kt`, `buildSrc/src/main/java/Plugins.kt`, `build.gradle`, `app/build.gradle` (drop `org.jetbrains.kotlin.android` and `kotlinOptions`; check `findApksigner`/`exec` for removed APIs); `gradle/wrapper/*` (9.9.4 or later, with the matching `distributionSha256Sum`: AGP 9.5 needs at least Gradle 9.6.0, and 9.9.4 is the first 9.x release with the GHSA-586q-8676-p43g fix). Run it through `toolchain-upgrade-rehearsal --execute`.
  Acceptance:
  - The rehearsal passes `check` plus `test lintRelease assembleRelease`.
  - `verifyPublishReleaseSigning` still runs.
  - The APK's dex and resources are functionally identical, as shown by a `preview-regression` pass.
  Complexity: L

### P3

- [ ] P3 — Harden `fetch_icons.py` downloads
  Why: `_download` streams unbounded bytes from any host the lookup JSON names. It catches only `URLError`, so a read timeout leaves a `.tmp` file behind.
  Evidence: `fetch_icons.py:248-271`.
  Touches: `fetch_icons.py` `_download`/`_fetch_json`; `tests/test_fetch_icons_sources.py`.
  Acceptance:
  - Downloads are refused for hosts outside Apple's artwork CDN, above a byte cap, or without a PNG or JPEG signature.
  - `OSError` and `TimeoutError` clean up the temp file.
  - Tests cover each refusal.
  Complexity: S

- [ ] P3 — Make the shape preview follow the dashboard theme and announce its chips as buttons
  Why: `ShapePreviewActivity` hardcodes black and iOS-dark colors, ignoring the dashboard's light and Material You themes. Its filter chips are clickable `TextView`s with no button role or selected-state description.
  Evidence: `ShapePreviewActivity.kt:312-322` (color constants) and `chipRow`.
  Touches: `app/src/main/kotlin/com/sysadmindoc/iosicons/ShapePreviewActivity.kt`, `app/src/main/res/values/colors.xml`.
  Acceptance:
  - The screen follows the system light and dark themes.
  - TalkBack reads each chip as a button with its selected state.
  - With 0 covered apps, the compare view shows an explanatory empty state.
  Complexity: S

- [ ] P3 — Ship a live Clock icon through `dynamic-clock`
  Why: the iOS Clock icon shows the live time. Lawnchair and Kvaesitso parse `dynamic-clock`, and Delta ships a dynamic-clock flavor.
  Evidence: Lawnchair `CustomIconPack.kt` (`"dynamic-clock"`); Kvaesitso `AppFilterIconPackInstaller.kt`; Delta README (`fossdc`).
  Touches: new layer-list clock drawables for the default era; both `appfilter.xml` copies; the validators.
  Acceptance: in Lawnchair, the mapped clock app's icon hands move with the system time.
  Complexity: M

- [ ] P3 — Add Gradle dependency verification metadata
  Why: the build resolves from JitPack, where anyone can publish under `com.github.*`. Gradle fixed silent repository fall-through (GHSA-j5m7-59rp-24f5), but nothing pins artifact checksums.
  Evidence: `build.gradle` repositories; the GHSA-j5m7-59rp-24f5 advisory page; the Gradle 8.14.9 dependency verification guide (`gradle --write-verification-metadata sha256 help`); Gradle's "Securing the Build Tool" page.
  Touches: new `gradle/verification-metadata.xml` (via `--write-verification-metadata sha256`); `CONTRIBUTING.md` (how to refresh it).
  Acceptance:
  - `./gradlew assembleRelease` fails when any artifact hash is altered.
  - `preflight` passes on a clean checkout.
  Complexity: M

- [ ] P3 — Spike: build without billing, the licensing library, PiracyChecker and GMS
  Why: removing those libraries would make the privacy copy literally true and shrink the APK. Frames 3.8.0 still declares `billing-ktx` and PiracyChecker, so a dashboard upgrade won't remove them.
  Evidence: apkanalyzer package list; the Frames 3.8.0 POM; the billing 8.3.0 POM (brings datatransport and play-services).
  Touches: `app/build.gradle` (`exclude group: 'com.android.billingclient'` and `'com.github.javiersantos'`); `app/proguard-rules.pro`; possibly no-op shim classes under `app/src/main/kotlin`; the manifest `tools:node="remove"` for the billing `<queries>` and any inherited permissions found unused.
  Acceptance: a written result in RESEARCH.md, one of two outcomes:
  - The spike APK contains no `com.android.billingclient`, `com.google.android.gms` or `piracychecker` classes, and the dashboard, icons, apply, request and wallpaper flows all run on the emulator.
  - Or the exact class-loading blocker is recorded.
  Complexity: L

- [ ] P3 — Split `scripts/icontool.py` into a package
  Why: one 6,437-line file holds 28 subcommands, so validators, network audits and generators share module state and are hard to test in isolation.
  Evidence: `scripts/icontool.py` line count; `tests/` imports.
  Touches: new `scripts/icontool_lib/` package (`cli.py`, `appfilter.py`, `release.py`, `audits.py`, `requests.py`); `scripts/icontool.py` becomes a thin entry point; the `tests/*`. Don't name the package `icontool`: a package directory would shadow `icontool.py` on import.
  Acceptance:
  - `python scripts/icontool.py --help` lists the same subcommands.
  - `python -m pytest tests` and `icontool.py check` pass unchanged.
  Complexity: L

- [ ] P3 — Add iOS 26 Clear and Tinted appearance sets
  Why: the HIG lists six iOS 26 appearances (default, dark, clear light, clear dark, tinted light, tinted dark), and the pack ships only default. WWDC25 says a single "mono" master drives clear and tinted, and the pack already has 367 `*_mono` vectors.
  Evidence: HIG app icons spec table; WWDC25 sessions 220 and 361.
  Touches: `scripts/gen_appearances.py` (from the iOS 18 Dark and Tinted item); both `drawable.xml` copies; `icon_pack.xml`; the gallery; provenance. Depends on that item and on the WebP item.
  Acceptance:
  - "iOS 26 Clear" and "iOS 26 Tinted" categories with 57 icons each appear in the dashboard and gallery.
  - `preflight` passes within budget.
  Complexity: L
