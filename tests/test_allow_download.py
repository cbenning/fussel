"""
gallery.allow_download: False publishes no originals, and the watermark covers every published size.
"""

import json
import shutil

import pytest
import yaml
from PIL import Image

from fussel.fussel import YamlConfig
from fussel.generator import generate
from fussel.generator.generate import SimpleEncoder
from tests.test_format_support import SIZE, init_config, process, resized_files, save_image


def as_json(photo):
    return json.loads(json.dumps(photo, cls=SimpleEncoder))


def is_watermarked(path):
    with Image.open(path) as im:
        r, g, _ = im.convert("RGB").getpixel((im.width - 1, im.height - 1))
    return g > r


def watermark_config(tmp_path, **overrides):
    watermark = tmp_path / "wm.png"
    Image.new("RGBA", (20, 20), (0, 255, 0, 255)).save(watermark)
    init_config(
        **{
            "gallery.photo_sizes": [[50, 50], [100, 100]],
            "gallery.watermark.enable": True,
            "gallery.watermark.path": str(watermark),
            "gallery.watermark.size_ratio": 0.5,
            **overrides,
        }
    )


class TestAllowDownload:
    def test_no_original_is_copied_when_downloads_are_off(self, tmp_path):
        init_config(**{"gallery.allow_download": False})

        photo, out = process(tmp_path, save_image(tmp_path / "img.jpg"))

        assert not (out / "original_img.jpg").exists()
        assert "originalSrc" not in as_json(photo)
        assert len(resized_files(out)) == 1
        assert (photo.width, photo.height) == SIZE

    def test_original_is_published_when_downloads_are_on(self, tmp_path):
        init_config(**{"gallery.allow_download": True})

        photo, out = process(tmp_path, save_image(tmp_path / "img.jpg"))

        assert (out / "original_img.jpg").exists()
        assert as_json(photo)["originalSrc"] == "/ext/original_img.jpg"


class TestWatermarkEverySize:
    def test_every_size_is_watermarked(self, tmp_path):
        watermark_config(tmp_path)

        _, out = process(tmp_path, save_image(tmp_path / "img.jpg"))

        files = sorted(resized_files(out))
        assert files == ["100x80_img.jpg", "50x40_img.jpg"]
        assert all(is_watermarked(out / f) for f in files)

    def test_original_is_not_watermarked(self, tmp_path):
        watermark_config(tmp_path)

        _, out = process(tmp_path, save_image(tmp_path / "img.jpg"))

        assert not is_watermarked(out / "original_img.jpg")

    def test_rerun_without_overwrite_does_not_watermark_any_size_again(self, tmp_path, mocker):
        watermark_config(tmp_path, **{"gallery.overwrite": False})
        photo = save_image(tmp_path / "img.jpg")
        spy = mocker.spy(generate, "apply_watermark")

        process(tmp_path, photo)
        process(tmp_path, photo)

        assert sorted(call.args[0].rsplit("/", 1)[1] for call in spy.call_args_list) == [
            "100x80_img.jpg",
            "50x40_img.jpg",
        ]


def build(tmp_path, gps=False, **gallery):
    """Run a real generate() over <tmp_path>/in into <tmp_path>/out, as a new fussel process would."""
    for cls in (generate.Config, generate.Albums, generate.People, generate.Photos, generate.Site):
        cls._instance = None
    config = tmp_path / "config.yml"
    settings = {
        "input_path": str(tmp_path / "in"),
        "output_path": str(tmp_path / "out"),
        "parallel_tasks": 1,
        "people": {"enable": False},
        "watermark": {"enable": False},
        "exif": {"gps": gps},
        **gallery,
    }
    config.write_text(yaml.safe_dump({"gallery": settings}))
    generate.SiteGenerator(YamlConfig(str(config))).generate()
    return tmp_path / "out" / "static" / "_gallery" / "albums"


class TestOriginalsFromEarlierRuns:
    @pytest.mark.parametrize("gps", [False, True])
    def test_switching_downloads_off_removes_every_old_original(self, tmp_path, gps):
        (tmp_path / "in" / "alb").mkdir(parents=True)
        (tmp_path / "in" / "gone").mkdir()
        for path in ("alb/keep.jpg", "alb/removed.jpg", "alb/broken.jpg", "gone/x.jpg"):
            save_image(tmp_path / "in" / path)
        albums = build(tmp_path, gps=gps, allow_download=True)
        assert len(list(albums.rglob("original_*"))) == 4

        # Later: one photo and one album are deleted, one photo becomes unreadable, and downloads are turned off
        (tmp_path / "in" / "alb" / "removed.jpg").unlink()
        shutil.rmtree(tmp_path / "in" / "gone")
        (tmp_path / "in" / "alb" / "broken.jpg").write_bytes(b"not an image")
        albums = build(tmp_path, gps=gps, allow_download=False)

        assert list(albums.rglob("original_*")) == []
        assert list((albums / "alb").glob("*keep-jpg.jpg"))


class TestWatermarkFailure:
    def test_a_copy_that_cannot_be_watermarked_is_not_left_for_the_next_run(self, tmp_path, monkeypatch):
        (tmp_path / "in" / "alb").mkdir(parents=True)
        save_image(tmp_path / "in" / "alb" / "img.jpg")
        unreadable = tmp_path / "wm.svg"
        unreadable.write_text("<svg xmlns='http://www.w3.org/2000/svg'/>")
        watermark = {"enable": True, "path": str(unreadable), "size_ratio": 0.5}

        # generate() refuses an unreadable watermark before any photo (TestWatermarkValidation). Skip that
        # check, to reach the failure inside the worker that applies it to a resized copy
        with monkeypatch.context() as skip_check:
            skip_check.setattr(generate, "_check_watermark", lambda path: None)
            albums = build(tmp_path, watermark=watermark)
        assert [p.name for p in (albums / "alb").iterdir() if not p.name.startswith("original_")] == []

        # Fixing the watermark path watermarks every size on the next run, without overwrite
        Image.new("RGBA", (20, 20), (0, 255, 0, 255)).save(tmp_path / "wm.png")
        albums = build(tmp_path, watermark={**watermark, "path": str(tmp_path / "wm.png")})
        resized = [p for p in (albums / "alb").iterdir() if not p.name.startswith("original_")]
        assert resized and all(is_watermarked(p) for p in resized)
