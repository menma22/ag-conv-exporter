"""Incremental index (.index.json) management per project."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


def load_index(index_path: Path) -> dict:
    """Load .index.json, returning empty structure if not found."""
    if not index_path.exists():
        return {
            "version": "1.0.0",
            "workspace_path": "",
            "last_export": "",
            "conversations": {},
        }
    try:
        return json.loads(index_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {
            "version": "1.0.0",
            "workspace_path": "",
            "last_export": "",
            "conversations": {},
        }


def save_index(index_path: Path, data: dict) -> None:
    """Save .index.json."""
    data["last_export"] = datetime.now(timezone.utc).isoformat()
    index_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def should_export(index_data: dict, cascade_id: str, updated_at: str) -> bool:
    """Check if a conversation needs to be (re-)exported.

    Returns True if conversation is new or updated since last export.
    """
    convs = index_data.get("conversations", {})
    entry = convs.get(cascade_id)
    if entry is None:
        return True  # New conversation

    last_exported_at = entry.get("exported_at", "")
    if not last_exported_at:
        return True

    # Compare updated_at with exported_at
    return updated_at > last_exported_at


def update_index_entry(
    index_data: dict,
    cascade_id: str,
    title: str,
    updated_at: str,
    folder_name: str,
) -> None:
    """Add or update an entry in the index."""
    if "conversations" not in index_data:
        index_data["conversations"] = {}

    index_data["conversations"][cascade_id] = {
        "title": title,
        "updated_at": updated_at,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "folder_name": folder_name,
    }
