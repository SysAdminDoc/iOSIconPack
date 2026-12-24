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

