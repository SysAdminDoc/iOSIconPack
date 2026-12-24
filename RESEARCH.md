# Research — iOS Icon Pack
Date: 2026-12-24 — replaces all prior research.

Confidence labels: **Verified** (checked by a tool run or a page opened during this pass), **Likely**, **Needs live validation** (needs a device or emulator run).

## Executive Summary

iOS Icon Pack (`com.sysadmindoc.iosicons`, v1.2.6, MIT code) is a Blueprint 2.5.1 icon pack. It ships 367 raster icons, 671 appfilter rows, 734 themed and monochrome XMLs, 367 glyphs and six bundled wallpapers. It is distributed as a signed APK on GitHub (14,554 downloads of v1.2.6 as of 2026-12-24) and through Obtainium.

Its strongest asset is the local quality tooling (`scripts/icontool.py`, 28 subcommands). Its weakest point is the distance between what the project says and what users get:
- Fixes for broken launcher cards and wrong Google-app art sit unreleased.
- The modern Lawnchair apply intent is wrong.
- The monochrome layers cannot reach any launcher.
- Five of the six "eras" are near-identical color grades of one image.
- The APK carries Play Billing, the Play licensing library (LVL), PiracyChecker and GMS code, even though the listings deny billing and license checks.

The highest-value direction is to make every claim true, then spend the reclaimed APK budget on visibly distinct, current Apple appearances (iOS 27, iOS 18 Dark and Tinted).

Top opportunities, in priority order:
1. **Ship v1.2.7.** It carries the `## Unreleased` fixes, plus a corrected Lawnchair intent and the OEM Settings mappings that answer #3 and #4.
2. **Make the copy match the APK.** Cover the bundled proprietary libraries, unique mapping counts, the artwork license boundary and how era variants are made.
3. **Expose the 367 monochrome layers to Lawnchair** through `res/xml/grayscale_icon_map.xml` and the `app.lawnchair.icons.THEMED_ICON` action.
4. **Rewrite the icon-request form.** All 4 requests filed so far were unusable.
5. **Harden the build.** Move Gradle 8.13 (EOL, inside several 2026 advisories) to 8.14.9 with a checksum and a JitPack content filter. Raise the Pillow floor to 13.0.0. Move Kotlin to 2.4.20 or later with Blueprint 2.6.0.
6. **Add an instrumented test that taps the home cards.** The `am start`-based check let a broken card ship in six tags.
7. **Measure era distinctness, then free about 2 MiB** with lossless WebP.
8. **Add an iOS 27 era and iOS 18 Dark and Tinted sets.**
9. **Add a dynamic Calendar icon and a fallback squircle mask** for launchers that honor them.
10. **Refresh launcher guidance.** Nova changed hands, and ad tracking in it was reported in 2026-01. Lawnchair and Kvaesitso are FOSS and parse the pack's XML.

## Product Map

- **Core workflows**
  - Browse eras in the Blueprint dashboard.
  - Apply the pack through a home card (`LauncherApplyActivity`, `iosiconpack://apply/<slug>`) or the launcher's own settings.
  - Pick per-app alternatives in the launcher's icon picker.
  - Request missing icons, either through the GitHub form or by email from the in-app request ZIP (`app/src/main/res/values/blueprint_setup.xml` sends to the maintainer address).
  - Preview icon shapes and compare against installed apps (`ShapePreviewActivity`, unreleased).
  - Apply one of the bundled wallpapers.
- **Personas**
  - Non-technical Android users who want an iOS look and sideload from GitHub or Obtainium.
  - Launcher tinkerers on Lawnchair, Nova, Kvaesitso or Samsung Theme Park.
  - A single maintainer who runs everything locally (no CI, by repo rule).
