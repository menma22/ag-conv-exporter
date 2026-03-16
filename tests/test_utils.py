"""Tests for utils module."""

import sys
from pathlib import Path

from ag_conv_exporter.utils import (
    make_folder_name,
    sanitize_for_filename,
    uri_to_path,
)


class TestUriToPath:
    def test_windows_encoded_uri(self):
        uri = "file:///c%3A/Users/mahiro/projects/my-app"
        result = uri_to_path(uri)
        if sys.platform == "win32":
            assert str(result) == "c:\\Users\\mahiro\\projects\\my-app"
        else:
            assert "mahiro" in str(result)

    def test_windows_plain_uri(self):
        uri = "file:///C:/Users/mahiro/projects/my-app"
        result = uri_to_path(uri)
        assert "mahiro" in str(result)

    def test_empty_uri(self):
        assert uri_to_path("") == Path()

    def test_plain_path(self):
        result = uri_to_path("C:/Users/test/project")
        assert "test" in str(result)


class TestSanitizeForFilename:
    def test_removes_invalid_chars(self):
        assert sanitize_for_filename('test<>:"/\\|?*file') == "test_file"

    def test_truncates(self):
        long_name = "a" * 100
        assert len(sanitize_for_filename(long_name, max_len=50)) == 50

    def test_empty_returns_untitled(self):
        assert sanitize_for_filename("") == "untitled"

    def test_preserves_japanese(self):
        result = sanitize_for_filename("プロジェクト計画")
        assert result == "プロジェクト計画"


class TestMakeFolderName:
    def test_basic(self):
        result = make_folder_name("My Project", "2026-03-16T14:30:00Z", "aaa111-bbb222")
        assert result == "2026-03-16_My Project_aaa111"

    def test_invalid_date_fallback(self):
        result = make_folder_name("Test", "invalid", "abc123")
        # Should still produce a date string (today's date)
        assert "_Test_abc123" in result

    def test_japanese_title(self):
        result = make_folder_name("プロジェクト計画", "2026-03-16T10:00:00Z", "xyz789")
        assert "プロジェクト計画" in result
        assert "2026-03-16" in result
