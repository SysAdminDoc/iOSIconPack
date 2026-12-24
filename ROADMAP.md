# Roadmap: v1.2.7, updated 2026-12-24

Actionable work only. Completed work is recorded in CHANGELOG.md. Operator-gated items are kept in the local Roadmap_Blocked.md notes.

## Research-Driven Additions

Evidence for every item is in RESEARCH.md (2026-12-24).

### P3

- [ ] P3 — Split `scripts/icontool.py` into a package
  Why: one 6,437-line file holds 28 subcommands, so validators, network audits and generators share module state and are hard to test in isolation.
  Evidence: `scripts/icontool.py` line count; `tests/` imports.
  Touches: new `scripts/icontool_lib/` package (`cli.py`, `appfilter.py`, `release.py`, `audits.py`, `requests.py`); `scripts/icontool.py` becomes a thin entry point; the `tests/*`. Don't name the package `icontool`: a package directory would shadow `icontool.py` on import.
  Acceptance:
  - `python scripts/icontool.py --help` lists the same subcommands.
  - `python -m pytest tests` and `icontool.py check` pass unchanged.
  Complexity: L

- [ ] P3 — Add iOS 26 Clear and Tinted appearance sets
  Why: the HIG lists six iOS 26 appearances (default, dark, clear light, clear dark, tinted light, tinted dark), and the pack ships only default. WWDC25 says a single "mono" master drives clear and tinted, and the pack already has a `*_mono` vector for every icon.
  Evidence: HIG app icons spec table; WWDC25 sessions 220 and 361.
  Touches: `scripts/gen_appearances.py` (add the two sets to its `RENDERERS` and to `fetch_icons.APPEARANCE_SETS`); the era tables the iOS 18 sets were added to; both `drawable.xml` copies; `icon_pack.xml`; the gallery; provenance; the preview baseline.
  Acceptance:
  - "iOS 26 Clear" and "iOS 26 Tinted" categories with 57 icons each appear in the dashboard and gallery.
  - `preflight` passes within budget.
  Complexity: L
  State: the iOS 26 renderers (`render_ios26_clear`, `render_ios26_tinted`, `_glass_rim`) are in the prototype at `.claude/pending/appearance-sets-gen_appearances.py`; `scripts/gen_appearances.py` already has the vector rasterizer they use. Measure the APK after adding them against the 13 MiB cap.
