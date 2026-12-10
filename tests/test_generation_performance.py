"""
Generation runs one worker pool for the whole gallery and opens each input photo as few times as it simply can.
"""

import os
import struct
import zlib

import pytest
import yaml
from PIL import Image

from fussel.fussel import YamlConfig
from fussel.generator import generate
from fussel.generator.config import Config
from fussel.generator.generate import Albums, People, Photo, PhotoProcessingFailure
from tests.test_face_detection_parallel import XMP


@pytest.fixture(autouse=True)
def reset_singletons():
    for cls in (People, Albums):
        cls._instance = None
    yield
    for cls in (People, Albums):
        cls._instance = None
    Config._instance = None


def write_config(tmp_path, root, out):
    config_file = tmp_path / "config.yml"
    config_file.write_text(
        yaml.safe_dump(
            {
                "gallery": {
                    "input_path": str(root),
                    "output_path": str(out),
                    "photo_sizes": [[40, 40]],
                    "watermark": {"enable": False},
                    "people": {"enable": True},
                    "overwrite": True,
                    "parallel_tasks": 2,
                }
            }
        )
    )
    # A real YamlConfig, not a Mock: with the forkserver start method the config is pickled to the workers
    yaml_config = YamlConfig(str(config_file))
    Config.init(yaml_config)
    return yaml_config


def test_one_pool_processes_every_album(tmp_path, mocker):
    root = tmp_path / "in"
    albums_dirs = {"a": ("a", 3), "a > sub": ("a/sub", 1), "b": ("b", 2), "c": ("c", 1)}
    (root / "empty").mkdir(parents=True)
    for folder, count in albums_dirs.values():
        (root / folder).mkdir(parents=True, exist_ok=True)
        for i in range(count):
            xmp = XMP.format(i=f"{folder}{i}").encode()
            Image.new("RGB", (60, 48), "red").save(root / folder / f"p{i}.jpg", xmp=xmp)
    out = tmp_path / "out"
    out.mkdir()
    yaml_config = write_config(tmp_path, root, out)
    pool = mocker.patch.object(generate, "Pool", wraps=generate.Pool)

    Albums.instance().process_path(str(root), str(out), "/ext", yaml_config)

    assert pool.call_count == 1
    albums = Albums.instance().albums
    assert sorted((album.name, len(album.photos)) for album in albums.values()) == sorted(
        (name, count) for name, (_, count) in albums_dirs.items()
    )
    # Each album got its own photos back, with their faces
    for album in albums.values():
        folder = albums_dirs[album.name][0]
        assert [photo.faces[0]["name"] for photo in album.photos] == [
            f"Person{folder}{i}" for i in range(len(album.photos))
        ]
    assert len(People.instance().people) == 7


def test_input_photo_is_opened_twice(tmp_path, mocker):
    out = tmp_path / "out"
    out.mkdir()
    photo = tmp_path / "img.jpg"
    Image.new("RGB", (60, 48), "red").save(photo)
    write_config(tmp_path, tmp_path, out)
    opened = mocker.spy(generate.Image, "open")

    Photo.process_photo("/ext", str(photo), "img.jpg", "img", str(out), [])

    # Once to read metadata and verify, once to decode (verify needs a fresh open afterwards)
    assert [call.args[0] for call in opened.call_args_list].count(str(photo)) == 2


def test_png_with_a_damaged_chunk_after_the_image_data_is_skipped_and_nothing_is_published(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    photo = tmp_path / "img.png"
    Image.new("RGB", (60, 48), "red").save(photo)
    data = photo.read_bytes()
    # A zTXt chunk with an unknown compression method (9), just before IEND
    body = b"Comment\x00\x09junk"
    chunk = struct.pack(">I", len(body)) + b"zTXt" + body + struct.pack(">I", zlib.crc32(b"zTXt" + body))
    photo.write_bytes(data[:-12] + chunk + data[-12:])
    write_config(tmp_path, tmp_path, out)

    with pytest.raises(PhotoProcessingFailure):
        Photo.process_photo("/ext", str(photo), "img.png", "img", str(out), [])

    assert os.listdir(out) == []
