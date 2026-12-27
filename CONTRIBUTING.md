# Contributing to iOS Icon Pack

Thanks for helping improve the pack. This doc covers the two most common
contributions: new icons and appfilter entries. For dashboard / build tooling
changes, open a Feature request issue first so we can agree on scope.

## Icon conventions

- **Source**: 1024x1024 PNG exported from your design tool of choice.
- **Target**: `app/src/main/res/drawable-xxxhdpi/ios{ver}_{app}.webp`, a
  192x192 lossless WebP. If you have a PNG, drop it in that folder and run
  `python3 fetch_icons.py --convert-png`. It swaps each PNG for a WebP with
  identical pixels at about two thirds of the size. `scripts/validate_drawables.py`
  fails on any PNG or lossy WebP left there.
- **Liquid Glass variants**: `ios26_lg_{app}.webp`. The iOS 27 glass (`ios27_{app}.webp`)
  comes from the same raw art through `python3 fetch_icons.py --era ios27`.
- **iOS 18 Dark and Tinted**: `ios18dark_{app}.webp` and `ios18tint_{app}.webp` are
  drawn from the iOS 18 icon and its `ios18_{app}_mono` glyph by
  `python3 scripts/gen_appearances.py`, so don't edit them by hand. After you change
  an iOS 18 icon or glyph, run it again, then `scripts/gen_monochrome.py`,
  `scripts/gen_glyph_variants.py`, `scripts/icontool.py rebuild` and
  `python3 fetch_icons.py --write-provenance`. `icontool.py check` fails while
  either set is out of date.
- **iOS 26 Clear and Tinted**: `ios26clear_{app}.webp` and `ios26tint_{app}.webp`
  come from the same script, drawn from the `ios26_lg_{app}_mono` glyph on a
  glass tile. Rerun it and the same steps after you change a Liquid Glass glyph.
- **Glyph shapes**: each shape lives once, in `MONO_VECTOR_PATHS` in
  `scripts/gen_monochrome.py`. The script writes `drawable/mono_{shape}.xml` and
  makes every icon's `{icon}_mono` an alias for it in `values/mono_aliases.xml`;
  `gen_glyph_variants.py` does the same for `glyph_{shape}.xml` and
  `values/glyph_aliases.xml`. Don't add per-icon `_mono.xml` or `glyph_` files
  for a shape that already exists: Android refuses a file and an alias with one name.
- **Third-party apps without an era assignment**: `tp_{app}.webp`.
- **Calendar day art**: `ios18_calendar_1.webp` to `ios18_calendar_31.webp` are
  drawn from the Calendar icon by `python3 fetch_icons.py --calendar-days`.
  `scripts/icontool.py rebuild` writes the matching `<calendar>` tags into
  appfilter.xml and keeps the days out of drawable.xml.
- **Live clock**: `ios18_clock_dynamic.xml` puts vector hands over
  `ios18_clock_dynamic_face.webp`, the Clock art with its hands painted out by
  `python3 fetch_icons.py --clock-face`. Its layer order and rotation spans must
  match the `<dynamic-clock>` tag, which `scripts/validate_drawables.py` checks.
- Every icon foreground must fit inside the inner **66x66dp safe-area** of the
  108x108dp canvas. Edge-to-edge art gets clipped on OEM masks (teardrop,
  circle).

## Switching eras

The pack has eleven sets of 67 icons: iOS 14 through 18, iOS 26 Liquid Glass and
iOS 27, plus the iOS 18 Dark and Tinted and iOS 26 Clear and Tinted looks (v1.2.7
has the first six). By default the pack applies iOS 18 icons to your launcher. To switch the active
era for a build or for personal preference:

```bash
# List available eras and show which one is currently active
python3 scripts/set_era.py --list

# Switch to iOS 17
python3 scripts/set_era.py ios17

# Switch to iOS 26 Liquid Glass
# (every mapped icon has a Liquid Glass variant; any that didn't would stay on iOS 18)
python3 scripts/set_era.py ios26

# Preview changes without writing anything
python3 scripts/set_era.py ios16 --dry-run

# Reset to the default
python3 scripts/set_era.py ios18
```

After switching, rebuild the APK:

```bash
JAVA_HOME="C:/Program Files/Android/Android Studio/jbr" ./gradlew assembleRelease
```

> **Note:** every set is also visible in the Blueprint dashboard (browse-only)
> regardless of the active era. The active era only
> controls what gets applied automatically by your launcher.

