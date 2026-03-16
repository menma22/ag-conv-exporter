"""Tests for artifacts module."""

import tempfile
from pathlib import Path

from ag_conv_exporter.artifacts import ArtifactInfo, extract_artifacts, save_artifacts


class TestExtractArtifacts:
    def test_extracts_code_edit(self):
        messages = [
            {"role": "user", "content": "fix bug"},
            {
                "role": "tool",
                "tool_name": "code_edit",
                "content": "edited",
                "file_path": "src/app.py",
                "diff": "--- a/src/app.py\n+++ b/src/app.py\n-old\n+new",
            },
        ]
        artifacts = extract_artifacts(messages)
        assert len(artifacts) == 1
        assert artifacts[0].file_path == "src/app.py"
        assert artifacts[0].action == "modify"
        assert artifacts[0].diff is not None

    def test_ignores_non_tool(self):
        messages = [
            {"role": "user", "content": "hello"},
            {"role": "assistant", "content": "hi"},
        ]
        assert extract_artifacts(messages) == []

    def test_create_action(self):
        messages = [
            {
                "role": "tool",
                "tool_name": "code_edit",
                "content": "created",
                "file_path": "new_file.py",
                "diff": "+line1\n+line2\n+line3",
            },
        ]
        artifacts = extract_artifacts(messages)
        assert artifacts[0].action == "create"


class TestSaveArtifacts:
    def test_saves_diff(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            artifacts_dir = Path(tmpdir) / "artifacts"
            artifacts = [
                ArtifactInfo(
                    file_path="src/app.py",
                    action="modify",
                    diff="-old\n+new",
                ),
            ]
            result = save_artifacts(artifacts, artifacts_dir)
            assert len(result) == 1
            assert "diff_file" in result[0]
            assert (artifacts_dir / "src_app.py.diff").exists()

    def test_empty_artifacts(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            result = save_artifacts([], Path(tmpdir) / "artifacts")
            assert result == []


class TestArtifactInfo:
    def test_safe_filename(self):
        art = ArtifactInfo(file_path="src/components/Button.tsx", action="modify")
        assert art.safe_filename() == "src_components_Button.tsx"
