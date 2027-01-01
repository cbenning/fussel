"""
Tests for fussel.generator.config module.
"""

import os
from unittest.mock import Mock, patch

import pytest

from fussel.generator.config import (
    DEFAULT_PEOPLE_MANIFEST_PHOTOS,
    DEFAULT_PHOTO_SIZES,
    DEFAULT_WATERMARK_PATH,
    DEFAULT_WATERMARK_SIZE_RATIO,
    PACKAGE_DIR,
    Config,
    resolve_watermark_path,
)


class TestConfigSingleton:
    """Tests for Config singleton pattern."""

    def test_cannot_instantiate_directly(self):
        """Test that Config cannot be instantiated directly."""
        with pytest.raises(RuntimeError, match="Call instance\\(\\) instead"):
            Config()

    def test_instance_returns_singleton(self):
        """Test that instance() returns the same object."""
        instance1 = Config.instance()
        instance2 = Config.instance()

        assert instance1 is instance2
        assert instance1 is Config._instance

    def test_init_creates_instance(self):
        """Test that init() creates and populates an instance."""
        mock_yaml_config = Mock()
        mock_yaml_config.getKey = Mock(
            side_effect=lambda key, default=None: {
                "gallery.input_path": "/test/input",
                "gallery.output_path": "/test/output",
            }.get(key, default)
        )

        Config.init(mock_yaml_config)

        instance = Config.instance()
        assert instance is not None
        assert instance.input_photos_dir == "/test/input"


