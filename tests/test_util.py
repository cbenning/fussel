"""
Tests for fussel.generator.util module.
"""

import os
import threading
from unittest.mock import Mock, patch

import pytest

from fussel.generator.util import (
    extract_extension,
    find_unique_slug,
    is_supported_album,
    is_supported_photo,
    quote_url,
)


class TestIsSupportedAlbum:
    """Tests for is_supported_album function."""

    def test_valid_directory(self, temp_dir):
        """Test that a valid directory is supported."""
        test_dir = os.path.join(temp_dir, "valid_album")
        os.makedirs(test_dir)
        assert is_supported_album(test_dir) is True

    def test_hidden_directory(self, temp_dir):
        """Test that hidden directories (starting with .) are not supported."""
        test_dir = os.path.join(temp_dir, ".hidden")
        os.makedirs(test_dir)
        assert is_supported_album(test_dir) is False

    def test_file_not_directory(self, temp_dir):
        """Test that files are not supported."""
        test_file = os.path.join(temp_dir, "not_a_dir.txt")
        with open(test_file, "w") as f:
            f.write("test")
        assert is_supported_album(test_file) is False

    def test_nonexistent_path(self):
        """Test that nonexistent paths are not supported."""
        assert is_supported_album("/nonexistent/path") is False


class TestExtractExtension:
    """Tests for extract_extension function."""

    @pytest.mark.parametrize(
        "path,expected",
        [
            ("photo.jpg", ".jpg"),
            ("photo.JPG", ".jpg"),
            ("photo.PNG", ".png"),
            ("photo.jpeg", ".jpeg"),
            ("photo.gif", ".gif"),
            ("path/to/photo.jpg", ".jpg"),
            ("photo", ""),
            ("photo.", "."),
        ],
    )
    def test_extract_extension(self, path, expected):
        """Test extension extraction for various paths."""
        assert extract_extension(path) == expected


class TestIsSupportedPhoto:
    """Tests for is_supported_photo function."""

    @patch("fussel.generator.util.Config")
    def test_supported_extensions(self, mock_config_class):
        """Test that supported extensions return True."""
        mock_config = Mock()
        mock_config.supported_extensions = (".jpg", ".jpeg", ".gif", ".png")
        mock_config_class.instance.return_value = mock_config

        assert is_supported_photo("photo.jpg") is True
        assert is_supported_photo("photo.jpeg") is True
        assert is_supported_photo("photo.png") is True
        assert is_supported_photo("photo.gif") is True

    @patch("fussel.generator.util.Config")
    def test_unsupported_extensions(self, mock_config_class):
        """Test that unsupported extensions return False."""
        mock_config = Mock()
        mock_config.supported_extensions = (".jpg", ".jpeg", ".gif", ".png")
        mock_config_class.instance.return_value = mock_config

        assert is_supported_photo("photo.txt") is False
        assert is_supported_photo("photo.pdf") is False
        assert is_supported_photo("photo") is False


class TestFindUniqueSlug:
    """Tests for find_unique_slug function."""

    def test_unique_slug_no_collision(self):
        """Test finding a unique slug when no collision exists."""
        slugs = set()
        lock = threading.Lock()
        name = "Test Album"

        result = find_unique_slug(slugs, lock, name)
        assert result == "test-album"
        # Regression test: slug should be added to set and lock should be released
        assert "test-album" in slugs
        # Verify lock is released (can acquire it again without blocking)
        acquired = lock.acquire(blocking=False)
        assert acquired is True, "Lock should be released after function returns"
        lock.release()

    def test_unique_slug_with_collision(self):
        """Test finding a unique slug when collision exists."""
        slugs = {"test-album"}
        lock = threading.Lock()
        name = "Test Album"

        result = find_unique_slug(slugs, lock, name)
        assert result == "test-album-1"
        assert "test-album-1" in slugs

    def test_unique_slug_multiple_collisions(self):
        """Test finding a unique slug with multiple collisions."""
        slugs = {"test-album", "test-album-1", "test-album-2"}
        lock = threading.Lock()
        name = "Test Album"

        result = find_unique_slug(slugs, lock, name)
        assert result == "test-album-3"
        assert "test-album-3" in slugs

    def test_slug_with_special_characters(self):
        """Test slug generation with special characters."""
        slugs = set()
        lock = threading.Lock()
        name = "My Album & Photos!"

        result = find_unique_slug(slugs, lock, name)
        assert result == "my-album-photos"
        assert "my-album-photos" in slugs

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("Café", "cafe"),
            ("日本旅行", "ri-ben-lu-xing"),
            ("Фото", "foto"),
            ("Zoë – Ünïcode", "zoe-unicode"),
        ],
    )
    def test_non_english_names_are_transliterated(self, name, expected):
        assert find_unique_slug(set(), threading.Lock(), name) == expected

    @pytest.mark.parametrize("name", ["\U0001f389\U0001f389", "!!!", "---", "   "])
    def test_names_without_letters_get_a_fallback_slug(self, name):
        """An empty slug would put an album's files in its parent folder and break its URL."""
        slugs = set()
        lock = threading.Lock()

        first = find_unique_slug(slugs, lock, name)
        second = find_unique_slug(slugs, lock, name)

        assert first == "untitled"
        assert second == "untitled-1"


class TestQuoteUrl:
    """URLs built from site.http_root keep their scheme and host unencoded (#233)."""

    @pytest.mark.parametrize(
        "url,expected",
        [
            ("/static/_gallery/albums/trip", "/static/_gallery/albums/trip"),
            ("/my album/static", "/my%20album/static"),
            ("https://example.com/my/album/static", "https://example.com/my/album/static"),
            ("http://example.com:8080/a b#c", "http://example.com:8080/a%20b%23c"),
            ("//cdn.example.com/x y", "//cdn.example.com/x%20y"),
            ("static/_gallery", "static/_gallery"),
            ("/gallery//static", "/gallery/static"),
            ("https://example.com//my//album/static", "https://example.com/my/album/static"),
        ],
    )
    def test_quotes_only_the_path(self, url, expected):
        assert quote_url(url) == expected
