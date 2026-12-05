"""
Tests for SiteGenerator class in fussel.generator.generate module.
"""

import json
import os
from unittest.mock import Mock, patch

import pytest
import yaml

from fussel.fussel import YamlConfig
from fussel.generator.generate import Albums, Config, People, Photos, Site, SiteGenerator


class TestSiteGenerator:
    """Tests for SiteGenerator class."""

    def setup_method(self):
        """Reset singletons before each test."""
        Config._instance = None
        Albums._instance = None
        People._instance = None
        Site._instance = None
        Photos._instance = None

    def test_site_generator_initialization(self, sample_config_dict):
        """Test SiteGenerator initialization."""
        mock_yaml_config = Mock()
        mock_yaml_config.getKey = Mock(
            side_effect=lambda key, default=None: {
                "gallery.input_path": "/test/input",
                "gallery.output_path": "/test/output",
            }.get(key, default)
        )

        generator = SiteGenerator(mock_yaml_config)

        assert generator.yaml_config == mock_yaml_config
        assert generator.unique_person_slugs == {}
        assert Config.instance() is not None

    def _generate(self, tmp_path, overwrite=False, output=None):
        """Run a real generate() over one tiny album, returning the output dir."""
        from PIL import Image

        album = tmp_path / "photos" / "Trip"
        if not album.exists():
            album.mkdir(parents=True)
            Image.new("RGB", (200, 100), "red").save(album / "one.jpg")
        output = output or tmp_path / "site"
        config_path = tmp_path / "config.yml"
        config_path.write_text(
            yaml.dump(
                {
                    "gallery": {
                        "input_path": str(tmp_path / "photos"),
                        "output_path": str(output),
                        "overwrite": overwrite,
                        "parallel_tasks": 1,
                        "people": {"enable": False},
                        "watermark": {"enable": False},
                    },
                    "site": {"title": "Test Gallery", "http_root": "/"},
                }
            )
        )
        SiteGenerator(YamlConfig(str(config_path))).generate()
        return output

    def test_generate_writes_json_data_into_output(self, tmp_path):
        """Gallery data lands as JSON under <output>/static/_gallery/data."""
        output = self._generate(tmp_path)

        data_dir = output / "static" / "_gallery" / "data"
        site = json.loads((data_dir / "site.json").read_text())
        albums = json.loads((data_dir / "albums.json").read_text())
        assert site["site_name"] == "Test Gallery"
        assert list(albums) == ["trip"]
        assert albums["trip"]["name"] == "Trip"
        assert len(json.loads((data_dir / "photos.json").read_text())) == 1
        assert json.loads((data_dir / "people.json").read_text()) == {}
        assert (output / "static" / "_gallery" / "albums" / "trip").is_dir()

    def test_generate_writes_people_manifest_at_site_root(self, tmp_path):
        """people.json goes next to index.html, and is removed again when people are disabled."""
        output = self._generate(tmp_path)
        # people are disabled in the helper config, so there is no manifest
        assert not (output / "people.json").exists()

        (output / "people.json").write_text("stale")
        with patch("fussel.generator.generate.write_people_manifest") as mock_write:
            SiteGenerator(YamlConfig(str(tmp_path / "config.yml"))).generate()
        mock_write.assert_called_once()
        site_root, _people, enabled, count = mock_write.call_args.args
        assert site_root == str(output)
        assert enabled is False
        assert count == 6

    def test_generate_with_overwrite_only_clears_gallery_files(self, tmp_path):
        """Overwrite wipes stale generated files but leaves the rest of the output dir alone."""
        output = tmp_path / "site"
        stale = output / "static" / "_gallery" / "albums" / "stale.txt"
        stale.parent.mkdir(parents=True)
        stale.write_text("old")
        keep = output / "keep.txt"
        keep.write_text("mine")

        self._generate(tmp_path, overwrite=True)

        assert not stale.exists()
        assert keep.read_text() == "mine"

    @staticmethod
    def _new_run():
        """Forget the singletons, as a new fussel process would."""
        from fussel.generator.generate import Albums, Config, People, Photos, Site

        for cls in (Config, Albums, People, Photos, Site):
            cls._instance = None

    @staticmethod
    def _like_two_mounts(monkeypatch):
        """Make paths to one folder look unrelated, as two Docker bind mounts of it do."""
        monkeypatch.setattr("fussel.generator.generate.os.path.realpath", os.path.abspath)

    def _rerun(self, tmp_path, output):
        """Generate twice, as a user rerunning fussel would, and return the album slugs."""
        self._generate(tmp_path, output=output)
        # main() copies the web app next to the gallery data, which a rescan must also skip
        (output / "assets").mkdir(exist_ok=True)
        (output / "assets" / "logo.png").write_bytes(b"")
        self._new_run()
        self._generate(tmp_path, output=output)
        return list(json.loads((output / "static" / "_gallery" / "data" / "albums.json").read_text()))

    def test_output_inside_input_is_not_imported_as_an_album(self, tmp_path):
        assert self._rerun(tmp_path, tmp_path / "photos" / "site") == ["trip"]

    def test_output_inside_an_album_is_not_imported_as_a_sub_album(self, tmp_path):
        output = tmp_path / "photos" / "Trip" / "site"

        assert self._rerun(tmp_path, output) == ["trip"]
        albums = json.loads((output / "static" / "_gallery" / "data" / "albums.json").read_text())
        assert [photo["name"] for photo in albums["trip"]["photos"]] == ["one.jpg"]

    def test_output_inside_input_through_a_symlink_is_skipped(self, tmp_path):
        real_output = tmp_path / "photos" / "site"
        real_output.mkdir(parents=True)
        link = tmp_path / "site-link"
        link.symlink_to(real_output, target_is_directory=True)

        self._generate(tmp_path, output=link)
        self._new_run()
        self._generate(tmp_path, output=link)

        albums = json.loads((real_output / "static" / "_gallery" / "data" / "albums.json").read_text())
        assert list(albums) == ["trip"]

    @pytest.mark.parametrize("parent", ["photos", "photos/Trip"])
    def test_output_inside_input_under_another_mount_point_is_skipped(self, tmp_path, monkeypatch, parent):
        from PIL import Image

        real_output = tmp_path / parent / "site"
        real_output.mkdir(parents=True)
        (tmp_path / "photos" / "Trip").mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (200, 100), "red").save(tmp_path / "photos" / "Trip" / "one.jpg")
        mount = tmp_path / "output-mount"
        mount.symlink_to(real_output, target_is_directory=True)
        self._like_two_mounts(monkeypatch)

        assert self._rerun(tmp_path, mount) == ["trip"]

    def test_input_under_another_mount_point_as_output_is_refused(self, tmp_path, capsys, monkeypatch):
        photos = tmp_path / "photos"
        photos.mkdir()
        mount = tmp_path / "output-mount"
        mount.symlink_to(photos, target_is_directory=True)
        self._like_two_mounts(monkeypatch)

        with pytest.raises(SystemExit) as exc:
            self._generate(tmp_path, output=mount)

        assert exc.value.code == 1
        assert "gallery.output_path must not be the same folder as gallery.input_path" in capsys.readouterr().out
        assert sorted(p.name for p in photos.iterdir()) == ["Trip"]

    def test_output_equal_to_input_is_refused(self, tmp_path, capsys):
        photos = tmp_path / "photos"

        with pytest.raises(SystemExit) as exc:
            self._generate(tmp_path, output=photos)

        assert exc.value.code == 1
        assert "gallery.output_path must not be the same folder as gallery.input_path" in capsys.readouterr().out
        assert sorted(p.name for p in photos.iterdir()) == ["Trip"]


class TestWatermarkValidation:
    @patch("fussel.generator.generate.Albums")
    @patch("fussel.generator.generate.Config")
    def test_generate_exits_early_when_watermark_image_is_missing(self, mock_config_class, mock_albums_class, capsys):
        mock_config = Mock()
        mock_config.watermark_enabled = True
        mock_config.watermark_path = "/nope/missing.png"
        mock_config_class.instance.return_value = mock_config
        generator = SiteGenerator.__new__(SiteGenerator)
        generator.yaml_config = Mock()

        with pytest.raises(SystemExit) as exc:
            generator.generate()

        assert exc.value.code == 1
        assert "Watermark image not found" in capsys.readouterr().out
        mock_albums_class.instance.assert_not_called()
