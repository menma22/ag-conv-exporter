"""Brain data copy management."""

from __future__ import annotations

import shutil
from pathlib import Path

from .utils import get_brain_dir, log


def copy_brain(cascade_id: str, target_brain_dir: Path) -> bool:
    """Copy brain/<cascade_id>/ to the target project's brain directory.

    Args:
        cascade_id: The conversation UUID.
        target_brain_dir: The project's antigravity-data/brain/ directory.

    Returns:
        True if brain data was found and copied.
    """
    source = get_brain_dir() / cascade_id
    if not source.exists() or not source.is_dir():
        return False

    dest = target_brain_dir / cascade_id

    try:
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(source, dest)
        return True
    except OSError as e:
        log(f"[!] Failed to copy brain data for {cascade_id[:8]}: {e}", error=True)
        return False
