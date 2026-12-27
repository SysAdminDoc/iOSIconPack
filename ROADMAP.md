# Roadmap: v1.2.7, updated 2026-12-24

Actionable work only. Completed work is recorded in CHANGELOG.md. Operator-gated items are kept in the local Roadmap_Blocked.md notes.

## Research-Driven Additions

Evidence for every item is in RESEARCH.md (2026-12-24). Every item from that pass has shipped; CHANGELOG.md lists them under Unreleased.

## Found While Draining

### P2

- [ ] P2 — Keep the iOS 26 Clear glyphs readable on light wallpapers
  Why: `render_ios26_clear` draws a white glyph on frosted glass at 42% alpha. Over a white wallpaper the glyph and the glass around it are both near white (about 1.05:1), so the set is unreadable on light wallpapers and in the gallery's light theme. It reads well on mid-grey and dark backgrounds.
  Touches: `scripts/gen_appearances.py` (`render_ios26_clear`), the 57 `ios26clear_*.webp` files, provenance, the preview baseline, `tests/test_gen_appearances.py`.
  Acceptance: WHEN an `ios26clear_` icon is composited over a white wallpaper, its glyph SHALL contrast with the pixels just outside it by at least 3:1, and over #0d1117 the glyph SHALL keep at least 3:1 against the glass. `gen_appearances.py --check`, `provenance-check` and `preview-regression` pass.
  Complexity: S
