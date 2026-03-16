"""Generate conversation.md and metadata.json from parsed messages."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __version__
from .utils import make_folder_name


def generate_conversation_md(
    title: str,
    cascade_id: str,
    metadata: dict[str, Any],
    messages: list[dict],
    workspace_path: Path | None,
) -> str:
    """Generate a Markdown-formatted conversation file."""
    lines: list[str] = []

    # Header
    lines.append(f"# {title}\n")
    created = metadata.get("createdTime", "")
    model = _extract_model(messages)
    ws_str = str(workspace_path) if workspace_path else "N/A"

    lines.append(f"- **Date**: {created}")
    if model:
        lines.append(f"- **Model**: {model}")
    lines.append(f"- **Workspace**: {ws_str}")
    lines.append(f"- **Conversation ID**: {cascade_id}")
    lines.append("")
    lines.append("---")
    lines.append("")

    # Messages
    for msg in messages:
        role = msg.get("role", "unknown")
        content = msg.get("content", "")
        timestamp = msg.get("timestamp", "")
        time_str = _format_time(timestamp)

        if role == "user":
            lines.append(f"## User ({time_str})")
            lines.append("")
            lines.append(content)
            lines.append("")
            lines.append("---")
            lines.append("")

        elif role == "assistant":
            lines.append(f"## Assistant ({time_str})")
            lines.append("")
            lines.append(content)

            # Thinking process
            thinking = msg.get("thinking", "")
            if thinking:
                lines.append("")
                lines.append("### Thinking Process")
                lines.append("")
                lines.append(thinking)

            lines.append("")
            lines.append("---")
            lines.append("")

        elif role == "tool":
            tool_name = msg.get("tool_name", "unknown")
            lines.append(f"### Tool Call: {tool_name}")
            lines.append("")

            if tool_name == "code_edit":
                file_path = msg.get("file_path", "")
                if file_path:
                    lines.append(f"- **File**: {file_path}")
                diff = msg.get("diff", "")
                if diff:
                    lines.append(f"- **Diff**:")
                    lines.append("  ```diff")
                    for line in diff.splitlines():
                        lines.append(f"  {line}")
                    lines.append("  ```")
                else:
                    lines.append(f"- **Action**: {content[:200] if content else 'edit'}")

            elif tool_name == "run_command":
                cwd = msg.get("cwd", "")
                exit_code = msg.get("exit_code", "")
                if cwd:
                    lines.append(f"- **CWD**: `{cwd}`")
                lines.append(f"- **Command**: `{content}`")
                if exit_code != "":
                    lines.append(f"- **Exit Code**: {exit_code}")
                output = msg.get("output", "")
                if output:
                    # Truncate very long outputs
                    if len(output) > 2000:
                        output = output[:2000] + "\n... (truncated)"
                    lines.append(f"- **Output**:")
                    lines.append("  ```")
                    for line in output.splitlines():
                        lines.append(f"  {line}")
                    lines.append("  ```")

            elif tool_name == "view_file":
                lines.append(f"- **File**: {content}")
                num_lines = msg.get("num_lines")
                if num_lines:
                    lines.append(f"- **Lines**: {num_lines}")

            elif tool_name == "search_web":
                summary = msg.get("search_summary", "")
                lines.append(f"- **Query**: {content}")
                if summary:
                    lines.append(f"- **Summary**: {summary}")

            else:
                if content:
                    lines.append(content)

            lines.append("")

    return "\n".join(lines)


def generate_metadata_json(
    cascade_id: str,
    title: str,
    metadata: dict[str, Any],
    messages: list[dict],
    workspace_path: Path | None,
    artifacts_list: list[dict] | None = None,
) -> dict:
    """Generate the metadata.json content for a conversation."""
    return {
        "conversation_id": cascade_id,
        "title": title,
        "created_at": metadata.get("createdTime", ""),
        "updated_at": metadata.get("lastModifiedTime", ""),
        "model": _extract_model(messages),
        "workspace_path": str(workspace_path) if workspace_path else None,
        "message_count": len(messages),
        "artifacts": artifacts_list or [],
        "export_version": __version__,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "exported_by": f"ag-conv-exporter v{__version__}",
    }


def _extract_model(messages: list[dict]) -> str:
    """Extract model name from the first assistant message."""
    for msg in messages:
        if msg.get("role") == "assistant" and msg.get("model"):
            return msg["model"]
    return ""


def _format_time(timestamp: str) -> str:
    """Format an ISO timestamp to HH:MM:SS."""
    if not timestamp:
        return "??:??:??"
    try:
        dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        return dt.strftime("%H:%M:%S")
    except (ValueError, AttributeError):
        return "??:??:??"
