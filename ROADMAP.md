# Roadmap: v1.2.7, updated 2026-12-24

Actionable work only. Completed work is recorded in CHANGELOG.md. Operator-gated items are kept in the local Roadmap_Blocked.md notes.

## Research-Driven Additions

Evidence for every item is in RESEARCH.md (2026-12-24). Every item from that pass has shipped; CHANGELOG.md lists them under Unreleased.

Items below come from the 2026-12-27 pass. Evidence for each is in RESEARCH.md (2026-12-27).

### P2

- [ ] P2 — Fix the Android 13 crash when a second icon category opens (Blueprint #340)
  Why: Reproduced 2026-12-27. On an API 33 emulator (google_apis x86_64 r17), the minified release build crashes on the second icon category opened (Icons tab, category arrow, Back, next arrow). The first open works.
  Evidence: `NullPointerException: ... java.lang.Class.isInterface()` in `Class.isAssignableFrom` < `Parcel.readParcelableCreatorInternal` < `Intent.getParcelableExtra` < `IconsCategoryActivity.onCreate`. On SDK 33+, Blueprint 2.6.0 calls the typed `getParcelableExtra("category", IconsCategory.class)`. On the second read, Android 13 checks the cached creator through `creator.getClass().getEnclosingClass()`. IconsCategory's CREATOR is the anonymous `IconsCategory$special$$inlined$createParcel$1` (from Frames' inline `createParcel`), and R8 drops its EnclosingMethod/InnerClasses attributes, so the enclosing class comes back null. Android 14 doesn't do this check. Frames' Wallpaper and Collection creators may hit the same path.
  Touches: app/proguard-rules.pro
  Fix to try (written, not yet built or tested): `-keepattributes InnerClasses,EnclosingMethod` plus `-keep,allowshrinking,allowobfuscation class * implements android.os.Parcelable$Creator`. If the dex still has no `dalvik.annotation.EnclosingMethod` on the creator, drop `allowshrinking`.
  Acceptance: A release build, signed with a debug key via apksigner (no release keystore is needed), opens three categories in a row on API 33 without crashing, and opens two wallpapers in a row. The APK stays under the 13.00 MiB budget (12.45 MiB at 0f7f73c). Post the finding on the upstream issue.
  Complexity: S