class TestConfigInitialization:
    """Tests for Config initialization and value extraction."""

    def test_init_with_full_config(self):
        """Test initialization with all config values provided."""
        mock_yaml_config = Mock()
        mock_yaml_config.getKey = Mock(
            side_effect=lambda key, default=None: {
                "gallery.input_path": "/test/input",
                "gallery.output_path": "/test/output",
                "gallery.people.enable": True,
                "gallery.watermark.enable": True,
                "gallery.watermark.path": "/custom/watermark.png",
                "gallery.watermark.size_ratio": 0.5,
                "gallery.albums.recursive": False,
                "gallery.albums.recursive_name_pattern": "{parent} - {album}",
                "gallery.overwrite": True,
                "gallery.parallel_tasks": 4,
                "site.http_root": "/gallery/",
                "site.title": "My Gallery",
            }.get(key, default)
        )

        Config.init(mock_yaml_config)
        instance = Config.instance()

        assert instance.input_photos_dir == "/test/input"
        assert instance.output_path == "/test/output"
        assert instance.people_enabled is True
        assert instance.watermark_enabled is True
        assert instance.watermark_path == "/custom/watermark.png"
        assert instance.watermark_ratio == 0.5
        assert instance.recursive_albums is False
        assert instance.recursive_albums_name_pattern == "{parent} - {album}"
        assert instance.overwrite is True
        assert instance.parallel_tasks == 4
        assert instance.http_root == "/gallery/"
        assert instance.site_name == "My Gallery"

    def test_init_with_defaults(self):
        """Test initialization with missing values uses defaults."""
        mock_yaml_config = Mock()
        mock_yaml_config.getKey = Mock(
            side_effect=lambda key, default=None: {
                "gallery.input_path": "/test/input",
                "gallery.output_path": "/test/output",
            }.get(key, default)
        )

        Config.init(mock_yaml_config)
        instance = Config.instance()

        assert instance.people_enabled is True  # Default
        assert instance.watermark_enabled is True  # Default
        assert instance.watermark_path == resolve_watermark_path(DEFAULT_WATERMARK_PATH)  # Default
        assert instance.watermark_ratio == DEFAULT_WATERMARK_SIZE_RATIO  # Default
        assert instance.recursive_albums is True  # Default
        assert instance.overwrite is False  # Default
        assert instance.http_root == "/"  # Default

    def test_type_conversions(self):
        """Test that config values are properly type-converted."""
        mock_yaml_config = Mock()
        mock_yaml_config.getKey = Mock(
            side_effect=lambda key, default=None: {
                "gallery.input_path": "/test/input",
                "gallery.output_path": "/test/output",
                "gallery.people.enable": "true",  # String that should become bool
                "gallery.watermark.size_ratio": "0.4",  # String that should become float
                "gallery.parallel_tasks": "8",  # String that should become int
            }.get(key, default)
        )

        Config.init(mock_yaml_config)
        instance = Config.instance()

        # Note: bool('true') is True, bool('false') is also True (non-empty string)
        # So the conversion depends on the actual value
        assert isinstance(instance.watermark_ratio, float)
        assert isinstance(instance.parallel_tasks, int)

    @patch("fussel.generator.config.os.cpu_count")
    def test_parallel_tasks_default_calculation(self, mock_cpu_count):
        """Test that parallel_tasks defaults to cpu_count/2."""
        mock_cpu_count.return_value = 8

        mock_yaml_config = Mock()
        mock_yaml_config.getKey = Mock(
            side_effect=lambda key, default=None: {
                "gallery.input_path": "/test/input",
                "gallery.output_path": "/test/output",
            }.get(key, default)
        )

        Config.init(mock_yaml_config)
        instance = Config.instance()

        assert instance.parallel_tasks == 4  # 8 / 2

    @patch("fussel.generator.config.os.cpu_count")
    def test_parallel_tasks_minimum_one(self, mock_cpu_count):
        """Test that parallel_tasks is at least 1."""
        mock_cpu_count.return_value = 1  # cpu_count/2 would be 0.5

        mock_yaml_config = Mock()
        mock_yaml_config.getKey = Mock(
            side_effect=lambda key, default=None: {
                "gallery.input_path": "/test/input",
                "gallery.output_path": "/test/output",
            }.get(key, default)
        )

        Config.init(mock_yaml_config)
        instance = Config.instance()

        assert instance.parallel_tasks >= 1

    def test_supported_extensions(self):
        """Test that supported_extensions is set correctly."""
        mock_yaml_config = Mock()
        mock_yaml_config.getKey = Mock(
            side_effect=lambda key, default=None: {
                "gallery.input_path": "/test/input",
                "gallery.output_path": "/test/output",
            }.get(key, default)
        )

        Config.init(mock_yaml_config)
        instance = Config.instance()

        assert instance.supported_extensions == (".avif", ".jpg", ".jpeg", ".gif", ".png", ".webp")

    def test_people_manifest_photos_default(self):
        """Test that people_manifest_photos defaults to DEFAULT_PEOPLE_MANIFEST_PHOTOS."""
        mock_yaml_config = Mock()
        mock_yaml_config.getKey = Mock(
            side_effect=lambda key, default=None: {
                "gallery.input_path": "/test/input",
            }.get(key, default)
        )

        Config.init(mock_yaml_config)

        assert Config.instance().people_manifest_photos == DEFAULT_PEOPLE_MANIFEST_PHOTOS == 6

    def test_people_manifest_photos_custom(self):
        """Test that people_manifest_photos can be overridden via config."""
        mock_yaml_config = Mock()
        mock_yaml_config.getKey = Mock(
            side_effect=lambda key, default=None: {
                "gallery.input_path": "/test/input",
                "gallery.people.manifest_photos": 12,
            }.get(key, default)
        )

        Config.init(mock_yaml_config)

        assert Config.instance().people_manifest_photos == 12

    def test_photo_sizes_default(self):
        """Test that photo_sizes defaults to DEFAULT_PHOTO_SIZES."""
        mock_yaml_config = Mock()
        mock_yaml_config.getKey = Mock(
            side_effect=lambda key, default=None: {
                "gallery.input_path": "/test/input",
                "gallery.output_path": "/test/output",
            }.get(key, default)
        )

        Config.init(mock_yaml_config)
        instance = Config.instance()

        assert instance.photo_sizes == DEFAULT_PHOTO_SIZES

    def test_photo_sizes_custom(self):
        """Test that photo_sizes can be overridden via config."""
        custom_sizes = [[320, 320], [640, 640]]
        mock_yaml_config = Mock()
        mock_yaml_config.getKey = Mock(
            side_effect=lambda key, default=None: {
                "gallery.input_path": "/test/input",
                "gallery.output_path": "/test/output",
                "gallery.photo_sizes": custom_sizes,
            }.get(key, default)
        )

        Config.init(mock_yaml_config)
        instance = Config.instance()

        assert instance.photo_sizes == [(320, 320), (640, 640)]

    def test_exif_gps_is_off_by_default(self):
        mock_yaml_config = Mock()
        mock_yaml_config.getKey = Mock(
            side_effect=lambda key, default=None: {"gallery.input_path": "/in"}.get(key, default)
        )

        Config.init(mock_yaml_config)

        assert Config.instance().exif_gps is False

    def test_exif_gps_can_be_enabled(self):
        mock_yaml_config = Mock()
        mock_yaml_config.getKey = Mock(
            side_effect=lambda key, default=None: {"gallery.input_path": "/in", "gallery.exif.gps": True}.get(
                key, default
            )
        )

        Config.init(mock_yaml_config)

        assert Config.instance().exif_gps is True

    @pytest.mark.parametrize("value", ["false", "False", "no", "0", 0, None, "on please"])
    def test_exif_gps_stays_off_for_anything_but_true(self, value):
        mock_yaml_config = Mock()
        mock_yaml_config.getKey = Mock(
            side_effect=lambda key, default=None: {"gallery.input_path": "/in", "gallery.exif.gps": value}.get(
                key, default
            )
        )

        Config.init(mock_yaml_config)

        assert Config.instance().exif_gps is False


