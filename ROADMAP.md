# Roadmap: v1.2.7, updated 2026-12-24

Actionable work only. Completed work is recorded in CHANGELOG.md. Operator-gated items are kept in the local Roadmap_Blocked.md notes.

## Research-Driven Additions

Evidence for every item is in RESEARCH.md (2026-12-24). Every item from that pass has shipped; CHANGELOG.md lists them under Unreleased.

## Found While Draining

### P3

- [ ] P3 — Stop `convertSvgSources` from reading `Task.project` at execution time
  Why: the release build reports "Deprecated Gradle features were used in this build, making it incompatible with Gradle 10". The problems report traces it to `:app:convertSvgSources`: `SvgToVectorDrawableTask.convert()` calls `project.projectDir` for its log line, and Gradle 10 makes that an error.
  Touches: `buildSrc/src/main/java/SvgToVectorDrawableTask.kt`.
  Acceptance: WHEN `./gradlew :app:convertSvgSources --rerun-tasks --warning-mode fail` runs, the build SHALL succeed with no execution-time `Task.project` deprecation, and the task SHALL still log where it wrote the drawables.
  Complexity: S
