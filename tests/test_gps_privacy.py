"""
GPS location stays out of the published gallery unless gallery.exif.gps is set.
"""

import shutil

import pytest
from PIL import Image, ImageChops, ImageCms
from PIL.PngImagePlugin import PngInfo

from fussel.generator.generate import PhotoProcessingFailure
from tests.test_format_support import EXIF_FORMATS, SIZE, init_config, process, reset_singletons  # noqa: F401

GPS_IFD = 0x8825
GPS_XMP = (
    b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF>'
    b'<rdf:Description xmlns:exif="http://ns.adobe.com/exif/1.0/" exif:GPSLatitude="37,30.0N"'
    b' exif:GPSLongitude="122,15.0W" exif:ExposureTime="1/100">'
    b"<exif:GPSAltitude>10/1</exif:GPSAltitude>"
    b"</rdf:Description></rdf:RDF></x:xmpmeta>"
)


def icc_profile():
    return ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()


def save_gps_image(path, xmp=None, gps=True):
    exif = Image.Exif()
    exif[271] = "TestMake"
    if gps:
        ifd = exif.get_ifd(GPS_IFD)
        ifd[1], ifd[2] = "N", (37.0, 30.0, 0.0)
        ifd[3], ifd[4] = "W", (122.0, 15.0, 0.0)
    im = Image.radial_gradient("L").convert("RGB").resize(SIZE)
    kwargs = {"exif": exif, "icc_profile": icc_profile()}
    if xmp is not None:
        if str(path).endswith(".png"):
            info = PngInfo()
            info.add_itxt("XML:com.adobe.xmp", xmp.decode("utf-8"))
            kwargs["pnginfo"] = info
        else:
            kwargs["xmp"] = xmp
    im.save(path, **kwargs)
    return str(path)


def read_xmp(im):
    xmp = im.info.get("xmp") or im.info.get("XML:com.adobe.xmp") or b""
    return xmp.encode("utf-8") if isinstance(xmp, str) else xmp


@pytest.mark.parametrize("ext", EXIF_FORMATS)
def test_gps_is_left_out_of_the_json_by_default(tmp_path, ext):
    init_config()

    photo, _ = process(tmp_path, save_gps_image(tmp_path / f"img{ext}"))

    assert photo.exif["camera"] == {"make": "TestMake"}
    assert "gps" not in photo.exif


@pytest.mark.parametrize("ext", EXIF_FORMATS)
def test_original_copy_has_no_gps_by_default(tmp_path, ext):
    init_config()
    source = save_gps_image(tmp_path / f"img{ext}")

    _, out = process(tmp_path, source)

    with Image.open(out / f"original_img{ext}") as copy, Image.open(source) as original:
        assert dict(copy.getexif().get_ifd(GPS_IFD)) == {}
        assert copy.getexif()[271] == "TestMake"
        assert copy.info.get("icc_profile") == original.info["icc_profile"]
        assert copy.size == original.size
        diff = ImageChops.difference(copy.convert("RGB"), original.convert("RGB"))
        # JPEG is re-encoded with its own quantization tables, the other formats are not re-encoded at all
        assert max(high for _, high in diff.getextrema()) <= (2 if ext == ".jpg" else 0)


@pytest.mark.parametrize("ext", [e for e in EXIF_FORMATS if e != ".jpg"])
def test_non_jpeg_original_is_patched_without_re_encoding(tmp_path, ext):
    init_config()
    source = save_gps_image(tmp_path / f"img{ext}")

    _, out = process(tmp_path, source)

    copy = (out / f"original_img{ext}").read_bytes()
    original = (tmp_path / f"img{ext}").read_bytes()
    assert len(copy) == len(original)
    assert copy != original


@pytest.mark.parametrize("ext", EXIF_FORMATS)
def test_gps_in_xmp_is_removed_from_the_original_copy(tmp_path, ext):
    init_config()
    source = save_gps_image(tmp_path / f"img{ext}", xmp=GPS_XMP)

    _, out = process(tmp_path, source)

    with Image.open(out / f"original_img{ext}") as copy:
        xmp = read_xmp(copy)
    assert b"37,30.0N" not in xmp and b"122,15.0W" not in xmp and b"10/1" not in xmp
    assert b'exif:ExposureTime="1/100"' in xmp


def test_mpo_original_has_no_gps(tmp_path):
    init_config()
    first = save_gps_image(tmp_path / "first.jpg")
    path = tmp_path / "img.jpg"
    with Image.open(first) as im:
        im.save(path, format="MPO", save_all=True, append_images=[im.copy()], exif=im.getexif())

    _, out = process(tmp_path, str(path))

    with Image.open(out / "original_img.jpg") as copy:
        assert dict(copy.getexif().get_ifd(GPS_IFD)) == {}


@pytest.mark.parametrize("ext", EXIF_FORMATS)
def test_gps_is_published_when_enabled(tmp_path, ext):
    init_config(**{"gallery.exif.gps": True})
    source = save_gps_image(tmp_path / f"img{ext}", xmp=GPS_XMP)

    photo, out = process(tmp_path, source)

    assert photo.exif["gps"]["latitude"] == "37.500000° N"
    assert (out / f"original_img{ext}").read_bytes() == (tmp_path / f"img{ext}").read_bytes()


@pytest.mark.parametrize("ext", EXIF_FORMATS)
def test_photo_without_gps_is_copied_byte_for_byte(tmp_path, ext):
    init_config()
    source = save_gps_image(tmp_path / f"img{ext}", gps=False)

    _, out = process(tmp_path, source)

    assert (out / f"original_img{ext}").read_bytes() == (tmp_path / f"img{ext}").read_bytes()


def test_copy_with_gps_from_an_earlier_run_is_replaced(tmp_path):
    init_config(**{"gallery.overwrite": False})
    source = save_gps_image(tmp_path / "img.jpg")
    out = tmp_path / "out"
    out.mkdir()
    shutil.copyfile(source, out / "original_img.jpg")

    process(tmp_path, source)

    with Image.open(out / "original_img.jpg") as copy:
        assert dict(copy.getexif().get_ifd(GPS_IFD)) == {}


def test_photo_is_skipped_when_gps_cannot_be_removed_safely(tmp_path):
    """Compressed PNG text cannot be patched in place, so the photo is skipped rather than published."""
    init_config()
    path = tmp_path / "img.png"
    info = PngInfo()
    info.add_itxt("XML:com.adobe.xmp", GPS_XMP.decode("utf-8"), zip=True)
    Image.new("RGB", SIZE, "red").save(path, pnginfo=info)

    with pytest.raises(PhotoProcessingFailure, match="cannot remove the GPS location"):
        process(tmp_path, str(path))

    assert not (tmp_path / "out" / "original_img.png").exists()
