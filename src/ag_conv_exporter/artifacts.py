"""Artifact extraction: diffs from code_edit tool calls."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .utils import log


@dataclass
class ArtifactInfo:
    file_path: str
    action: str  # "modify" | "create" | "delete"
    diff: str | None = None
    content: str | None = None
    summary: str | None = None

    def safe_filename(self) -> str:
        """Generate a safe filename from the file path."""
        return re.sub(r'[/\\:]', '_', self.file_path)


def extract_artifacts(messages: list[dict]) -> list[ArtifactInfo]:
    """Extract artifact info from parsed messages.

    Scans for code_edit tool calls and extracts file paths and diffs.
    """
    artifacts: list[ArtifactInfo] = []

    for msg in messages:
        if msg.get("role") != "tool":
            continue

        tool_name = msg.get("tool_name", "")

        if tool_name == "code_edit":
            file_path = msg.get("file_path", "unknown")
            diff = msg.get("diff", "")
            summary = msg.get("artifact_summary", "")

            # Determine action from diff content
            if diff:
                has_additions = any(line.startswith("+") and not line.startswith("+++") for line in diff.splitlines())
                has_deletions = any(line.startswith("-") and not line.startswith("---") for line in diff.splitlines())

                if has_additions and not has_deletions:
                    action = "create"
                elif has_deletions and not has_additions:
                    action = "delete"
                else:
                    action = "modify"
            else:
                action = "modify"

            artifacts.append(ArtifactInfo(
                file_path=file_path,
                action=action,
                diff=diff,
                summary=summary,
            ))

    return artifacts


def save_artifacts(artifacts: list[ArtifactInfo], artifacts_dir: Path) -> list[dict]:
    """Save artifact files to the artifacts directory.

    Returns a list of metadata dicts for metadata.json.
    """
    if not artifacts:
        return []

    artifacts_dir.mkdir(parents=True, exist_ok=True)
    result = []

    for art in artifacts:
        safe_name = art.safe_filename()
        entry: dict = {
            "file": art.file_path,
            "action": art.action,
        }

        if art.diff:
            diff_file = f"{safe_name}.diff"
            try:
                (artifacts_dir / diff_file).write_text(art.diff, encoding="utf-8")
                entry["diff_file"] = f"artifacts/{diff_file}"
            except OSError as e:
                log(f"[!] Failed to save diff for {art.file_path}: {e}", error=True)

        if art.content:
            content_file = f"{safe_name}_generated.txt"
            try:
                (artifacts_dir / content_file).write_text(art.content, encoding="utf-8")
                entry["generated_file"] = f"artifacts/{content_file}"
            except OSError as e:
                log(f"[!] Failed to save content for {art.file_path}: {e}", error=True)

        result.append(entry)

    return result
