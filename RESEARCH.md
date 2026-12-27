# Research — iOS Icon Pack
Date: 2026-12-27 — replaces all prior research. Checked against master `0fe39b7` and release v1.2.7. Dates are US Eastern.

Confidence labels: **Verified** (checked in code, a build, an emulator run or the source page during this pass), **Likely**, **Needs live validation**.

## Executive Summary

1. **The website advertises icons that no release contains** (**Verified**). Pages builds from master `/docs`, and the gallery shows 11 sets. Release v1.2.7 (2026-12-24) ships six: iOS 14–18 and iOS 26 Liquid Glass. `git ls-tree v1.2.7` holds 0 `ios27_` files, but the gallery shows 57 of them, plus 57 each for iOS 18 Dark, iOS 18 Tinted, iOS 26 Clear and iOS 26 Tinted: 285 icons in all. The master README says "seven visual eras". Someone who installs from the README link gets none of the five newer sets. `gen_gallery.py` only warns when the release channel is broken, never when master is ahead of it.
2. **The icon-request attachment breaks on Android 18** (**Verified** in the platform docs and Blueprint bytecode). "Starting in Android 18, the system will no longer automatically grant" read access to URIs sent with `ACTION_SEND`. Blueprint's `EmailBuilder` attaches the request ZIP as `EXTRA_STREAM` without `FLAG_GRANT_READ_URI_PERMISSION`. It grants the URI only to the package `resolveActivity` returns, which is the system resolver whenever more than one app can take the share. `MainActivity.startActivity` already rewrites Blueprint's outgoing intents and can add the flag.
3. **Lawnchair 16 changed how themed icons pick a source** (**Verified**, PR #7701 merged 2026-12-18, in 16 Beta 1 of 2026-12-23). The default order is "Supported apps" first, then "Themed icon pack" (`pref_prioritizeThemedIconSource` defaults to false). So an app's own monochrome icon beats this pack's monochrome layer unless the user moves the pack to the top. The README only says to pick the pack. Open PR #7697 would draw the pack's `iconback` behind unmapped apps without shaping it, and `iconback_tile` is a fully opaque 192×192 square.
4. **The glyph and monochrome vectors are 92% duplicates** (**Verified**). The 652 `glyph_*` and 652 `*_mono` files each hold only 53 distinct shapes. Era copies differ only in a comment line. The release APK stores 1,229 resource XML entries that are byte-for-byte copies of other entries, 0.65 MiB compressed, against 0.76 MiB of headroom under the 13 MiB budget (release APK 12.24 MiB). Merging them makes room for new icons. It also shrinks the Glyph category, where each app's glyph appears 11 times. And it brings the home summary ("1279 icons") closer to the card ("Browse 652 Icons").
5. **The About screen hides the pack's own credits** (**Verified**, javap of Frames 3.8.0). `AboutActivity` shows designer credits only when the five `credits_*` arrays have equal lengths. The pack defines titles, descriptions and links with 2 entries each, leaves photos empty and has no `credits_buttons`. The screen still says "contact its designer(s), listed above".
6. **Glyphs vanish in the light theme** (**Verified** on an API 36 emulator). Choose Appearance → Light and the Glyph category is white on near-white. iOS 26 Clear is faint but readable after its earlier contrast fix.
7. **Cheap coverage is still on the table** (**Verified**). Nova's keyword components (`:PHONE`, `:SMS`, `:CAMERA`, `:BROWSER`, `:CLOCK`, `:CALENDAR` and others) theme a phone maker's own system apps with one line each. Arcticons uses 12, this pack 0. The pack registers no Motorola apply action (CandyBar's manifest declares `com.motorola.launcher.ACTION_ICON_PACK`), and Blueprint's maintainer says packs that Moto Launcher misses lack configuration files (#336). Apple stock-app art (Contacts, Reminders, Voice Memos, Podcasts, Books, Home, Find My and others) resolves from Apple's lookup API by bundle ID, but the pack has none. On a stock API 36 emulator, Compare matched 15 of 21 apps, with Contacts using the Phone icon.
8. **The request form and CONTRIBUTING lag the catalog** (**Verified**). The form's "Which iOS looks" dropdown lists six of the eleven sets. CONTRIBUTING still says "six icon generations" and "10 icons have LG variants".
9. **Competition** (**Verified**). A second open-source iOS 27 pack appeared on 2026-12-15 (Para Pack: 369 drawables, no fallback, 100 downloads). Droplet (1,774 downloads of v2.9.3) brings Liquid Glass to Samsung, this pack's weakest platform. A leading closed iOS pack (about 573K installs, ad-supported) has not updated since 2026-02-16. Missing apps were the most common complaint found, about paid packs too. This pack's edge is a free, open, themed and dynamic catalog. Its gap is coverage.

**Tiers**
- **Now:** label unreleased sets on the site and README (1); explicit URI grant for the request ZIP (2); Lawnchair 16 setup note (3); About credits (5); request form looks and CONTRIBUTING text (8).
- **Next:** merge duplicate vectors and fix the counts (4); glyph edge for the light theme (6); `iconback_tile` corners (3); keyword components and the Motorola action (7); tests for the remaining apply targets; reproduce Blueprint #340 on API 33; Lawnchair install fallback; a pointer from the v1.2.6 release page.
- **Later:** Apple stock-app icons, once the vector merge frees space (7); Compare list of uncovered apps; the neutral one-tap apply intent (Kvaesitso #2135); AGP 9.6 prep; Pillow 13.1.0 floor; an upstream Blueprint fix for labels; checking the request link in the GitHub Android app.
- **Under consideration:** a Liquid Glass-first build; KWGT or native widgets; a glass `iconupon` for unmapped apps; a public ranked request list; app-shortcut records; OnePlus native dynamic icons; root routes for Pixel in the README.

## Product Map

- **What it is:** an Android icon pack (`com.sysadmindoc.iosicons`, v1.2.7, versionCode 19) on the Blueprint 2.6.0 dashboard (Frames 3.8.0, Kuper 2.7.0). minSdk 26, targetSdk 36, compileSdk 37. AGP 9.5.3, Gradle 9.9.4 (wrapper checksum pinned), Kotlin 2.5.0, dependency verification on. Billing and PiracyChecker are excluded from Blueprint, and `verifyNoStoreLibraries` keeps them out.
- **Catalog (master):** 57 apps in 11 sets, which are iOS 14, 15, 16, 17, 18, iOS 26 Liquid Glass and iOS 27, plus iOS 18 Dark and Tinted and iOS 26 Clear and Tinted. With 25 third-party `tp_` icons that makes 652 WebP rasters, plus 652 mono, 652 themed and 652 glyph vectors. `appfilter.xml` has 706 component rows (687 unique) across 497 packages. The `tp_` rasters stay out of `drawable.xml` by design (CONTRIBUTING.md), so the dashboard can't browse them, though their glyphs are listed.
- **Dynamic and fallback:** `<calendar prefix="ios18_calendar_">` and a `dynamic-clock` (iOS 18 art only), `grayscale_icon_map.xml` for Lawnchair's themed icons, and `iconback`/`iconmask`/`scale 0.75` for unmapped apps.
- **App surfaces:** 15 home cards. Shape Preview crops every era to launcher shapes. Compare With Your Apps matches launcher activities against appfilter. Apply cards cover Lawnchair, Niagara, Smart, Action, OnePlus, Projectivy, ADW, Apex, Nova and Samsung One UI. There are 6 bundled wallpapers, a request flow (ZIP by email, or a GitHub issue form) and an Obtainium install link.
- **Distribution:** GitHub Releases (one signed APK) and Obtainium. The default mapping is iOS 18; `scripts/set_era.py` builds whole-pack era variants.
- **Usage signal (2026-12-27):**
  - Downloads: v1.2.7 has 941. v1.2.6 has 14,692, and 138 of those came after v1.2.7 shipped.
  - Traffic, 2026-12-12 to 12-25: 10,102 views and 4,377 unique visitors. Google sent 4,452 views. The busiest pages were the repo root (5,151 views) and `/releases/tag/v1.2.6` (2,335).
  - Community: 45 stars, 7 forks, Discussions on with 0 threads.

## Competitive Landscape

- **Para Pack** (`harshpreeetsingh/iOS-Icon-Pack`, v1.0.00 2026-12-15): another open-source iOS 27 pack. 369 drawables, 589 appfilter rows, mostly Indian brands, no `iconback`. Learn: regional brands are a niche. Avoid: shipping without a fallback for unmapped apps.
- **Droplet** (`teamallgit/Droplet`, v2.9.3 2026-11-24, 1,774 downloads): an iOS 26 Clear pack for Samsung One UI, plus an LSPosed module for live refraction and tint sliders. Its Theme Park steps say to keep "Shape unmodified and Effects set to None". Learn: Samsung users need exact Theme Park settings. Avoid: root-only features.
- **Vitreous** (`pollnull/Vitreous`, 2026-12-14) and **HomeTint** (`ShiomiMio/HomeTint`, 2026-12-23): root modules that build or apply packs on the phone. HomeTint applies a pack's calendar, clock, back plate, mask and keyword icons in Pixel Launcher. Learn: root users can get this pack's dynamic icons on Pixel. Avoid: depending on root.
- **Arcticons** (16.0.0, 2026-12-13, 16,007 icons). Its appfilter has 52,762 rows and uses 12 keyword components; this release "added support for 1129 apps using existing icons". Learn: mapping more components to existing art is the cheapest way to cover more apps. Avoid: its 70 MB raster variants (Arcticons #3770).
- **Delta Icons** (v2.23.0-beta.2, 2026-12-20, 14,606 icons). `contribs/requests.yml` starts "# 760 requested apps pending" and keeps a request count per app. Learn: a ranked backlog built by a local script. Avoid: CI automation.
- **Notion Glass** (`lyfiiu/notion-glass-icons`, v1.1.5 2026-12-27): turns GitHub issue requests into releases within days. In v1.1.4 it found that the GitHub Android app ignores YAML issue-form query parameters, and moved to Markdown `?title=&body=` prefill. Learn: test the request link in the GitHub app. Avoid: nothing noted.
- **Stellar_Studios "iOS 26 - icon pack"** (about 573K installs, last updated 2026-02-16, ads, "2400+" icons, analog and digital widgets). Learn: demand is large, and widgets sell; glass widget apps report 1M+ installs (liquidglassdesign.com, updated 2026-12-25). Avoid: ads.
- **iGlass OS, Liquid Glass 27, iLiquid** (paid or with in-app purchases, about 7K–22K installs). Learn: iGlass lists "Icon Masking / Background for missing icon apps" as a feature, which this pack already has. Avoid: paywalled requests.
- **Lawnchair 16** (Beta 1, 2026-12-23): the launcher the README recommends first. It changed themed-icon priority (PR #7701), has an open PR to apply the pack to every app (#7697), and has open reports of per-app picks failing (#7813, #7842). Learn: re-check setup copy every Lawnchair beta.
- **Kvaesitso**: the other recommended launcher. Its maintainer asked for an open, launcher-neutral apply intent (#2135, 2026-12-23), and the same proposal went to KISS (#2916). Learn: a pack can adopt it early.
- **Supernova** (`tanujnotes/Supernova`, AGPL, 927 stars, created 2026-10-14, v0.3.6 2026-12-22): a fast-growing open launcher that reads fallback tags. People leaving Nova get pointed to it (lemdro.id thread, 2026-12-22), and one report there is about a light/dark pack that stopped following the system theme (#288). Learn: test the pack in it.
- **Smaller ideas seen:** Glossy3DMaskIcons dresses every app in glass using only `iconback`/`iconmask`/`iconupon`. Global Icon Pack themes app shortcuts through `package@` appfilter rows. Renkin lets users mix icons from several installed packs. The Frosted HD Dark 2 pack keeps a 110-launcher compatibility table. Learn: a glass `iconupon` and shortcut rows are cheap extras (Under consideration).
- **Pixel Launcher**: still no third-party pack picker. Android 16 QPR2 auto-themes icons, and Pixel has had AI icon styles since 2026-03 (axolauncher 2026-10-30). Learn: keep the README's Pixel line explicit; root routes exist (Pixel Launcher Enhanced v2.1.4, HomeTint).

## Reported Issues

- **Tracker** (all 4 issues, 0 PRs ever):
  - #1 and #2 (2026-10-18) gave no usable app ("Apl"/"Anaf", "appfilter.xml"). Both were closed 2026-12-11.
  - #3 (2026-11-30) and #4 (2026-12-07) both ask for Settings. The owner replied on 2026-12-24 that v1.2.7 redraws Settings, and asked #4 which phone. Both are waiting on their reporters.
  - Two of four reporters typed "Settings" as the package name, and all four picked iOS 18, the first option in the dropdown. The form already makes the package optional, so OEM Settings coverage is the real gap. Keyword components and more component rows address it.
- **Upstream: Blueprint #340** (2026-11-17, open, no maintainer reply): 2.6.0 crashes when a user opens a second icon category, in an R8 build on Android 13. Not reproduced here: a minified release build on an API 36 emulator opened the iOS 18 category three times, `IconsCategoryActivity` resumed each time, and the crash buffer stayed empty. **Needs live validation** on API 33.
- **Upstream: Lawnchair** #7813 (2026-12-25) and #7842 (2026-12-26): on 16 Beta 1, per-app icon picks don't apply, or don't apply when dynamic themed icons are on. #7856 (2026-12-26) asks to turn off "Icons from supported apps" when a themed pack is chosen. #7728 (2026-12-19): three Eatos packs crash Lawnchair 15 Beta 3 on Android 11 Go.
- **Upstream: Kvaesitso #2100** (2026-12-09): updated apps lost their pack icon on Android 17. Closed as completed the same day.
- **From the emulator pass (API 36, release build):**
  - Icon labels come from drawable names: "Ios18 Amazon", "Ios18dark …", "Glyph Ios14 …" (truncated). Category titles read "IOS 18". Blueprint formats both and reads no display-name attribute.
  - Blueprint's Apply tab lists dead launchers (AIO, Go, Google Now, LG Home, Lucid and others).
  - Settings show Wi-Fi-only download and thumbnail-quality options although every wallpaper is bundled. Frames has no flag to hide them.
- **Samsung setup:** Theme Park needs the pack applied again after each update (README already says so). Where Theme Park isn't offered, One4Studio's guide (updated 2026-12-14) covers the Fine Lock and NiceLock route. Theme Park's Glass effect skipped some icons (liquidglassdesign.com, 2026-12-19), and Droplet tells users to set Effects to None. Arcticons' troubleshooting page adds a ColorOS fix: clear the System Launcher cache when icons shuffle.
- **Community:** users accept missing apps as normal but notice them (lemmy.world, 2026-12-20). Play reviews of paid iOS packs complain about missing apps and "solid white blobs" (search snippets only, weak signal).

## Security, Privacy, and Reliability

- **Android 18 URI grants** (**Verified**): see Executive Summary item 2. To test, turn on StrictMode `detectImplicitUriPermissionGrant()` in a debug build and send a request.
- **Dependencies** (**Verified** 2026-12-27):
  - Gradle 9.9.4 has the fix for GHSA-882j-w269-vr32 (published 2026-12-10; `includeModule` matched by regex, affected ≤ 9.9.3).
  - Pillow GHSA-rr9w-vmjp-9cg9 (published 2026-12-21) has no fix in 13.0.0, the latest release. `dependency-audit` already lists it as unreachable and fails once any script imports `PIL.ImageMath`. The draft 13.1.0 notes have a Security section. Pillow's RELEASING.md says releases come "quarterly on January 2nd, April 1st, July 1st and October 15th".
  - OSV reports no advisories for the other pins (AGP 9.5.3, KGP 2.5.0, junit 4.13.2, androidx.test).
- **Toolchain drift:**
  - AGP 9.6.0-rc01 (2026-12-15) needs build-tools 37.0.0 and Gradle 9.9.3. KGP 2.5.0 with Gradle 9.9.4 is outside both projects' published test matrices. **Likely** harmless, since it builds and tests clean here.
  - Frames 3.8.0's POM still declares PiracyChecker 1.2.8 and billing-ktx 9.1.0, which the exclusion handles.
- **Permissions:** Frames and WorkManager bring in `INTERNET`, `WRITE_SETTINGS`, `POST_NOTIFICATIONS`, `RECEIVE_BOOT_COMPLETED` and `FOREGROUND_SERVICE`. Frames requests notification permission only when a OneSignal ID is set, and the pack sets none (javap). The first launch of the release build on API 36 still showed a notification prompt, so its source is open (**Needs live validation**).
- **Privacy:** no analytics and no network calls of the pack's own. The request ZIP holds package names and device details, and goes out only when the user sends it.
- **Legal exposure of the art:** unchanged since the last pass. The art comes from App Store icons, and Apple took down iOS lookalikes before (Themer, 2014). Apple's trademark list as of 2026-12-17 doesn't include "Liquid Glass". Apple's HIG change log added "app icon format options" on 2026-10-28 and lists the appearances default, dark, clear light, clear dark, tinted light and tinted dark.
- **Reliability:**
  - The release APK is 12.24 MiB against a 13.0 MiB budget, so 0.76 MiB is left. Each new app costs about 11 WebPs plus vectors.
  - The vector merge (Executive Summary item 4) must keep the old drawable names as aliases. Launchers store per-app picks as pack plus drawable name, and `grayscale_icon_map.xml` and the themed wrappers reference the mono names.

## Architecture Assessment

- **Duplicated vector layers.** `gen_monochrome.py` and `gen_glyph_variants.py` write one file per era per app from shared sources, even where the shape is the same. Android `<drawable name="…">@drawable/…</drawable>` aliases in `values/` cost almost nothing and keep every old name working.
- **Release-awareness.** `gen_gallery.py` reads `release-channel.json`, which says whether the latest release has its APK. It knows nothing about which drawables that release contains. `git ls-tree <latest tag>` (or a small manifest written by `preflight`) gives the shipped set.
- **Outgoing intents.** `MainActivity.startActivity(intent, options)` already rewrites Blueprint's legacy Lawnchair action and `iosiconpack://` links. It is the one place to add URI grant flags without forking Blueprint.
- **Apply targets.** Lawnchair's intent building is unit-tested (`LauncherIntentsTest`); the other nine `APPLY_TARGETS` are not. Fallbacks for a missing launcher open `market://` and then a Play web URL for every target except Samsung, which uses `fallbackUrl`. Lawnchair's fallback is `app.lawnchair`, the package of its GitHub build.
- **Dashboard limits from Blueprint:** labels come from drawable names, category titles go through the same formatter, there is no per-category background (the cause of the light-theme glyph problem), and settings can't be hidden. Each needs an upstream change or the art itself to adapt.
- **Tests:** 21 Python test files, 4 Kotlin unit tests (`IconShapes`, `LauncherIntents`, `PackLinks`, `StockApps`) and one instrumented test (`HomeCardsTest`). Nothing checks that the request form's looks match the catalog, that the credits arrays line up, or how the art contrasts with the light theme.
- **Accessibility:** the light-theme glyph contrast (Executive Summary item 6) is the only defect found. Shape Preview sets content descriptions and a polite live region. TalkBack was not run this pass (**Needs live validation**).
- **Docs drift:** CONTRIBUTING's era text and the request form (Executive Summary item 8), and the master README's era count against the latest release (item 1).

## Rejected Ideas

- **Owner rule: GitHub Releases and sideload only.**
- **Per-app era picker in the dashboard.** Launchers read the pack's compiled XML (Lawnchair `CustomIconPack.kt`, Kvaesitso `AppFilterIconPackInstaller.kt`). It stays dropped (`Roadmap_Blocked.md`).
- **Listing in `offa/android-foss`.** Its criteria include "No proprietary elements", and the pack's art comes from Apple icons.
- **Exporting vendor theme formats** (MTZ, HWT, ITZ, ColorOS; tusi-icons framework). These are closed formats, each needing its own testing on that vendor's phones, for a 57-app catalog.
- **Forking Blueprint to fix labels or hide settings.** One upstream PR is cheaper (see Later).
- **A live glass preview with Haze or Kyant0 backdrop.** Haze's glass API needs compileSdk 37.1, and the preview would serve only Shape Preview.
- **Pixel Launcher apply card.** No third-party pack support (axolauncher, 2026-10-30).
- **Telemetry, ads or paid requests.** They would break the README's promises.
- **`org.icontheme.*` categories and the Lawnicons ContentProvider proposal (#4094).** There is no consensus among launchers yet. Watch only.
- **A Kvaesitso grayscale map.** Kvaesitso hard-codes a three-package allowlist.
- **Translations now.** The UI is English-only with a `crowdin.yml` in place, and none of the 4 issues asks for a language. Revisit on the first request.
- **Plugin system, multi-user or offline work.** The pack has no accounts, no shared state and no network features of its own. Launcher intents are its integration surface, covered above. Work profiles and tablets are still untested (**Needs live validation**).

## Sources

**Project**
- https://github.com/SysAdminDoc/iOSIconPack/issues/1
- https://github.com/SysAdminDoc/iOSIconPack/issues/2
- https://github.com/SysAdminDoc/iOSIconPack/issues/3
- https://github.com/SysAdminDoc/iOSIconPack/issues/4
- https://github.com/SysAdminDoc/iOSIconPack/releases/tag/v1.2.7
- https://github.com/SysAdminDoc/iOSIconPack/releases/tag/v1.2.6
- https://sysadmindoc.github.io/iOSIconPack/
- https://api.github.com/repos/SysAdminDoc/iOSIconPack/traffic/views

**Launchers and dashboards**
- https://github.com/LawnchairLauncher/lawnchair/pull/7701
- https://github.com/LawnchairLauncher/lawnchair/pull/7697
- https://github.com/LawnchairLauncher/lawnchair/issues/7856
- https://github.com/LawnchairLauncher/lawnchair/issues/7813
- https://github.com/LawnchairLauncher/lawnchair/issues/7842
- https://github.com/LawnchairLauncher/lawnchair/issues/7728
- https://github.com/LawnchairLauncher/lawnchair/releases/tag/v16.0.0-beta1.0
- https://github.com/MM2-0/Kvaesitso/issues/2135
- https://github.com/MM2-0/Kvaesitso/issues/2100
- https://github.com/Neamar/KISS/issues/2916
- https://github.com/tanujnotes/Supernova
- https://github.com/tanujnotes/Supernova/issues/288
- https://github.com/LawnchairLauncher/lawnicons/issues/4094
- https://github.com/teslacoil/Example_NovaTheme
- https://github.com/zixpo/candybar
- https://github.com/jahirfiquitiva/Blueprint/issues/340
- https://github.com/jahirfiquitiva/Blueprint/issues/336
- https://github.com/ShiomiMio/HomeTint
- https://github.com/Mahmud0808/PixelLauncherEnhanced
- https://github.com/RichardLuo0/global-icon-pack-android

**Icon packs**
- https://github.com/harshpreeetsingh/iOS-Icon-Pack
- https://github.com/teamallgit/Droplet
- https://github.com/pollnull/Vitreous
- https://github.com/lyfiiu/notion-glass-icons/blob/main/CHANGELOG.md
- https://github.com/Arcticons-Team/Arcticons/releases/tag/16.0.0
- https://raw.githubusercontent.com/Arcticons-Team/Arcticons/main/app/src/main/res/xml/appfilter.xml
- https://github.com/Arcticons-Team/Arcticons/issues/3770
- https://github.com/Delta-Icons/android/releases/tag/v2.23.0-beta.2
- https://raw.githubusercontent.com/Delta-Icons/android/master/contribs/requests.yml
- https://github.com/renkindevbugs/Renkin
- https://github.com/jxhxn-glitched/Frosted-HD-Dark-2-IconPack-from-G1itched
- https://github.com/Lui05dk/Glossy3DMaskIcons
- https://github.com/Brhiza/tusi-icons
- https://appgoblin.info/apps/com.debojyoti.ios16_icpack
- https://appgoblin.info/apps/com.italiano.iglass
- https://appgoblin.info/apps/com.liquid.glass.pro
- https://appgoblin.info/apps/com.eatos.iliquidos
- https://liquidglassdesign.com/blog/liquid-glass-android

**Lists and community**
- https://github.com/offa/android-foss
- https://lemmy.world/post/55939088
- https://lemdro.id/post/50323699
- https://www.one4studio.com/blog/custom-packs-samsung-oneui
- https://liquidglassdesign.com/blog/liquid-glass-samsung
- https://docs.arcticons.com/troubleshooting
- https://www.axolauncher.com/blog/android-17-customization-features

**Platform**
- https://developer.android.com/about/versions/17/behavior-changes-all
- https://developer.android.com/build/releases/agp-9-6-0-release-notes
- https://developer.apple.com/tutorials/data/design/human-interface-guidelines/app-icons.json
- https://www.apple.com/legal/intellectual-property/trademark/appletmlist.html

**Security and dependencies**
- https://github.com/gradle/gradle/security/advisories/GHSA-882j-w269-vr32
- https://github.com/advisories/GHSA-rr9w-vmjp-9cg9
- https://raw.githubusercontent.com/python-pillow/Pillow/main/RELEASING.md
- https://raw.githubusercontent.com/python-pillow/Pillow/main/docs/releasenotes/13.1.0.rst
- https://pypi.org/pypi/pillow/json
- https://api.osv.dev/v1/query

## Open Questions

1. **When does v1.2.8 ship?** Five finished sets wait on master. Releasing them settles Executive Summary item 1 for now, but the release-aware gallery still matters for next time. Releases are the maintainer's call.
2. **Era strategy** (open since 2026-12-24). Four of the eleven sets (iOS 14–17) are colour grades of the iOS 18 art; the 2026-12-24 pass measured a mean per-pixel difference of 2.33% between iOS 14 and iOS 18 and 1.00% between iOS 16 and iOS 17. Should a Liquid Glass-first build come back? v1.1.6–v1.1.8 shipped per-era APKs, and iOS 26 was the most downloaded in each (9, 6 and 27). Those numbers are too small to settle it.
3. **A pointer on the v1.2.6 release page.** It is the second-busiest page and still gets downloads. Editing an old release body is a public GitHub write, so it needs the maintainer's word.
4. **Where does the first-launch notification prompt come from?** It is not Frames (no OneSignal ID). Check on a fresh API 36 install before removing `POST_NOTIFICATIONS`.
5. **Art legality** (open since 2026-12-24): keep App Store-derived art, or redraw first-party icons?