class TestResolveWatermarkPath:
    def test_default_path_finds_bundled_watermark_from_any_directory(self, tmp_path, monkeypatch):
        """The Docker image runs from /, so the default relative path must not depend on the cwd."""
        monkeypatch.chdir(tmp_path)

        resolved = resolve_watermark_path(DEFAULT_WATERMARK_PATH)

        assert os.path.isabs(resolved)
        assert os.path.isfile(resolved)
        assert resolved == os.path.join(PACKAGE_DIR, DEFAULT_WATERMARK_PATH)

    def test_path_relative_to_cwd_wins(self, tmp_path, monkeypatch):
        (tmp_path / "mine.png").write_bytes(b"x")
        monkeypatch.chdir(tmp_path)

        assert resolve_watermark_path("mine.png") == "mine.png"

    def test_absolute_path_is_unchanged(self):
        assert resolve_watermark_path("/custom/watermark.png") == "/custom/watermark.png"

    def test_missing_path_is_returned_as_is(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)

        assert resolve_watermark_path("nope/missing.png") == "nope/missing.png"


BOOL_KEYS = {
    "gallery.people.enable": "people_enabled",
    "gallery.albums.enable": "albums_enabled",
    "gallery.photos.enable": "photos_enabled",
    "gallery.watermark.enable": "watermark_enabled",
    "gallery.albums.recursive": "recursive_albums",
    "gallery.overwrite": "overwrite",
    "gallery.allow_download": "allow_download",
    "site.theme.allow_toggle": "theme_allow_toggle",
}


def init_with(values):
    Config._instance = None
    yaml_config = Mock()
    yaml_config.getKey = Mock(
        side_effect=lambda key, default=None: {"gallery.input_path": "/test/input", **values}.get(key, default)
    )
    Config.init(yaml_config)
    return Config.instance()


class TestBooleanParsing:
    """Boolean options parse strictly: the string "false" must not mean True (#232)."""

    @pytest.mark.parametrize("key,attr", sorted(BOOL_KEYS.items()))
    @pytest.mark.parametrize("raw", [False, "false", "False", "FALSE", "no", "No", "off", "OFF"])
    def test_false_values(self, key, attr, raw):
        assert getattr(init_with({key: raw}), attr) is False

    @pytest.mark.parametrize("key,attr", sorted(BOOL_KEYS.items()))
    @pytest.mark.parametrize("raw", [True, "true", "True", "TRUE", "yes", "Yes", "on", "ON"])
    def test_true_values(self, key, attr, raw):
        assert getattr(init_with({key: raw}), attr) is True

    @pytest.mark.parametrize("raw", ["maybe", "", "1", 1, 0, [True]])
    def test_invalid_value_exits_naming_key_and_value(self, raw, capsys):
        with pytest.raises(SystemExit) as exc:
            init_with({"gallery.allow_download": raw})

        assert exc.value.code == 1
        out = capsys.readouterr().out
        assert "gallery.allow_download" in out
        assert repr(raw) in out


class TestThemeConfig:
    """Theme presets and default color mode validate strictly against the curated allowlists."""

    def test_theme_defaults(self):
        cfg = init_with({})
        assert cfg.theme_light == "light"
        assert cfg.theme_dark == "dark"
        assert cfg.theme_default == "auto"
        assert cfg.theme_allow_toggle is True

    def test_theme_custom_values(self):
        cfg = init_with(
            {
                "site.theme.light": "Silk",
                "site.theme.dark": "COFFEE",
                "site.theme.default": "Dark",
                "site.theme.allow_toggle": False,
            }
        )
        assert cfg.theme_light == "silk"
        assert cfg.theme_dark == "coffee"
        assert cfg.theme_default == "dark"
        assert cfg.theme_allow_toggle is False

    @pytest.mark.parametrize("key", ["site.theme.light", "site.theme.dark"])
    def test_invalid_theme_name_exits(self, key, capsys):
        with pytest.raises(SystemExit) as exc:
            init_with({key: "cyberpunk"})
        assert exc.value.code == 1
        assert key in capsys.readouterr().out

    def test_invalid_theme_default_exits(self, capsys):
        with pytest.raises(SystemExit) as exc:
            init_with({"site.theme.default": "midnight"})
        assert exc.value.code == 1
        assert "site.theme.default" in capsys.readouterr().out