## Artwork sources and licensing

The code in this repo is MIT-licensed. The icon artwork isn't. Icons made from App Store app icons belong to their owners, and app names and logos are their owners' trademarks. `app/src/main/assets/icon_provenance.json` records where each shipped PNG came from, but a source URL there is provenance only, not permission to reuse the art.

Only send art you made yourself or art whose license lets this project ship it, and say which in your pull request. Run `python fetch_icons.py --write-provenance` after adding a PNG so its provenance record stays current.

## Appfilter + drawable wiring

Every new icon must be wired into four XML files. The `icontool` script does
this in one command instead of four manual edits.

`scripts/icontool.py` is only the entry point. The commands live in
`scripts/icontool_lib/`: catalog editing in `appfilter.py`, the icon, preview,
launcher and docs audits in `audits.py`, request intake in `requests.py`,
release, preflight and dependency checks in `release.py`, shared paths and
helpers in `common.py`, and the argument parser in `cli.py`.

### Using icontool (recommended)

```bash
# Add a new stock iOS icon (the WebP must exist in drawable-xxxhdpi first):
python3 scripts/icontool.py add ios18_safari \
    -c "com.android.browser/com.android.browser.BrowserActivity"

# Add a third-party icon with multiple package aliases:
python3 scripts/icontool.py add tp_spotify \
    -c "com.spotify.music/com.spotify.music.MainActivity" \
    -c "com.spotify.music/com.spotify.music.SpotifyActivity"

# Alias an existing drawable to a new launcher variant (appfilter only):
python3 scripts/icontool.py link ios18_phone \
    -c "com.nothing.dialer/com.nothing.dialer.DialtactsActivity"

# Batch-import: drop PNGs in drawable-xxxhdpi/, convert them, then sync drawable.xml:
python3 fetch_icons.py --convert-png
python3 scripts/icontool.py rebuild

# Preview what rebuild would change without writing:
python3 scripts/icontool.py rebuild --dry-run

# Remove a component mapping:
python3 scripts/icontool.py remove \
    -c "com.android.browser/com.android.browser.BrowserActivity"

# Validate everything after manual XML edits:
python3 scripts/icontool.py check
```

> **Note on `tp_` icons:** Third-party drawables (`tp_*`) are intentionally
> excluded from `drawable.xml`. They live only in `appfilter.xml` and on disk.
> `icontool add` handles this automatically.

### Manual wiring (if icontool is unavailable)

Four files must stay in sync. Edit all four or the validator will fail:

1. `app/src/main/res/xml/appfilter.xml`
2. `app/src/main/assets/appfilter.xml` (byte-identical because Blueprint reads both)
3. `app/src/main/res/xml/drawable.xml`
4. `app/src/main/assets/drawable.xml` (byte-identical)

After manual edits, run `python3 scripts/icontool.py sync` to copy the
`res/xml/` files to `assets/` in one step.

### Apps without an icon

Both appfilter copies name a tile (`iconback_tile`), a squircle mask
(`iconmask_squircle`) and a scale that launchers such as Kvaesitso use for apps
the pack doesn't cover. `scripts/gen_fallback_icons.py` draws both images into
`res/drawable-nodpi`. To change the tile color or the scale, edit the constants
at the top of that script, rerun it, and update `<scale factor>` to match;
`icontool.py check` fails while they disagree.

### Validation

The scripts need Python 3.11 or newer and Pillow 13 (`python3 -m pip install -r requirements.txt`). Pillow 13 dropped Python 3.10.

```bash
python3 scripts/validate_appfilter.py
# or via icontool:
python3 scripts/icontool.py check
```

Maintainers run the same local checks before merging; missing or drifted entries
must be fixed before release.

## Build

```bash
# Windows (the primary dev target)
JAVA_HOME="C:/Program Files/Android/Android Studio/jbr" ./gradlew assembleDebug

# macOS / Linux
./gradlew assembleDebug
```

Release builds sign with a development keystore at `iosicons.jks` in the repo
root when one exists. It's gitignored, so a fresh clone builds an unsigned
release APK. To sign local builds, create your own with the passwords the build
expects:

```bash
keytool -genkeypair -keystore iosicons.jks -alias iosicons -keyalg RSA \
  -keysize 2048 -validity 10000 -storepass iconpack123 -keypass iconpack123 \
  -dname "CN=iOSIconPack dev"
```

These APKs are a local sanity check. Do not publish them.

