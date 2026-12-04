"""
Regression test for face data being lost in large albums (#198).

Face jobs used to travel from the worker processes through a multiprocessing.Queue that was
only read after the pool was terminated. The pipe behind it holds about 64 KB (roughly 110
items), so everything beyond that was silently dropped.
"""

import os

import pytest
import yaml
from PIL import Image

from fussel.fussel import YamlConfig
from fussel.generator.config import Config
from fussel.generator.generate import Albums, People

PHOTO_COUNT = 200  # well beyond what fits in the queue's pipe buffer

XMP = (
    '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF>'
    '<rdf:Description mwg-rs:type="Face" mwg-rs:name="Person{i}">'
    '<mwg-rs:Area stArea:x="0.5" stArea:y="0.5" stArea:w="0.2" stArea:h="0.3"/>'
    "</rdf:Description></rdf:RDF></x:xmpmeta>"
)


@pytest.fixture(autouse=True)
def reset_singletons():
    for cls in (People, Albums):
        cls._instance = None
    yield
    for cls in (People, Albums):
        cls._instance = None
    Config._instance = None


def test_faces_in_a_large_album_are_not_lost(tmp_path):
    root = tmp_path / "in"
    album = root / "album"
    album.mkdir(parents=True)
    for i in range(PHOTO_COUNT):
        Image.new("RGB", (60, 48), "red").save(album / f"p{i:04d}.jpg", xmp=XMP.format(i=i).encode())

    # A real YamlConfig, not a Mock: with the forkserver start method (the default on Python 3.14)
    # the config is pickled to the worker processes.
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
                    "people": {"enable": True},
                    "overwrite": True,
                    "parallel_tasks": 4,
                }
            }
        )
    )
    yaml_config = YamlConfig(str(config_file))
    Config.init(yaml_config)

    Albums.instance().process_path(str(root), str(out), "/ext", yaml_config)

    people = People.instance().people
    assert len(people) == PHOTO_COUNT
    assert len(os.listdir(out / "album")) > PHOTO_COUNT


def test_face_detection_error_skips_only_that_photo(tmp_path, monkeypatch, capsys):
    root = tmp_path / "in"
    album = root / "album"
    album.mkdir(parents=True)
    for i in range(3):
        Image.new("RGB", (60, 48), "red").save(album / f"p{i}.jpg", xmp=XMP.format(i=i).encode())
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
                    "parallel_tasks": 1,
                }
            }
        )
    )
    yaml_config = YamlConfig(str(config_file))
    Config.init(yaml_config)

    original = People.detect_faces

    def flaky_detect_faces(self, photo, original_src, *args):
        if original_src.endswith("p1.jpg"):
            raise OSError("broken metadata")
        return original(self, photo, original_src, *args)

    monkeypatch.setattr(People, "detect_faces", flaky_detect_faces)

    Albums.instance().process_path(str(root), str(out), "/ext", yaml_config)

    album_obj = Albums.instance().albums["album"]
    assert [p.name for p in album_obj.photos] == ["p0.jpg", "p1.jpg", "p2.jpg"]
    assert sorted(People.instance().people) == ["Person0", "Person2"]
    assert "Face detection failed" in capsys.readouterr().out
