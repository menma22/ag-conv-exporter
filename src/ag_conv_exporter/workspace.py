"""Workspace utilities: URI-to-path conversion, workspace.json scanning, output structure."""

from __future__ import annotations

import json
from pathlib import Path

from .utils import get_workspace_storage_dir, uri_to_path


def get_all_workspace_paths() -> dict[str, Path]:
    """Scan workspaceStorage/*/workspace.json to get hash → project path mapping.

    Returns:
        {hash_dir_name: project_root_path}
    """
    ws_storage = get_workspace_storage_dir()
    if not ws_storage.exists():
        return {}

    result = {}
    for hash_dir in ws_storage.iterdir():
        if not hash_dir.is_dir():
            continue
        ws_json = hash_dir / "workspace.json"
        if not ws_json.exists():
            continue
        try:
            data = json.loads(ws_json.read_text(encoding="utf-8"))
            folder_uri = data.get("folder", "")
            if folder_uri:
                path = uri_to_path(folder_uri)
                if path and path.exists():
                    result[hash_dir.name] = path
        except (json.JSONDecodeError, OSError):
            continue

    return result


def ensure_output_structure(project_path: Path) -> Path:
    """Create antigravity-data/{conversations,brain}/ under the project root.

    Returns:
        The antigravity-data directory path.
    """
    ag_data = project_path / "antigravity-data"
    (ag_data / "conversations").mkdir(parents=True, exist_ok=True)
    (ag_data / "brain").mkdir(parents=True, exist_ok=True)
    return ag_data
