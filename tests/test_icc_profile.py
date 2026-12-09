"""
Resized copies keep the colour profile of the photo.

Without it, a Display P3 or Adobe RGB photo is shown with the wrong colours.
"""

import pytest
from PIL import Image, ImageCms

from fussel.generator.util import apply_watermark
from tests.test_format_support import (
    ALL_FORMATS,
    SIZE,
    init_config,
    process,
    reset_singletons,  # noqa: F401
    resized_files,
)

PROFILE = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


def save_with_profile(path, mode="RGB"):
    Image.radial_gradient("L").convert(mode).resize(SIZE).save(path, icc_profile=PROFILE)
    return str(path)


@pytest.mark.parametrize("transpose", [False, True])
@pytest.mark.parametrize("ext", [f for f in ALL_FORMATS if f != ".gif"])
def test_resized_copy_keeps_the_profile(tmp_path, ext, transpose):
    init_config(**{"gallery.exif_transpose": transpose})
    _, out = process(tmp_path, save_with_profile(tmp_path / f"img{ext}"))

    with Image.open(out / resized_files(out)[0]) as resized:
        assert resized.info.get("icc_profile") == PROFILE


@pytest.mark.parametrize("ext", [".jpg", ".png"])
def test_watermarked_copy_keeps_the_profile(tmp_path, ext):
    path = save_with_profile(tmp_path / f"img{ext}")

    apply_watermark(path, Image.new("RGBA", (10, 10), "white"), 0.2)

    with Image.open(path) as marked:
        assert marked.info.get("icc_profile") == PROFILE


def test_watermarked_palette_png_keeps_the_profile(tmp_path):
    path = tmp_path / "img.png"
    Image.radial_gradient("L").convert("P").resize(SIZE).save(path, icc_profile=PROFILE)

    apply_watermark(str(path), Image.new("RGBA", (10, 10), "white"), 0.2)

    with Image.open(path) as marked:
        assert marked.info.get("icc_profile") == PROFILE


def test_cmyk_profile_is_dropped_by_the_watermark(tmp_path):
    """The watermarked copy is RGB, so a CMYK profile would describe the wrong colours."""
    path = tmp_path / "img.jpg"
    Image.new("CMYK", SIZE, (0, 0, 0, 0)).save(path, icc_profile=PROFILE)

    apply_watermark(str(path), Image.new("RGBA", (10, 10), "white"), 0.2)

    with Image.open(path) as marked:
        assert marked.mode == "RGB"
        assert "icc_profile" not in marked.info
