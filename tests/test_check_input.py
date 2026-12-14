"""
Tests for fussel/check_input.py, which docker/start.sh runs before generating as a user other than root.
"""

import os
from pathlib import Path

import pytest
import yaml

from fussel.check_input import main

DOCKER_DIR = Path(__file__).parent.parent / "docker"

pytestmark = pytest.mark.skipif(
    not hasattr(os, "geteuid") or os.geteuid() == 0, reason="needs a user that file permissions apply to"
)


@pytest.fixture
def gallery(tmp_path):
    """An input folder with one album, and a function that writes a config for it and runs the check."""
    photos = tmp_path / "input"
    (photos / "Trip" / "Day 1").mkdir(parents=True)
    for name in ("Trip/one.jpg", "Trip/two.jpg", "Trip/Day 1/three.jpg"):
        (photos / name).write_bytes(b"photo")
    changed = []

    def lock(path, mode=0):
        changed.append(path)
        os.chmod(path, mode)

    def check(recursive=True, watermark=None):
        config = {
            "gallery": {
                "input_path": str(photos),
                "output_path": str(tmp_path / "output"),
                "albums": {"recursive": recursive},
                "watermark": {"enable": watermark is not None, "path": str(watermark)},
            }
        }
        config_path = tmp_path / "config.yml"
        config_path.write_text(yaml.dump(config))
        main(["--config", str(config_path)])

    yield photos, lock, check

    for path in reversed(changed):
        os.chmod(path, 0o755)


def failure(check, capsys, **kwargs):
    """Run the check expecting it to fail, and return what it printed to stderr."""
    with pytest.raises(SystemExit) as exit_info:
        check(**kwargs)
    assert exit_info.value.code == 1
    return capsys.readouterr().err


def test_readable_input_passes_silently(gallery, capsys):
    _, _, check = gallery

    check()

    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("name", ["Trip/two.jpg", "Trip/Day 1/three.jpg", "Trip/Day 1", "Trip", "."])
def test_unreadable_photos_and_folders_fail_the_run(gallery, capsys, name):
    photos, lock, check = gallery
    lock(photos / name)

    error = failure(check, capsys)

    assert f"uid {os.geteuid()}" in error
    assert str(os.path.normpath(photos / name)) in error
    assert "PGID" in error


def test_a_folder_that_can_be_listed_but_not_entered_fails_the_run(gallery, capsys):
    photos, lock, check = gallery
    lock(photos / "Trip", 0o600)

    assert str(photos / "Trip") in failure(check, capsys)


def test_only_a_few_examples_are_named(gallery, capsys):
    photos, lock, check = gallery
    for number in range(20):
        path = photos / "Trip" / f"locked-{number:02}.jpg"
        path.write_bytes(b"photo")
        lock(path)

    error = failure(check, capsys)

    assert "Unreadable files or folders: 20," in error
    assert error.count("locked-") == 5


def test_files_the_generator_ignores_may_be_unreadable(gallery, capsys):
    photos, lock, check = gallery
    (photos / ".hidden").mkdir()
    for name in ("loose.jpg", "Trip/.dot.jpg", "Trip/notes.txt"):
        (photos / name).write_bytes(b"x")
        lock(photos / name)
    lock(photos / ".hidden")

    check()

    assert capsys.readouterr().err == ""


def test_sub_albums_are_not_checked_when_recursion_is_off(gallery, capsys):
    photos, lock, check = gallery
    lock(photos / "Trip" / "Day 1")

    check(recursive=False)

    assert capsys.readouterr().err == ""


def test_unreadable_watermark_fails_the_run(gallery, capsys, tmp_path):
    _, lock, check = gallery
    watermark = tmp_path / "mark.png"
    watermark.write_bytes(b"png")
    lock(watermark)

    assert str(watermark) in failure(check, capsys, watermark=watermark)


def test_symlink_cycles_and_broken_links_are_left_to_the_generator(gallery, capsys):
    photos, _, check = gallery
    (photos / "Trip" / "again").symlink_to(photos)
    (photos / "Trip" / "gone.jpg").symlink_to(photos / "missing.jpg")

    check()

    assert capsys.readouterr().err == ""


def test_image_installs_the_setpriv_that_start_sh_needs():
    # BusyBox has a setpriv too, without --reuid, so the real one must be installed in the final stage
    start = (DOCKER_DIR / "start.sh").read_text()
    final_stage = (DOCKER_DIR / "Dockerfile").read_text().split("\nFROM ")[-1]

    assert "setpriv --reuid" in start
    assert "setpriv" in final_stage
    assert "python -m fussel.check_input" in start
