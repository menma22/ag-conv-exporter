# ag-conv-exporter

[![PyPI](https://img.shields.io/pypi/v/ag-conv-exporter)](https://pypi.org/project/ag-conv-exporter/)
[![Python](https://img.shields.io/pypi/pyversions/ag-conv-exporter)](https://pypi.org/project/ag-conv-exporter/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Platform: Windows](https://img.shields.io/badge/Platform-Windows-blue.svg)]()

**Auto-route and export Google Antigravity IDE conversations per-project as Markdown.**

```
~/.gemini/antigravity/conversations/
  ├── aaa111.pb  ──→ Project A
  ├── bbb222.pb  ──→ Project B
  └── ccc333.pb  ──→ Project A

        ┌─────────────────────┐
        │   Routing Table     │
        │  aaa111 → proj-A    │
        │  bbb222 → proj-B    │
        │  ccc333 → proj-A    │
        └─────────┬───────────┘
                  │
        ┌─────────┼────────┐
        ▼                  ▼
  proj-A/              proj-B/
  antigravity-data/    antigravity-data/
  ├── conversations/   ├── conversations/
  └── brain/           └── brain/
```

## Quick Start

```bash
pip install ag-conv-exporter

# Export all conversations (auto-routes to correct projects)
ag-export

# Watch mode — auto-export on every conversation change
ag-export --watch

# Check connection and routing status
ag-export status
```

**Prerequisite**: [Antigravity IDE](https://idx.google.com/) must be running with at least one workspace open.

## Features

| Feature | Description |
|---------|-------------|
| Multi-project routing | Automatically routes each conversation to its correct project folder |
| One-shot export | `ag-export` exports all conversations at once |
| Watch mode | `ag-export --watch` monitors for changes and auto-exports in real-time |
| Brain data | Copies task.md, implementation_plan.md, walkthrough.md, artifacts |
| Artifacts | Extracts code diffs from AI tool calls |
| Incremental | Only exports new/updated conversations (use `--force` to override) |
| Three detail levels | `basic` / `thinking` / `full` (includes diffs, model info, thinking) |
| Dry-run | Preview routing without writing files |
| Auto-reconnect | Watch mode reconnects when Antigravity restarts |

## How It Works

1. **Discovers** running Antigravity LanguageServer instances
2. **Queries** the API for all conversation summaries (including workspace info)
3. **Routes** each conversation to its project folder based on workspace URI
4. **Exports** as Markdown + metadata.json + artifacts per conversation
5. **Copies** brain/ data (task plans, walkthroughs) alongside conversations

## CLI Reference

```bash
# ─── One-shot export ───
ag-export                              # All projects, auto-routed
ag-export --project C:\path\to\proj    # Specific project only
ag-export --level full                 # Detail: basic / thinking / full
ag-export --force                      # Re-export all (ignore index)
ag-export --id abc123                  # Specific conversation
ag-export --today                      # Today's conversations only
ag-export --dry-run                    # Preview routing only

# ─── Watch mode ───
ag-export --watch                      # Monitor all projects
ag-export --watch --debounce 5         # Custom debounce (default: 3s)
ag-export --watch --project C:\proj    # Monitor specific project

# ─── Status ───
ag-export status                       # Connection + routing table
```

## Output Format

```
<project>/antigravity-data/
├── conversations/
│   ├── 2026-03-16_Project-Plan_aaa111/
│   │   ├── conversation.md      # Full conversation as Markdown
│   │   ├── metadata.json        # Metadata + artifact references
│   │   └── artifacts/           # Code diffs
│   └── .index.json              # Incremental export index
└── brain/
    └── aaa111-full-uuid/
        ├── task.md              # Agent task checklist
        ├── implementation_plan.md
        ├── walkthrough.md
        └── artifacts/
```

## Use with Other AI Agents

The exported Markdown is designed to be consumed by other AI agents:

```bash
# Claude Code — read project conversation history
cat my-project/antigravity-data/conversations/*/conversation.md

# Point any AI at the brain data for context
cat my-project/antigravity-data/brain/*/task.md
```

## Credits

Built on [antigravity-history](https://github.com/neo1027144-creator/antigravity-history) (Apache 2.0) by neo1027144-creator.

## License

MIT
