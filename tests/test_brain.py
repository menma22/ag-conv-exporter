"""Tests for brain module."""

import tempfile
from pathlib import Path
from unittest.mock import patch

from ag_conv_exporter.brain import copy_brain


class TestCopyBrain:
    def test_copies_brain_data(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            # Create fake source brain dir
            source_brain = Path(tmpdir) / "source" / "abc123"
            source_brain.mkdir(parents=True)
            (source_brain / "task.md").write_text("# Task", encoding="utf-8")
            (source_brain / "walkthrough.md").write_text("# Walk", encoding="utf-8")

            # Target brain dir
            target_brain = Path(tmpdir) / "target"
            target_brain.mkdir()

            with patch("ag_conv_exporter.brain.get_brain_dir", return_value=Path(tmpdir) / "source"):
                result = copy_brain("abc123", target_brain)

            assert result is True
            assert (target_brain / "abc123" / "task.md").exists()
            assert (target_brain / "abc123" / "walkthrough.md").exists()

    def test_no_brain_data(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "target"
            target.mkdir()

            with patch("ag_conv_exporter.brain.get_brain_dir", return_value=Path(tmpdir) / "nonexistent"):
                result = copy_brain("abc123", target)

            assert result is False
