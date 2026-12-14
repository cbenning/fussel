"""
Tests for SiteGenerator class in fussel.generator.generate module.
"""

import io
import json
import os
from unittest.mock import Mock, patch

import pytest
import yaml
from PIL import Image, ImageFile

from fussel.fussel import YamlConfig
from fussel.generator.generate import Config, SiteGenerator


class TestSiteGenerator:
    """Tests for SiteGenerator class."""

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

    def _generate(self, tmp_path, overwrite=False, output=None, http_root="/"):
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
                    "site": {"title": "Test Gallery", "http_root": http_root},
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

    @pytest.mark.parametrize(
        "http_root,prefix",
        [
            ("/", "/static/_gallery/albums/trip/"),
            ("/my/album/", "/my/album/static/_gallery/albums/trip/"),
            ("https://example.com/my/album/", "https://example.com/my/album/static/_gallery/albums/trip/"),
            ("https://example.com:8443/my album", "https://example.com:8443/my%20album/static/_gallery/albums/trip/"),
        ],
    )
    def test_photo_urls_use_http_root(self, tmp_path, http_root, prefix):
        """A full-URL http_root keeps its scheme and host; only the path part is URL-encoded (#233)."""
        output = self._generate(tmp_path, http_root=http_root)

        photo = json.loads((output / "static" / "_gallery" / "data" / "albums.json").read_text())["trip"]["photos"][0]
        urls = [photo["src"], photo["thumb"], photo["originalSrc"]]
        for value in photo["srcSet"].values():
            urls += value if isinstance(value, list) else [value]  # a plain string since #270
        for url in urls:
            assert url.startswith(prefix), url
            assert "\\" not in url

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

    @pytest.mark.parametrize("output", ["photos/site", "photos/Trip/site", "photos/Trip/deeper/still/site", "photos"])
    def test_output_inside_input_is_refused(self, tmp_path, capsys, output):
        photos = tmp_path / "photos"
        (photos / "Trip").mkdir(parents=True)

        with pytest.raises(SystemExit) as exc:
            self._generate(tmp_path, output=tmp_path / output)

        assert exc.value.code == 1
        assert "gallery.output_path must not be gallery.input_path or inside it" in capsys.readouterr().out
        # refused before anything was written
        assert sorted(p.name for p in photos.iterdir()) == ["Trip"]
        assert not (tmp_path / output / "static").exists()

    def test_output_inside_input_through_a_symlink_is_refused(self, tmp_path):
        (tmp_path / "photos" / "site").mkdir(parents=True)
        link = tmp_path / "site-link"
        link.symlink_to(tmp_path / "photos" / "site", target_is_directory=True)

        with pytest.raises(SystemExit):
            self._generate(tmp_path, output=link)

    def test_output_inside_input_under_another_mount_point_is_refused(self, tmp_path, monkeypatch):
        """Two Docker mounts of one host folder have unrelated paths, so compare the folders themselves."""
        (tmp_path / "photos" / "site").mkdir(parents=True)
        mount = tmp_path / "output-mount"
        mount.symlink_to(tmp_path / "photos" / "site", target_is_directory=True)
        # Without this, the symlink would be resolved and the paths compared
        monkeypatch.setattr("fussel.generator.generate.os.path.realpath", os.path.abspath)

        with pytest.raises(SystemExit):
            self._generate(tmp_path, output=mount)

    @pytest.mark.parametrize("output", ["site", "elsewhere/site", ""])
    def test_output_outside_input_is_accepted(self, tmp_path, output):
        # "" is the parent of the input folder: the site is written around the photos, not among them
        (tmp_path / "elsewhere").mkdir()

        assert self._generate(tmp_path, output=tmp_path / output).is_dir()

    def test_output_next_to_a_folder_with_the_same_name_prefix_is_accepted(self, tmp_path):
        assert self._generate(tmp_path, output=tmp_path / "photos-site").is_dir()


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

    @pytest.mark.parametrize("content", ["svg", "empty", "truncated png"])
    def test_generate_exits_early_when_watermark_image_cannot_be_read(self, tmp_path, capsys, monkeypatch, content):
        from fussel.generator.generate import Albums, People, Photos, Site

        for cls in (Config, Albums, People, Photos, Site):
            monkeypatch.setattr(cls, "_instance", None)
        png = io.BytesIO()
        Image.new("RGBA", (50, 50), "red").save(png, "PNG")
        watermark = tmp_path / "watermark.png"
        watermark.write_bytes(
            {"svg": b"<svg/>", "empty": b"", "truncated png": png.getvalue()[: png.getvalue().index(b"IDAT") + 8]}[
                content
            ]
        )
        album = tmp_path / "photos" / "Trip"
        album.mkdir(parents=True)
        Image.new("RGB", (200, 100), "blue").save(album / "one.jpg")
        config_path = tmp_path / "config.yml"
        config_path.write_text(
            yaml.dump(
                {
                    "gallery": {
                        "input_path": str(tmp_path / "photos"),
                        "output_path": str(tmp_path / "site"),
                        "parallel_tasks": 1,
                        "people": {"enable": False},
                        "watermark": {"enable": True, "path": str(watermark)},
                    }
                }
            )
        )

        with pytest.raises(SystemExit) as exc:
            SiteGenerator(YamlConfig(str(config_path))).generate()

        assert exc.value.code == 1
        assert "Watermark image cannot be read" in capsys.readouterr().out
        assert not (tmp_path / "site").exists()
        assert ImageFile.LOAD_TRUNCATED_IMAGES is True
