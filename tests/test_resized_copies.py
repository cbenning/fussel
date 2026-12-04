"""
Resized copies keep the colour profile and display the right way up, and JPEG quality is configurable.
"""

import io
import os

import pytest
from PIL import Image, ImageCms, ImageOps

from fussel.generator.config import Config
from tests.test_format_support import (  # noqa: F401
    EXIF_FORMATS,
    SIZE,
    init_config,
    make_exif,
    process,
    reset_singletons,
    resized_files,
    save_image,
)

ORIENTATION = 274


def icc_profile():
    return ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


def resized(out):
    (name,) = resized_files(out)
    return out / name


def save_jpeg(path, orientation=None, icc=False):
    kwargs = {"exif": make_exif(orientation)}
    if icc:
        kwargs["icc_profile"] = icc_profile()
    Image.radial_gradient("L").convert("RGB").resize(SIZE).save(path, **kwargs)
    return str(path)


class TestIccProfile:
    @pytest.mark.parametrize("ext", EXIF_FORMATS)
    @pytest.mark.parametrize("transpose", [False, True])
    def test_resized_copy_keeps_the_icc_profile(self, tmp_path, ext, transpose):
        init_config(**{"gallery.exif_transpose": transpose})
        path = tmp_path / f"img{ext}"
        Image.new("RGB", SIZE, "red").save(path, icc_profile=icc_profile(), exif=make_exif(orientation=6))

        _, out = process(tmp_path, str(path))

        with Image.open(resized(out)) as copy:
            assert copy.info.get("icc_profile") == icc_profile()

    def test_watermarked_copy_keeps_the_icc_profile(self, tmp_path):
        watermark = tmp_path / "wm.png"
        Image.new("RGBA", (20, 20), (0, 255, 0, 255)).save(watermark)
        init_config(**{"gallery.watermark.enable": True, "gallery.watermark.path": str(watermark)})

        _, out = process(tmp_path, save_jpeg(tmp_path / "img.jpg", icc=True))

        with Image.open(resized(out)) as copy:
            assert copy.info.get("icc_profile") == icc_profile()


class TestOrientationWithoutTranspose:
    def test_jpeg_copy_keeps_only_the_orientation_tag(self, tmp_path):
        init_config(**{"gallery.exif_transpose": False})

        _, out = process(tmp_path, save_jpeg(tmp_path / "img.jpg", orientation=6))

        with Image.open(resized(out)) as copy:
            assert dict(copy.getexif()) == {ORIENTATION: 6}

    def test_jpeg_copy_without_orientation_has_no_exif(self, tmp_path):
        init_config(**{"gallery.exif_transpose": False})

        _, out = process(tmp_path, save_jpeg(tmp_path / "img.jpg"))

        with Image.open(resized(out)) as copy:
            assert dict(copy.getexif()) == {}

    @pytest.mark.parametrize("orientation", [5, 6, 7, 8])
    def test_size_is_reported_as_displayed(self, tmp_path, orientation):
        init_config(**{"gallery.exif_transpose": False, "gallery.photo_sizes": [[40, 40]]})

        photo, out = process(tmp_path, save_jpeg(tmp_path / "img.jpg", orientation=orientation))

        assert (photo.width, photo.height) == (SIZE[1], SIZE[0])
        with Image.open(resized(out)) as copy:
            displayed = ImageOps.exif_transpose(copy).size
        # The copy is 40 wide as displayed, matching its file name and its 40w srcset entry
        assert displayed == (40, 50)
        assert os.path.basename(photo.src).startswith("40x50_")

    def test_watermark_is_drawn_upright(self, tmp_path):
        watermark = tmp_path / "wm.png"
        Image.new("RGBA", (20, 20), (0, 255, 0, 255)).save(watermark)
        init_config(
            **{
                "gallery.exif_transpose": False,
                "gallery.watermark.enable": True,
                "gallery.watermark.path": str(watermark),
                "gallery.watermark.size_ratio": 0.5,
            }
        )

        photo, out = process(tmp_path, save_jpeg(tmp_path / "img.jpg", orientation=6))

        with Image.open(resized(out)) as copy:
            displayed = ImageOps.exif_transpose(copy).convert("RGB")
        assert displayed.size[0] < displayed.size[1]
        r, g, _ = displayed.getpixel((displayed.width - 1, displayed.height - 1))
        assert g > r

    def test_png_copy_is_not_reported_rotated(self, tmp_path):
        """Only JPEG copies keep the orientation tag, so other formats display as stored."""
        init_config(**{"gallery.exif_transpose": False})

        photo, _ = process(tmp_path, save_image(tmp_path / "img.png", exif=make_exif(orientation=6)))

        assert (photo.width, photo.height) == SIZE


class TestJpegQuality:
    def test_default_matches_pillow_default(self, tmp_path):
        init_config()
        source = save_jpeg(tmp_path / "img.jpg")

        _, out = process(tmp_path, source)

        reference = io.BytesIO()
        with Image.open(source) as im:
            im.thumbnail((50, 50))
            im.save(reference, format="JPEG")
        assert resized(out).read_bytes() == reference.getvalue()

    def test_quality_is_configurable(self, tmp_path):
        init_config(**{"gallery.jpeg_quality": 95})

        _, out = process(tmp_path, save_jpeg(tmp_path / "img.jpg"))

        reference = io.BytesIO()
        Image.new("RGB", SIZE).save(reference, format="JPEG", quality=95)
        with Image.open(resized(out)) as copy, Image.open(reference) as ref:
            assert copy.quantization == ref.quantization

    def test_config_default_is_75(self):
        init_config()

        assert Config.instance().jpeg_quality == 75
