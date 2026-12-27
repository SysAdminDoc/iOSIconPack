# Roadmap: v1.2.7, updated 2026-12-24

Actionable work only. Completed work is recorded in CHANGELOG.md. Operator-gated items are kept in the local Roadmap_Blocked.md notes.

## Research-Driven Additions

Evidence for every item is in RESEARCH.md (2026-12-24). Every item from that pass has shipped; CHANGELOG.md lists them under Unreleased.

Items below come from the 2026-12-27 pass. Evidence for each is in RESEARCH.md (2026-12-27).

### P2

- [ ] P2 — Give `iconback_tile` transparent corners
  Why: Lawnchair PR #7697 and KISS draw `iconback` without shaping it. The opaque square tile would show as a white square behind unmapped apps.
  Evidence: `iconback_tile.webp` is 192×192 and fully opaque (pixel probe). Lawnchair PR #7697 (open since 2026-12-15) layers iconback, the scaled icon, iconmask and iconupon. `iconmask_squircle.webp` is 46.1% opaque.
  Touches: scripts/gen_fallback_icons.py, app/src/main/res/drawable-nodpi/iconback_tile.webp, scripts/preview_regression_baseline.json
  Acceptance: Tile pixels outside the squircle have alpha 0. Kvaesitso's fallback rendering on an emulator is unchanged. The preview regression baseline is updated.
  Complexity: S

- [ ] P2 — Reproduce Blueprint #340 on Android 13
  Why: An upstream report says Blueprint 2.6.0, the dashboard this pack ships, crashes in R8 builds when a second icon category is opened.
  Evidence: Blueprint #340 (2026-11-17, open, no maintainer reply) shows an NPE in `IconsCategoryActivity` `getParcelableExtra` on Android 13. Not reproduced with a minified release build on an API 36 emulator.
  Touches: app/proguard-rules.pro (only if it reproduces)
  Acceptance: A release build on an API 33 emulator opens two categories in a row without crashing. If it crashes, a keep rule fixes it and the finding goes to the upstream issue.
  Complexity: S
