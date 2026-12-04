"""
Tests for recursive sub-albums and gallery.albums.recursive_name_pattern.

These run the real Albums.process_path on a small folder tree, with a real YamlConfig,
because the photos are processed in worker processes that need a picklable config.
"""

import pytest
import yaml
from PIL import Image

from fussel.fussel import YamlConfig
from fussel.generator.config import Config
from fussel.generator.generate import Albums


def make_tree(root, folders):
    """Create one small JPEG in each folder, given as paths relative to root."""
    for folder in folders:
        path = root / folder
        path.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (60, 40), "red").save(path / "photo.jpg")


def run(tmp_path, albums_config):
    root = tmp_path / "in"
    out = tmp_path / "out"
    out.mkdir()
    config_file = tmp_path / "config.yml"
    config_file.write_text(
        yaml.safe_dump(
            {
                "gallery": {
                    "input_path": str(root),
                    "output_path": str(out),
                    "photo_sizes": [[40, 40]],
                    "watermark": {"enable": False},
                    "people": {"enable": False},
                    "albums": albums_config,
                    "parallel_tasks": 1,
                }
            }
        )
    )
    yaml_config = YamlConfig(str(config_file))
    Config.init(yaml_config)
    Albums.instance().process_path(str(root), str(out), "/ext", yaml_config)
    return {album.name: album for album in Albums.instance().albums.values()}


@pytest.fixture
def tree(tmp_path):
    make_tree(tmp_path / "in", ["Trips", "Trips/Paris", "Trips/Paris/Louvre", "Trips/.hidden"])


def test_sub_albums_are_named_with_the_default_pattern(tmp_path, tree):
    albums = run(tmp_path, {"recursive": True})

    assert set(albums) == {"Trips", "Trips > Paris", "Trips > Paris > Louvre"}
    for album in albums.values():
        assert len(album.photos) == 1


def test_sub_albums_use_a_custom_name_pattern(tmp_path, tree):
    albums = run(tmp_path, {"recursive": True, "recursive_name_pattern": "{album} ({parent_album})"})

    assert set(albums) == {"Trips", "Paris (Trips)", "Louvre (Paris (Trips))"}


def test_sub_albums_get_their_own_output_folder_and_urls(tmp_path, tree):
    albums = run(tmp_path, {"recursive": True})

    paris = albums["Trips > Paris"]
    assert (tmp_path / "out" / paris.slug).is_dir()
    assert paris.photos[0].src.startswith(f"/ext/{paris.slug}/")
    assert albums["Trips"].slug != paris.slug


def test_sub_albums_are_ignored_when_recursion_is_off(tmp_path, tree):
    albums = run(tmp_path, {"recursive": False})

    assert set(albums) == {"Trips"}


def test_a_folder_with_only_sub_albums_is_not_an_album_itself(tmp_path):
    make_tree(tmp_path / "in", ["Years/2024"])

    albums = run(tmp_path, {"recursive": True})

    assert set(albums) == {"Years > 2024"}
