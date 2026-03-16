"""Tests for formatter module."""

from pathlib import Path

from ag_conv_exporter.formatter import (
    generate_conversation_md,
    generate_metadata_json,
    _extract_model,
    _format_time,
)


class TestFormatTime:
    def test_valid_iso(self):
        assert _format_time("2026-03-16T14:30:00Z") == "14:30:00"

    def test_empty(self):
        assert _format_time("") == "??:??:??"

    def test_invalid(self):
        assert _format_time("not-a-date") == "??:??:??"


class TestExtractModel:
    def test_finds_model(self):
        messages = [
            {"role": "user", "content": "hello"},
            {"role": "assistant", "content": "hi", "model": "gemini-3-pro"},
        ]
        assert _extract_model(messages) == "gemini-3-pro"

    def test_no_model(self):
        messages = [{"role": "user", "content": "hello"}]
        assert _extract_model(messages) == ""


class TestGenerateConversationMd:
    def test_basic_output(self):
        messages = [
            {"role": "user", "content": "Hello", "timestamp": "2026-03-16T14:30:00Z"},
            {"role": "assistant", "content": "Hi there!", "timestamp": "2026-03-16T14:30:15Z"},
        ]
        metadata = {"createdTime": "2026-03-16T14:30:00Z"}

        result = generate_conversation_md(
            title="Test Chat",
            cascade_id="abc123",
            metadata=metadata,
            messages=messages,
            workspace_path=Path("C:/test/project"),
        )

        assert "# Test Chat" in result
        assert "## User (14:30:00)" in result
        assert "## Assistant (14:30:15)" in result
        assert "Hello" in result
        assert "Hi there!" in result

    def test_tool_call(self):
        messages = [
            {
                "role": "tool",
                "tool_name": "code_edit",
                "content": "edited file",
                "file_path": "src/app.py",
                "diff": "+new line",
            },
        ]
        result = generate_conversation_md("Test", "abc", {}, messages, None)
        assert "### Tool Call: code_edit" in result
        assert "src/app.py" in result


class TestGenerateMetadataJson:
    def test_basic(self):
        metadata = {
            "createdTime": "2026-03-16T14:30:00Z",
            "lastModifiedTime": "2026-03-16T15:00:00Z",
        }
        messages = [{"role": "user", "content": "test"}]

        result = generate_metadata_json(
            cascade_id="abc123",
            title="Test",
            metadata=metadata,
            messages=messages,
            workspace_path=Path("C:/test"),
        )

        assert result["conversation_id"] == "abc123"
        assert result["title"] == "Test"
        assert result["message_count"] == 1
        assert "exported_at" in result
