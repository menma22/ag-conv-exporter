# Changelog

## [1.0.0] - 2026-03-16

### Added
- Multi-project auto-routing via LanguageServer API
- One-shot export with `ag-export`
- Watch mode with per-file debouncing (`ag-export --watch`)
- Brain data copy (task.md, implementation_plan.md, walkthrough.md, artifacts)
- Artifact extraction (diffs from code_edit actions)
- Incremental export via `.index.json`
- Status command (`ag-export status`)
- Dry-run mode (`ag-export --dry-run`)
- Three export levels: basic, thinking, full
- Persistent routing cache for offline use
- LanguageServer auto-reconnect in watch mode
- Project filter (`--project`)
- Single conversation export (`--id`)
- Today's conversations filter (`--today`)

### Credits
- Built on [antigravity-history](https://github.com/neo1027144-creator/antigravity-history) (Apache 2.0)
