# Roadmap: v1.2.7, updated 2026-12-24

Actionable work only. Completed work is recorded in CHANGELOG.md. Operator-gated items are kept in the local Roadmap_Blocked.md notes.

## Research-Driven Additions

Evidence for every item is in RESEARCH.md (2026-12-24). Every item from that pass has shipped; CHANGELOG.md lists them under Unreleased.

## Found While Draining

### P2

- [ ] P2 — Make the gallery's era labels readable in both themes
  Why: the Compare Eras column headers draw the era colour at 25% alpha over an 8% tint of the same colour (1.08:1 to 1.93:1). The Browse cards' era badges draw the era colour over a faint tint of itself (1.34:1 to 2.28:1 in the light theme, and five eras under 4.5:1 in the dark theme). The table's N/A placeholder uses the border colour as its text colour.
  Touches: `scripts/gen_gallery.py` (header, badge and placeholder styles), `docs/index.html`, `scripts/icontool_lib/audits.py` (a contrast check in `docs-visual-smoke`).
  Acceptance: WHEN docs/index.html renders in the dark or light theme, every compare header, era badge, launcher-count badge and N/A placeholder SHALL have a text contrast of at least 4.5:1 against its rendered background, and `icontool.py docs-visual-smoke` SHALL fail when one doesn't.
  Complexity: S