- **Platforms**: Android 8+ (minSdk 26, target 36). A GitHub Pages gallery lives in `docs/`. There are no Play or F-Droid listings; draft metadata sits in `fdroid/` and `fastlane/`.
- **Data flows**
  - Art: `fetch_icons.py` queries the iTunes Lookup API by exact bundle ID, writes `icons_raw/`, applies a Pillow grade and the Liquid Glass pass, then outputs `drawable-xxxhdpi/` plus `app/src/main/assets/icon_provenance.json`.
  - Resources: `icontool.py rebuild` regenerates `appfilter.xml`, `drawable.xml`, `appmap.xml` and `icon_pack.xml`.
  - Requests: GitHub issues go through `request-audit` and `coverage-gap`.
  - Runtime: the app makes no network calls of its own (wallpapers come from a bundled `file:///android_asset` feed). "Compare With Your Apps" uses the `MAIN/LAUNCHER` `<queries>` that Blueprint merges in, not `QUERY_ALL_PACKAGES`. **Verified** in the merged manifest.

## Competitive Landscape

- **Arcticons** (line icons, 16k+, on F-Droid). Learn from its request pipeline: `Icon-Request-Dashboard/email_parser.py` turns emailed requests into `requests.txt`, and `Crowdsource_Appfilter` merges other packs' appfilters. Learn also from its Play/FOSS flavor split on `candybar-foss`. Avoid: paid queue-jumping, which clashes with the free, no-IAP positioning.
- **Lawnicons** (monochrome, Lawnchair team). Learn: it is the reference *themed icon source* for Lawnchair (grayscale map plus the `org.icontheme.*` categories in its manifest), `lint_icons.py` canvas checks, and a request dashboard. Avoid: confusing the two projects' tools, since its tool is also named `icontool.py`. Also avoid a custom Compose dashboard; it costs far more than staying on Blueprint.
- **Delta Icons** (14,606 icons as of v2.23.0-beta.2, 2026-12-20). Learn: `gplay`/`foss`/`fossdc` flavors, the last of which carries a dynamic clock, and `process_emails.py` request processing. Avoid: copying its GitHub Actions automation, because this repo bans CI. Run the same scripts locally.
- **Notion Glass** (`lyfiiu/notion-glass-icons`, v1.1.3 on 2026-12-23, 20,747 icons). It is the first OSS liquid-glass rival. Learn:
  - It generates its glass tile with `tools/make_glass.py`.
  - Its in-app Request tab scans installed apps, then opens a prefilled GitHub issue or exports a ZIP.
  - It ships 282 dynamic calendar components and falls back to a dateless icon on static theme engines such as Theme Park.
  - Unthemed apps get the glass tile behind a scaled-down original icon.
  - Avoid: nothing yet.
