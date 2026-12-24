# Roadmap: v1.2.7, updated 2026-12-24

Actionable work only. Completed work is recorded in CHANGELOG.md. Operator-gated items are kept in the local Roadmap_Blocked.md notes.

## Research-Driven Additions

Evidence for every item is in RESEARCH.md (2026-12-24).

### P1

- [ ] P1 — Device pass for the v1.2.7 release APK
  Why: the gate (tests, `lintRelease`, signed `assembleRelease`, `publish-check`) passed and lnT smoked 448457e on an API 36 emulator, but the published APK itself hasn't been on a device: the S22 was in another session's device pass and RAM had no room for an emulator at release time.
  Touches: no code unless something fails.
  Acceptance, on the published `iOSIconPack-v1.2.7-release.apk` (SHA-256 `b43fce2e...db782c7`):
  - Cold launch, open the overflow menu (no Donate), Icons with a category picked twice, Apply, Request, Wallpapers, rotate or Back-exit and relaunch, and `adb logcat -b crash` shows no NoClassDefFoundError for `com.android.billingclient` or `piracychecker`.
  - Tap Preview Icon Shapes and Compare With Your Apps in light and dark theme, with TalkBack reading a chip as a button with its selected state.
  - On an emulator with Lawnchair 16: the Lawnchair card opens its apply dialog, iOS Icon Pack is offered under Settings, Themed icons, the Clock ticks, and the Calendar shows today's date.
  - Previews has no Games category, and the in-app changelog shows 1.2.7.
  - Send one in-app icon request by email, save the ZIP, and run `icontool.py request-zip-import --input <zip>` on it to confirm the fixture matches a real capture.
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
  State: WIP, unbuilt. `.claude/pending/0004-wip-item-2.patch` (Kotlin 2.5.0, Blueprint 2.6.0, HarmonicColorExtractor group and Jetifier removed, rehearsal CRLF fix) sits on the AGP 9 patch below. Kotlin can't go under 2.3 because Blueprint 2.6.0 is built with 2.4.20.
  Next: apply 0003 then 0004, run the governor build, `release` size, `provenance-check --strict-fdroid`, `dependency-audit`, rewrite the commit message, and the select-a-category-twice emulator smoke.

### P2

- [ ] P2 — Add a fallback squircle back and mask for unmapped apps
  Why: unmapped apps break the iOS grid. Lawnicons #4452 ("Mask missing icons") shows the demand. Kvaesitso honors `iconback`, `iconmask`, `iconupon` and `scale`, while Lawnchair ignores them. Smart Launcher asks packs not to ship masks if they want its color features (RESEARCH.md, Open Question 4).
  Evidence: Kvaesitso `AppFilterIconPackInstaller.kt`; Lawnchair `CustomIconPack.kt` (no handling); the Smart Launcher icon-pack docs; Lawnicons #4452; Notion Glass README (unthemed apps get its glass tile behind a scaled-down original icon).
  Touches: both `appfilter.xml` copies (`<iconback>`, `<iconmask>`, `<scale factor="…"/>`); new `iconback_squircle` and `iconmask_squircle` drawables; `scripts/validate_appfilter.py`; the README launcher notes.
  Acceptance:
  - In Kvaesitso, an unmapped app renders inside the squircle back at the configured scale.
  - Lawnchair's rendering is unchanged.
  - The validator accepts the new tags.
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
  State: committed, never compiled. `.claude/pending/0002-feat-add-an-iOS-27-era.patch` (plus `0001`, the LF fix for generated mono XML) adds 57 `ios27_*` icons, an iOS 27 category and filter, a gallery tab and a preview chip. Mean delta 7.99% from Liquid Glass, 20.11% to 21.99% from iOS 14 to 18. `check` and 13 pytest tests passed.
  Next: `git am` both onto master (written on 379c827, before the billing commit), run `:app:testDebugUnitTest --tests com.sysadmindoc.iosicons.IconShapesTest assembleRelease` through the governor, check the APK stays under 13 MiB (estimate about 11.1 MiB), then look at the iOS 27 category on a device.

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
  State: prototype only. `.claude/pending/appearance-sets-gen_appearances.py` renders Dark (43.56% from iOS 18) and Tinted (53.76%). The Dark key needs one more tweak. Each set adds about 2.1 MB of WebP, so measure the APK after each one.

- [ ] P2 — Migrate to AGP 9 and Gradle 9
  Why: Gradle 8.14 gets only critical bug and security fixes until Gradle 10 ships. AGP 9.5 (the latest is 9.5.3) is the line that supports API 37. AGP 9 removes the `kotlin-android` plugin requirement and the legacy variant API.
  Evidence: gradle.org/releases; AGP 9.0.0 release notes; the AGP release page ("The maximum API level that Android Gradle plugin 9.5 supports is API level 37"); the Gradle 9 upgrade guide (JVM 17).
  Touches: `buildSrc/src/main/java/Versions.kt`, `buildSrc/src/main/java/Plugins.kt`, `build.gradle`, `app/build.gradle` (drop `org.jetbrains.kotlin.android` and `kotlinOptions`; check `findApksigner`/`exec` for removed APIs); `gradle/wrapper/*` (9.9.4 or later, with the matching `distributionSha256Sum`: AGP 9.5 needs at least Gradle 9.6.0, and 9.9.4 is the first 9.x release with the GHSA-586q-8676-p43g fix). Run it through `toolchain-upgrade-rehearsal --execute`.
  Acceptance:
  - The rehearsal passes `check` plus `test lintRelease assembleRelease`.
  - `verifyPublishReleaseSigning` still runs.
  - The APK's dex and resources are functionally identical, as shown by a `preview-regression` pass.
  Complexity: L
  State: built green, not pushed. `.claude/pending/0003-chore-move-to-AGP-9.5.3-and-Gradle-9.9.4.patch`: AGP 9.5.3, Gradle 9.9.4 (wrapper jar checksum matches gradle.org, fixes GHSA-586q-8676-p43g), compileSdk 37, targetSdk 36, no KSP or separate Kotlin Android plugin. 13 tests, `lintRelease` and `verifyNoStoreLibraries` passed, release APK 9,832,277 bytes.
  Next: `git am` it, rerun the governor build once on master, then smoke the release APK (AGP 9 turns on R8's strict keep rules): dashboard, a category twice, apply, request, wallpapers, rotate, `adb logcat -b crash` clean.

### P3

- [ ] P3 — Add Gradle dependency verification metadata
  Why: the build resolves from JitPack, where anyone can publish under `com.github.*`. Gradle fixed silent repository fall-through (GHSA-j5m7-59rp-24f5), but nothing pins artifact checksums.
  Evidence: `build.gradle` repositories; the GHSA-j5m7-59rp-24f5 advisory page; the Gradle 8.14.9 dependency verification guide (`gradle --write-verification-metadata sha256 help`); Gradle's "Securing the Build Tool" page.
  Touches: new `gradle/verification-metadata.xml` (via `--write-verification-metadata sha256`); `CONTRIBUTING.md` (how to refresh it).
  Acceptance:
  - `./gradlew assembleRelease` fails when any artifact hash is altered.
  - `preflight` passes on a clean checkout.
  Complexity: M
  State: not started. The CONTRIBUTING text is drafted in `.claude/pending/dependency-verification-CONTRIBUTING-draft.md`. Once metadata exists, the rehearsal's Gradle step needs `--write-verification-metadata sha256`.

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
  State: prototype renders exist in the same generator as the iOS 18 sets above. Budget is the limit: iOS 27 plus all four sets come close to the 13 MiB cap.
