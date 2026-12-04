"""
gallery.allow_download: False publishes no originals, and the watermark covers every published size.
"""

import json

from PIL import Image

from fussel.generator import generate
from fussel.generator.generate import SimpleEncoder
from tests.test_format_support import SIZE, init_config, process, reset_singletons, resized_files, save_image  # noqa: F401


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

    def test_original_from_an_earlier_run_is_deleted(self, tmp_path):
        source = save_image(tmp_path / "img.jpg")
        init_config(**{"gallery.allow_download": True})
        _, out = process(tmp_path, source)
        assert (out / "original_img.jpg").exists()

        init_config(**{"gallery.allow_download": False})
        process(tmp_path, source)

        assert not (out / "original_img.jpg").exists()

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