- **Stellar_Studios "iOS 26 - icon pack"** (Play, 573K installs, ad-supported). Learn: there is real demand at roughly 40× this pack's downloads, and its listing bundles clock widgets. Avoid: ads, and Apple names in titles (see Rejected Ideas).
- **AppixoStudio "Liquid Glass 27"** and **Eatos "iPear 18"** (paid, Play). Learn: Liquid Glass 27 already markets iOS 27, while this pack stops at iOS 26. iPear 18 keeps "iOS" and "Apple" out of its name. Avoid: paywalled wallpapers and requests.
- **One4Studio and Icon Pack Studio**. Learn: One4Studio publishes launcher setup guides; the Samsung card links one. Icon Pack Studio ships a Play build and a separate sideload APK. Avoid: Pro-gated features.
- **Pixel Launcher** (Android 16 QPR2 forces themed icons onto apps that don't supply one; on-device AI icon styles since 2026-03). Learn: hand-drawn monochrome glyphs beat filtered auto-theming on quality. Avoid: pitching "uniform look", which Pixel now gives away free. It still has no third-party pack support.
- **CandyBar vs Blueprint dashboards**. Learn: CandyBar has a maintained FOSS fork (`Donnnno/candybar-foss`). Blueprint has none, and it closed "Make license checks allow F-Droid installations" as Wont Fix (#108, opened 2018-07-24). Avoid: forking Blueprint.
- **OFlow and Kyant0/AndroidLiquidGlass** (live Liquid Glass rendering). Learn: rendering parameters for a preview screen. Avoid: OFlow depends on root (LSPosed).

## Reported Issues

Tracker as of 2026-12-24: 4 issues, all icon requests; 0 PRs ever; 42 stars, 7 forks. Discussions are enabled (`has_discussions: true` in the REST API), which contradicts the CLAUDE.md note. Thread content couldn't be read without auth (**Needs live validation**).

- **#3, open, filed 2026-11-30** — Settings, with the note "Make the settings app actually look like the ios 26 icon". Traced to two causes:
  - v1.2.6 shipped Apple's Shortcuts art as Settings. This is fixed on master by `_render_settings_art` in `fetch_icons.py` (commit `039ddd5`, 2026-11-30) but not released.
  - Only `com.android.settings/com.android.settings.Settings` is mapped. The Xiaomi (`MainSettings`), Huawei (`HWSettings`) and OPPO (`OppoSettings`) launch activities are absent from `appfilter.xml`. All three exist in Arcticons' public appfilter.
  - An untracked `app/src/test/kotlin/.../StockAppsTest.kt` on the maintainer's machine already asserts these mappings and would fail today. **Verified.**
- **#4, open, filed 2026-12-07** — Settings, iOS 18. It was filed a week after the art fix landed, so it comes from users still on v1.2.6. Same causes as #3.
- **#1, closed 2026-12-11** — "Apl", package "Anaf", no Play link. The reporter never answered the maintainer's request for one.
- **#2, closed 2026-12-11** — package "appfilter.xml". The maintainer linked the appfilter and asked which app was meant; no answer.
- **Response time.** #1 and #2 were filed on 2026-10-18 and got their first maintainer reply on 2026-11-30, 43 days later. By then both reporters had gone quiet.
- **Cluster: request intake.** 4 of 4 requests lacked a usable package. The form (`.github/ISSUE_TEMPLATE/icon-request.yml`) asks for `adb shell pm dump` output and never points at the in-app request, which collects ComponentInfo itself. Its `icon-request` label does not exist on GitHub. The existing labels include `already-covered` and `enhancement`, but not `icon-request`.
- **Commit-history signal.** User-visible regressions were found late, by a user complaint or by tapping by hand:
  - Home-card links opened a browser picker from `4da75c9` (2026-07-02) through tags v1.2.1–v1.2.6, until they were fixed on 2026-12-23.
  - App Store search-term lookups shipped Apple Mail as Gmail and similar swaps until 2026-11-30.
  - Meanwhile, 41 of the 129 commits landed in 2026-07, mostly new static gates. None of those gates exercise a real tap.

## Security, Privacy, and Reliability

- **Proprietary code ships despite the copy** (**Verified**, `apkanalyzer dex packages` on the v1.2.6 release APK, SHA-256 `46547dec…bc94`).
  - Packages present: `com.android.billingclient`, `com.android.vending.licensing`, `com.github.javiersantos.piracychecker`, `com.google.android.datatransport` (CCT backend), `com.google.firebase.encoders`, and `com.google.android.gms`, including `location`, `auth`, `signin` and `places_placereport`.
  - Source: `dev.jahir:Frames:3.7.1` pulls in `billing-ktx:8.3.0` and `PiracyChecker:1.2.8`. Billing in turn brings in `transport-backend-cct:3.1.8`, `play-services-location:19.0.0` and `play-services-base/basement/tasks`.
  - `MainActivity` disables billing (`billingEnabled = false`, `getLicenseChecker()` returns null), and the manifest strips both permissions. The code and the billing `<queries>` remain.
  - Blueprint 2.6.0's Frames 3.8.0 still declares `billing-ktx:9.1.0` and `PiracyChecker:1.2.8`.
  - Exodus does not currently list datatransport as a tracker; its ETIP entry removed it "temporarily, time to investigate".
  - README, fastlane and F-Droid copy say "no … in-app purchases, or license checks". That is behaviorally true but not code-true.
- **Inherited permissions** (merged manifest): `WRITE_SETTINGS`, `POST_NOTIFICATIONS`, `RECEIVE_BOOT_COMPLETED`, `FOREGROUND_SERVICE`, `WAKE_LOCK` and `ACCESS_WIFI_STATE` come from Frames and WorkManager. With a bundled wallpaper feed, Frames' notification and worker features may be dead. **Needs live validation** before removal: WorkManager needs some of these.
- **Gradle 8.13 is end of life** (gradle.org/releases) and inside every 2026 Gradle advisory range below. The maintained 8.x line is 8.14.9 (released 2026-12-10), which gets critical bug and security fixes "until Gradle 10 ships". **Verified** on the advisory pages:
  - GHSA-586q-8676-p43g, Kotlin DSL plugin accessors code injection: ≥5.3, ≤8.14.8, fixed in 8.14.9. `buildSrc` uses `kotlin-dsl`.
  - GHSA-j5m7-59rp-24f5, resolution falls through to the next repository on a TLS failure: ≤8.14.5, fixed in 8.14.6. All three build scopes declare `google()`, `mavenCentral()` and an unfiltered `jitpack.io`.
  - GHSA-3cfg-jpcr-gfp3, version catalogs: ≤8.14.6, fixed in 8.14.7. The project doesn't use catalogs.
  - `gradle-wrapper.properties` has no `distributionSha256Sum`.
- **Kotlin Gradle plugin 2.2.21: GHSA-r937-wjx7-w2jp** (CVE-2026-53914), "Unsafe Deserialization in Kotlin Build Cache Enables Code Execution", fixed in 2.4.20-Beta1. `gradle.properties` doesn't enable build caching, so exposure is **Likely** low. The fix rides the Blueprint 2.6.0 upgrade, which needs kotlin-stdlib 2.4.20.
- **Pillow.** `requirements.txt` sets a floor of `Pillow>=10.0.0`.
  - OSV reports 63 advisories against 12.3.0, the version `dependency-audit` found installed, including GHSA-332p-7hrc-92wf (TIFF heap overflow, fixed in 13.0.0).
  - 13.0.0 leaves only GHSA-rr9w-vmjp-9cg9 (ImageMath; no `ImageMath` use anywhere in the repo).
  - `fetch_icons.py` decodes images downloaded from the network.
  - Pillow 13 drops Python 3.10.
- **`fetch_icons.py` `_download`** (`fetch_icons.py:248-271`):
  - It copies the response with no byte cap, no host allowlist (the art should come only from Apple's CDN) and no image-type check.
  - It catches only `URLError`, so a read timeout leaves a `.tmp` file behind.
  - Low risk, since this is maintainer-only tooling.
- **Positives** (**Verified**):
  - `cleartextTrafficPermitted="false"`.
  - Backup and device transfer exclude all app data.
  - Publish builds reject the committed dev keystore and verify the release certificate SHA-256.
  - The release signer is `CN=SysAdminDoc Sideload`, SHA-256 `dba1aa88e37b90155fca3135ca3b781de92c225107e47c9806e75bf88055fdd8`.
- **Legal exposure of the art.**
  - Every provenance entry says the source URL "is provenance metadata, not a license grant".
  - Apple's archived iTunes Search API documentation allows promotional content, app icons included, "only to promote store content and not for entertainment purposes". Apple's guidelines for third parties prohibit using an "Apple-owned graphic symbol, logo, or icon".
  - Apple got Themer pulled from Play in 2014 over its icons.
  - The README presents the repo as MIT without an asset carve-out.
- **Recovery and rollback.**
  - Android developer verification goes global in 2027. Registering an open-source app ties the package to the signing certificate SHA-256, so losing `IOSICONS_KEYSTORE_PATH` would mean losing the package identity.
  - Users can't roll back an icon era in the launcher if drawable names are removed. Launchers store per-app picks as pack plus drawable name (**Likely**). Any era consolidation must keep the old drawable names as aliases.

## Architecture Assessment

- **Themed layers are dead weight today** (**Verified**).
  - `*_mono` and `*_themed` (734 files) are not referenced by `appfilter.xml`, `appmap.xml`, `theme_resources.xml` or `drawable.xml`. They only survive shrinking because of `res/raw/com_sysadmindoc_iosicons_keep.xml`.
  - Lawnchair takes monochrome icons from a pack only through `res/xml/grayscale_icon_map.xml` (`LawnchairIconProvider.kt`) plus the discovery action `app.lawnchair.icons.THEMED_ICON` (`res/values/config.xml`).
  - Kvaesitso reads grayscale maps only from an allowlist of three packages.
- **Era generation is a global color grade.**
  - 31 of 57 sources use one raw file across all eras (`icon_provenance.json` `transform.color_grade`).
  - Mean per-pixel delta (Pillow, 10 core icons): ios14↔ios18 2.33%, ios16↔ios17 1.00%, ios18↔ios26_lg 18.78%.
  - Apple's documented appearances (iOS 18 default/dark/tinted; iOS 26/27 default/dark/clear/tinted) are not produced.
- **APK budget is nearly spent.** The v1.2.6 APK is 12.03 MiB against the 13.0 MiB `preflight` budget. Each era is about 0.9 MiB of PNG. Lossless WebP shrinks the iOS 18 set 37.3% (906 to 568 KiB) with identical pixels, which projects to about 2 MiB saved across all 367 files.
- **Launcher apply targets aren't unit-testable.** `LauncherApplyActivity.APPLY_TARGETS` is a private companion map, and the Lawnchair target sends the legacy `ch.deletescape.lawnchair.APPLY_ICONS`. Lawnchair `16-dev` exposes `app.lawnchair.APPLY_ICONS` (`ApplyIconPackActivity`, extra `packageName`). **Verified** in source; **Needs live validation** on a device.
- **`appfilter.xml` has duplicates.** 671 rows hold 617 unique components and 464 packages; 52 components repeat with the same drawable. `validate_appfilter.py` doesn't fail on exact duplicates. Every public count says 671.
- **Preview filters.** In `res/values/icon_pack.xml`, `icon_filters` lists `games`, whose array is empty. Blueprint uses these arrays for the Previews section (Blueprint sample `icon_pack.xml`).
- **No dynamic icons.** The appfilter has no `<calendar>` (prefix-based; Lawnchair `CustomIconPack.kt` reads `prefix`), no `dynamic-clock`, and no `iconback`/`iconmask`/`scale` fallback. Kvaesitso parses all of these; Lawnchair parses calendar and dynamic-clock only.
- **Refactor candidates.**
  - `scripts/icontool.py` (6,437 lines, 28 subcommands in one file).
  - `ShapePreviewActivity.kt` hardcodes dark colors (`BACKGROUND`, `CHIP`, …) and ignores the dashboard's light and Material You themes. Its chips are plain clickable `TextView`s with no button role.
- **Test gaps.**
  - No instrumented tests.
  - Kotlin unit tests cover `IconShapes` and `PackLinks` only.
  - The Python tests (12 files) cover tooling.
- **Docs gaps.**
  - The README advertises Shape Preview and Compare With Your Apps, which v1.2.6 doesn't have.
  - There is no fastlane `changelogs/` or `images/`.
  - The app is English-only (no `values-xx`) despite a Crowdin config.

## Rejected Ideas

- **Per-app era picker in the dashboard.** Launchers read the pack's compiled XML (confirmed in Lawnchair `CustomIconPack.kt` and Kvaesitso `AppFilterIconPackInstaller.kt`). Keep it dropped. Source: `Roadmap_Blocked.md`.
- **F-Droid submission with the current art.**
  - The Inclusion Policy requires "necessary trademark and copyright permissions".
  - The Non-Free Assets anti-feature is described for art under a restrictive license (NC or ND), which App Store art is not (**Likely**, my reading).
  - On the F-Droid forum (2025-08-11), a pack built from Google's weather icons was told: "presumably dumped from the proprietary Google apps/website? This won't pass inclusion criteria."
  - It would also need billing and GMS removed ("strictly forbidden").
  - Sources: f-droid.org Inclusion_Policy and Anti-Features; the F-Droid forum Google Weather Icons thread.
- **Google Play listing with the current art.** The Play IP policy forbids "fan art indistinguishable from the original"; Apple got Themer pulled from Play in 2014. Sources: Play IP policy, Android Police 2014-02-10.
- **IzzyOnDroid.** "there should be no proprietary components", and billing isn't essential to an icon pack. Revisit only after a billing-free build exists. Source: IzzyOnDroid AppInclusionPolicy.
- **Forking Blueprint or moving to CandyBar-FOSS to reach F-Droid.** XL effort, and F-Droid stays blocked by the art anyway. Source: Blueprint #108 (Wont Fix); Arcticons `app/build.gradle`, whose non-Play flavors build on `candybar-foss`.
- **Custom Compose dashboard (Lawnicons-style).** XL. Blueprint's open tracker shows one bug (#340) and no Android 14–17 breakage.
- **Pixel Launcher apply card.** There is still no third-party pack support. Sources: Android Authority 2026-04-15, axolauncher 2026-10-30.
- **Historically accurate iOS 14–17 art.** There is no licensed source, and it would compound the legal exposure. Prefer Apple's documented appearance modes.
- **APCA as the themed-icon gate.** The WCAG 3 contrast algorithm "is yet to be determined" (W3C WD 2026-09-10). Keep WCAG 2.2's 3:1 for non-text contrast.
- **A Kvaesitso grayscale map from this pack.** Kvaesitso hard-codes a three-package allowlist (`GrayscaleMapIconPackInstaller.kt`). It would need an upstream change, so this stays a "maybe" until a user asks.
- **HyperOS support via HyperIcons.** Verified only with CandyBar packs, and it needs an ADB grant. Don't promise it in copy.
- **Live glass rendering (OFlow).** Root-only (LSPosed).
- **Paid priority requests** (One4Studio, Arcticons Ko-fi). Four requests in the nine months since the repo was created (2026-03-31) don't justify a queue, and it would clash with the no-IAP copy.
- **`org.icontheme.*` Material You categories** (Lawnicons manifest). They describe packs whose colors follow Material You; this pack's raster art doesn't.
- **Translations now.** The UI is English-only (`values/` only) with a `crowdin.yml` in place. All 4 issues are in English and none asks for a language. Revisit on the first translation request.
- **Crash or usage telemetry.** It would break the no-analytics promise. Apply failures already copy a diagnostic to the clipboard (`LauncherApplyActivity.copyDiagnostics`), which is enough for a pack this size.
- **Categories with no surface here.** The app has no plugin system (launcher intents are its integration surface, covered above), no accounts or shared state, and no network calls of its own, so plugin-ecosystem, multi-user and offline work were considered and left out. Work-profile and tablet behavior were not tested (**Needs live validation**).

## Sources

Repo and tracker
- https://api.github.com/repos/SysAdminDoc/iOSIconPack
- https://api.github.com/repos/SysAdminDoc/iOSIconPack/issues?state=all&per_page=100
- https://api.github.com/repos/SysAdminDoc/iOSIconPack/releases?per_page=20
- https://github.com/SysAdminDoc/iOSIconPack/releases/download/v1.2.6/iOSIconPack-v1.2.6-release.apk

Dashboards and dependencies
- https://api.github.com/repos/jahirfiquitiva/Blueprint/releases?per_page=2
- https://raw.githubusercontent.com/jahirfiquitiva/Blueprint/sample/app/src/main/res/values/icon_pack.xml
- https://github.com/jahirfiquitiva/Blueprint/issues/340
- https://github.com/jahirfiquitiva/Blueprint/issues/108
- https://repo1.maven.org/maven2/dev/jahir/Blueprint/2.6.0/Blueprint-2.6.0.pom
- https://repo1.maven.org/maven2/dev/jahir/Kuper/2.7.0/Kuper-2.7.0.pom
- https://repo1.maven.org/maven2/dev/jahir/Frames/3.8.0/Frames-3.8.0.pom
- https://dl.google.com/android/maven2/com/android/billingclient/billing/8.3.0/billing-8.3.0.pom
- https://github.com/zixpo/candybar
- https://github.com/Donnnno/candybar-foss

Competitors and request tooling
- https://github.com/Arcticons-Team/Arcticons
- https://github.com/Arcticons-Team/Arcticons/issues/3770
- https://raw.githubusercontent.com/Arcticons-Team/Icon-Request-Dashboard/main/README.md
- https://raw.githubusercontent.com/Arcticons-Team/Crowdsource_Appfilter/main/README.md
- https://raw.githubusercontent.com/Arcticons-Team/Arcticons/main/newicons/appfilter.xml
- https://raw.githubusercontent.com/Arcticons-Team/Arcticons/main/app/build.gradle
- https://github.com/LawnchairLauncher/lawnicons
- https://github.com/LawnchairLauncher/lawnicons/issues/4452
- https://raw.githubusercontent.com/LawnchairLauncher/lawnicons/develop/app/src/main/AndroidManifest.xml
- https://raw.githubusercontent.com/Delta-Icons/android/master/README.md
- https://raw.githubusercontent.com/Delta-Icons/android/master/.github/workflows/update_requests.yml
- https://github.com/Delta-Icons/android/releases/tag/v2.23.0-beta.2
- https://raw.githubusercontent.com/lyfiiu/notion-glass-icons/main/README.md
- https://github.com/lyfiiu/notion-glass-icons/releases
- https://raw.githubusercontent.com/Kaiserdragon2/IconRequest/master/README.md
- https://appgoblin.info/apps/com.debojyoti.ios16_icpack
- https://appgoblin.info/apps/com.liquid.glass.pro
- https://appgoblin.info/apps/com.eatos.ipux
- https://appgoblin.info/apps/one4studio.iconpack.aresarctic
- https://www.iconpackstudio.com/
- https://github.com/Kostubet/OFlow
- https://github.com/Kyant0/AndroidLiquidGlass

Launchers and Android platform
- https://raw.githubusercontent.com/LawnchairLauncher/lawnchair/16-dev/lawnchair/AndroidManifest.xml
- https://raw.githubusercontent.com/LawnchairLauncher/lawnchair/16-dev/lawnchair/src/app/lawnchair/ui/ApplyIconPackActivity.kt
- https://raw.githubusercontent.com/LawnchairLauncher/lawnchair/16-dev/lawnchair/src/app/lawnchair/icons/LawnchairIconProvider.kt
- https://raw.githubusercontent.com/LawnchairLauncher/lawnchair/16-dev/lawnchair/src/app/lawnchair/icons/iconpack/CustomIconPack.kt
- https://raw.githubusercontent.com/LawnchairLauncher/lawnchair/16-dev/lawnchair/res/values/config.xml
- https://github.com/LawnchairLauncher/lawnchair/releases/tag/v16.0.0-beta1.0
- https://raw.githubusercontent.com/MM2-0/Kvaesitso/main/services/icons/src/main/java/de/mm20/launcher2/icons/loaders/AppFilterIconPackInstaller.kt
- https://raw.githubusercontent.com/MM2-0/Kvaesitso/main/services/icons/src/main/java/de/mm20/launcher2/icons/loaders/GrayscaleMapIconPackInstaller.kt
- https://docs.smartlauncher.net/work-with-smart-launcher/icon-packs
- https://developer.android.com/develop/ui/views/launch/icon_design_adaptive
- https://www.androidauthority.com/pixel-launcher-custom-icons-poll-results-3657652/
- https://9to5google.com/2026/03/03/pixel-homescreens-are-getting-custom-icons-but-googles-keeping-them-locked-to-ai/
- https://9to5google.com/2025/09/16/android-16-auto-themed-icons-apps-cant-opt-out/
- https://www.axolauncher.com/blog/android-17-customization-features
- https://9to5google.com/2025/09/08/nova-launcher-shutting-down/
- https://9to5google.com/2026/01/20/nova-launcher-new-owners-ads/
- https://news.ycombinator.com/item?id=46686655
- https://www.one4studio.com/blog/custom-packs-samsung-oneui
- https://github.com/stbenjam/HyperIcons
- https://developer.android.com/developer-verification
- https://developer.android.com/developer-verification/guides/faq
- https://developer.android.com/developer-verification/guides/open-source-app-registration
- https://developer.android.com/developer-verification/guides/limited-distribution

Apple design
- https://developer.apple.com/tutorials/data/design/human-interface-guidelines/app-icons.json
- https://developer.apple.com/tutorials/data/documentation/xcode/configuring-your-app-icon.json
- https://developer.apple.com/videos/play/wwdc2025/220
- https://developer.apple.com/videos/play/wwdc2025/361
- https://developer.apple.com/videos/play/wwdc2026/102/
- https://developer.apple.com/videos/play/wwdc2026/8012/
- https://www.apple.com/newsroom/2026/09/major-updates-for-apples-software-platforms-are-now-available/
- https://9to5mac.com/2025/07/31/new-ios-26-iphone-apps-icons-compared/
- https://liamrosenfeld.com/posts/apple_icon_quest/
- https://www.w3.org/TR/WCAG22/
- https://www.w3.org/TR/wcag-3.0/
- https://android.googlesource.com/platform/frameworks/libs/systemui/+/refs/heads/main/iconloaderlib/res/values-v31/colors.xml

Policy and legal
- https://www.apple.com/legal/intellectual-property/guidelinesfor3rdparties.html
- https://developer.apple.com/library/archive/documentation/AudioVideo/Conceptual/iTuneSearchAPI/index.html
- https://support.google.com/googleplay/android-developer/answer/9888072
- https://www.androidpolice.com/2014/02/10/apple-copyright-complaint-gets-themer-pulled-from-google-play-might-not-be-back-for-a-few-weeks/
- https://f-droid.org/docs/Inclusion_Policy/
- https://f-droid.org/docs/Anti-Features/
- https://forum.f-droid.org/t/google-weather-icons-v4-pack-open-source-icon-pack-for-breezy-weather/33056
- https://izzyondroid.org/docs/general/AppInclusionPolicy/
- https://gitlab.com/fdroid/fdroidserver/-/raw/master/fdroidserver/scanner.py
- https://etip.exodus-privacy.eu.org/trackers/3bc11db6-499b-441b-84c4-5266063229c1

Build, dependencies and security
- https://gradle.org/releases/
- https://docs.gradle.org/current/userguide/gradle_wrapper.html
- https://docs.gradle.org/current/userguide/upgrading_major_version_9.html
- https://docs.gradle.org/current/userguide/filtering_repository_content.md
- https://docs.gradle.org/current/userguide/securing_build_tool.md
- https://docs.gradle.org/8.14.9/userguide/dependency_verification.html
- https://services.gradle.org/distributions/gradle-8.14.9-bin.zip.sha256
- https://github.com/gradle/gradle/security/advisories/GHSA-586q-8676-p43g
- https://github.com/gradle/gradle/security/advisories/GHSA-j5m7-59rp-24f5
- https://github.com/gradle/gradle/security/advisories/GHSA-3cfg-jpcr-gfp3
- https://api.osv.dev/v1/vulns/GHSA-r937-wjx7-w2jp
- https://api.osv.dev/v1/vulns/GHSA-332p-7hrc-92wf
- https://api.osv.dev/v1/query
- https://pypi.org/pypi/Pillow/json
- https://pillow.readthedocs.io/en/stable/releasenotes/13.0.0.html
- https://developer.android.com/build/releases/agp-9-0-0-release-notes
- https://developer.android.com/build/releases/gradle-plugin
- https://kotlinlang.org/docs/releases.html
- https://github.com/ImranR98/Obtainium/releases
- https://raw.githubusercontent.com/ImranR98/Obtainium/main/assets/translations/en.json
- https://raw.githubusercontent.com/ImranR98/Obtainium/main/lib/app_sources/app_source.dart

## Open Questions

1. **Era strategy.**
   - Option A: keep iOS 14–17 as color-graded variants and say so.
   - Option B: retire them and use their space (about 3.7 MiB of PNG) for distinct appearance sets: iOS 27, and iOS 18 Dark and Tinted.
   - This decides the order of the P2 appearance items. Retiring them needs drawable-name aliases so users' saved per-app picks survive.
2. **Art legality, long term.** Should the pack stay GitHub-only with App Store artwork, or invest in redrawn Apple first-party icons? Redrawn art is the only path to a Play or F-Droid flavor.
3. **Developer verification.** Will the maintainer register `com.sysadmindoc.iosicons` (cert `dba1aa88…fdd8`) before the 2027 global rollout? Full distribution costs $25 and needs government ID. A limited-distribution account exists for developers who won't provide ID, and there is an open-source registration flow. Unregistered apps will need each user's one-time advanced flow or ADB.
4. **Fallback masking.** Kvaesitso honors `iconback`/`iconmask`, but Smart Launcher's docs say a pack "must not provide … any mask, back, overlay, scalefactor" if it wants Smart Launcher's color features. Is the trade-off acceptable?