Official publish builds fail closed unless all signing inputs come from the
maintainer environment and the APK signer certificate matches the documented
official SHA-256 fingerprint:

```bash
IOSICONS_PUBLISH_RELEASE=1 \
IOSICONS_KEYSTORE_PATH=/path/to/release.jks \
IOSICONS_STORE_PASSWORD=... \
IOSICONS_KEY_ALIAS=... \
IOSICONS_KEY_PASSWORD=... \
IOSICONS_RELEASE_CERT_SHA256=<official release certificate sha256> \
  ./gradlew assembleRelease

python3 scripts/icontool.py publish-check
```

The publish guard rejects the repo-root `iosicons.jks` development keystore even
when it is provided through `IOSICONS_KEYSTORE_PATH`.

### Device tests

`HomeCardsTest` taps the home cards on a running emulator or device and fails if
one opens a browser or app picker instead of the pack's screen. Start an API 35
or 36 emulator, then run either of these:

```bash
./gradlew :app:connectedDebugAndroidTest
python3 scripts/icontool.py preflight --device
```

Gradle runs the tests on every device `adb devices` lists, phones included. With
more than one attached, set `ANDROID_SERIAL` to the one you mean, for example
`ANDROID_SERIAL=emulator-5554 ./gradlew :app:connectedDebugAndroidTest`.

The Lawnchair card test runs only on an emulator with Lawnchair 12 or later
installed, because the tap starts applying the pack. On a phone it's skipped, so
your real launcher is left alone. Uninstall any release build of the pack first:
the debug build is signed with a different key and won't install over it. Gradle
uninstalls the debug app when the run ends.

### Blueprint's launcher logos

`app/src/main/res-blueprint/drawable-nodpi` holds lossless WebP copies of the
launcher logos in Blueprint's AAR, which override its larger PNGs, and a color
drawable in place of its drawer photo. After you change `Versions.blueprint`,
build once so Gradle downloads the new AAR, then run
`python scripts/gen_blueprint_webp.py`. `icontool.py check` fails until you do.

### Dependency verification

Gradle checks every dependency it downloads against the SHA-256 sums in
`gradle/verification-metadata.xml`. A changed or unlisted artifact stops the
build. That covers JitPack too, where anyone can publish under `com.github.*`.

After you change a dependency, the Android Gradle plugin, Kotlin or the Gradle
wrapper, regenerate the file and read the diff before you commit it:

```bash
rm gradle/verification-metadata.xml
./gradlew --write-verification-metadata sha256 test assembleDebug assembleRelease \
  lintRelease verifyNoStoreLibraries assembleDebugAndroidTest \
  :app:dependencies --configuration releaseRuntimeClasspath buildEnvironment
# then, with an emulator running:
./gradlew --write-verification-metadata sha256 connectedDebugAndroidTest
```

Use the real build tasks rather than `help`. Lint, aapt2 and R8 fetch their own
tools while tasks run, and a `help` run never sees them. Deleting the old file
first drops entries for dependencies you removed. Then add back by hand the two
things one machine can't record:

- The `<trusted-artifacts>` rules for `-sources.jar` and `-javadoc.jar`, which
  Android Studio downloads when it syncs.
- aapt2's jars for the other two systems. Gradle lists only the one for yours
  (`aapt2-<version>-windows.jar`, `-linux.jar` or `-osx.jar`). Download the
  other two from
  `https://dl.google.com/dl/android/maven2/com/android/tools/build/aapt2/<version>/`
  and add their SHA-256 sums.

On Windows Gradle writes the file with CRLF line endings, so convert it to LF
before committing. `python -m pytest tests` fails if the file has CRLF or lacks
an aapt2 jar for any of the three systems. `icontool.py toolchain-upgrade-rehearsal
--execute` writes the hashes of upgraded artifacts into its temporary worktree so
they don't stop its build; the real upgrade still needs the steps above.

## Commit style

- One commit per logical change. "Why" in the subject, not "what".
- Don't amend pushed commits. Follow-up fixes land as new commits.
- Don't add automated co-author trailers. The repo policy rejects them.

## Pull request checklist

The PR template enumerates the full list; the short version:

- [ ] Icon art follows the naming convention above
- [ ] `python3 scripts/icontool.py check` passes locally (or `validate_appfilter.py` directly)
- [ ] `./gradlew assembleDebug` passes locally
- [ ] Screenshots attached if you changed the dashboard / launcher integration
