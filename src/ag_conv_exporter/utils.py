"""Shared utilities: paths, URI conversion, filename sanitization, logging."""

from __future__ import annotations

import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlparse


def get_conversations_dir() -> Path:
    """Return the Antigravity conversations directory."""
    return Path.home() / ".gemini" / "antigravity" / "conversations"


def get_brain_dir() -> Path:
    """Return the Antigravity brain directory."""
    return Path.home() / ".gemini" / "antigravity" / "brain"


def get_workspace_storage_dir() -> Path:
    """Return the Antigravity workspaceStorage directory (Windows)."""
    return Path.home() / "AppData" / "Roaming" / "Antigravity" / "User" / "workspaceStorage"


def get_cache_path() -> Path:
    """Return the routing cache file path."""
    return Path.home() / ".gemini" / "antigravity" / "ag-conv-exporter-cache.json"


def uri_to_path(file_uri: str) -> Path:
    """Convert a file:// URI to a native Path.

    Handles encoded URIs like: file:///c%3A/Users/...
    """
    if not file_uri:
        return Path()

    decoded = unquote(file_uri)

    if decoded.startswith("file:///"):
        path_str = decoded[len("file:///"):]
    elif decoded.startswith("file://"):
        path_str = decoded[len("file://"):]
    else:
        path_str = decoded

    # Normalize forward slashes
    path_str = path_str.replace("/", "\\") if sys.platform == "win32" else path_str

    return Path(path_str)


def sanitize_for_filename(text: str, max_len: int = 50) -> str:
    """Sanitize a string for use as a filename component.

    Removes/replaces characters invalid in Windows filenames.
    """
    if not text:
        return "untitled"

    # Replace invalid chars with underscore
    sanitized = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', text)
    # Collapse multiple underscores
    sanitized = re.sub(r'_+', '_', sanitized)
    # Strip leading/trailing whitespace and underscores
    sanitized = sanitized.strip().strip('_')

    if not sanitized:
        return "untitled"

    return sanitized[:max_len]


def make_folder_name(title: str, created_time: str, uuid: str) -> str:
    """Generate a conversation folder name: YYYY-MM-DD_Title_UUID6."""
    try:
        dt = datetime.fromisoformat(created_time.replace("Z", "+00:00"))
        date_str = dt.strftime("%Y-%m-%d")
    except (ValueError, AttributeError):
        date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    safe_title = sanitize_for_filename(title)
    uuid_short = uuid[:6] if uuid else "000000"

    return f"{date_str}_{safe_title}_{uuid_short}"


def log(message: str, *, error: bool = False) -> None:
    """Print a timestamped log message (safe for Windows cp932)."""
    ts = datetime.now().strftime("%H:%M:%S")
    prefix = f"[{ts}]"
    text = f"{prefix} {message}"
    stream = sys.stderr if error else sys.stdout
    try:
        print(text, file=stream, flush=True)
    except UnicodeEncodeError:
        # Fallback: replace unencodable chars
        print(text.encode(stream.encoding or "utf-8", errors="replace").decode(stream.encoding or "utf-8", errors="replace"), file=stream, flush=True)
