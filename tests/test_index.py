"""Tests for index module."""

import json
import tempfile
from pathlib import Path

from ag_conv_exporter.index import (
    load_index,
    save_index,
    should_export,
    update_index_entry,
)


class TestLoadIndex:
    def test_nonexistent_file(self):
        result = load_index(Path("/nonexistent/.index.json"))
        assert result["version"] == "1.0.0"
        assert result["conversations"] == {}

    def test_valid_file(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump({"version": "1.0.0", "conversations": {"abc": {}}}, f)
            f.flush()
            result = load_index(Path(f.name))
            assert "abc" in result["conversations"]


class TestShouldExport:
    def test_new_conversation(self):
        index = {"conversations": {}}
        assert should_export(index, "abc123", "2026-03-16T10:00:00Z") is True

    def test_updated_conversation(self):
        index = {
            "conversations": {
                "abc123": {
                    "exported_at": "2026-03-15T10:00:00Z",
                }
            }
        }
        assert should_export(index, "abc123", "2026-03-16T10:00:00Z") is True

    def test_unchanged_conversation(self):
        index = {
            "conversations": {
                "abc123": {
                    "exported_at": "2026-03-16T10:00:00Z",
                }
            }
        }
        assert should_export(index, "abc123", "2026-03-15T10:00:00Z") is False


class TestUpdateIndexEntry:
    def test_adds_entry(self):
        index = {"conversations": {}}
        update_index_entry(index, "abc123", "Test", "2026-03-16T10:00:00Z", "2026-03-16_Test_abc123")
        assert "abc123" in index["conversations"]
        assert index["conversations"]["abc123"]["title"] == "Test"
