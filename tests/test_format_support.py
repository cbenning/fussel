"""
Per-format tests backing the support matrix in README.md ("Feature support by format").
"""

import os
from datetime import datetime
from unittest.mock import Mock

import pytest
from PIL import Image, features
from PIL.ExifTags import IFD, Base
from PIL.PngImagePlugin import PngInfo

from fussel.generator import photo as photo_module
from fussel.generator.config import Config
from fussel.generator.metadata import parse_xmp_soup
from fussel.generator.people import People
from fussel.generator.photo import Photo

HAS_AVIF = features.check("avif")
HAS_WEBP = features.check("webp")
WEBP = pytest.param(".webp", marks=pytest.mark.skipif(not HAS_WEBP, reason="Pillow built without WebP"))

ALL_FORMATS = [
    ".jpg",
    ".png",
    ".gif",
    pytest.param(".avif", marks=pytest.mark.skipif(not HAS_AVIF, reason="Pillow built without AVIF")),
    WEBP,
]
EXIF_FORMATS = [
    ".jpg",
    ".png",
    pytest.param(".avif", marks=pytest.mark.skipif(not HAS_AVIF, reason="Pillow built without AVIF")),
    WEBP,
]
XMP_FORMATS = EXIF_FORMATS  # formats that can embed XMP

SIZE = (100, 80)
EXIF_DATE = "2020:01:02 03:04:05"
EXIF_DATE_ISO = "2020-01-02T03:04:05"


def init_config(**overrides):
    values = {
        "gallery.input_path": "/unused",
        "gallery.photo_sizes": [[50, 50]],
        "gallery.watermark.enable": False,
        "gallery.people.enable": True,
        "gallery.overwrite": False,
    }
    values.update(overrides)
    yaml_config = Mock()
    yaml_config.getKey = Mock(side_effect=lambda key, default=None: values.get(key, default))
    Config.init(yaml_config)


def make_exif(orientation=None):
    exif = Image.Exif()
    exif[271] = "TestMake"
    exif[306] = EXIF_DATE
    if orientation is not None:
        exif[274] = orientation
    return exif


def make_camera_exif():
    """EXIF laid out as cameras write it: shot settings live in the Exif sub-IFD."""
    exif = Image.Exif()
    exif[271] = "TestMake"
    sub = exif.get_ifd(0x8769)
    sub[36867] = EXIF_DATE
    sub[33434] = 0.01
    sub[33437] = 2.8
    sub[34855] = 400
    sub[37386] = 50.0
    sub[41987] = 0
    sub[40961] = 1
    return exif


def save_image(path, exif=None):
    kwargs = {"exif": exif} if exif is not None else {}
    Image.new("RGB", SIZE, "red").save(path, **kwargs)
    return str(path)


def process(tmp_path, photo_path):
    out = tmp_path / "out"
    out.mkdir(exist_ok=True)
    photo = Photo.process_photo("/ext", photo_path, os.path.basename(photo_path), "img", str(out), Mock())
    return photo, out


def resized_files(out):
    return [f for f in os.listdir(out) if not f.startswith("original_")]


class TestResizeAndDownload:
    @pytest.mark.parametrize("ext", ALL_FORMATS)
    def test_processes_and_keeps_original(self, tmp_path, ext):
        init_config()
        photo, out = process(tmp_path, save_image(tmp_path / f"img{ext}"))

        assert (photo.width, photo.height) == SIZE
        assert (out / f"original_img{ext}").exists()
        assert len(resized_files(out)) == 1
        assert photo.originalSrc.endswith(f"original_img{ext}")

    def test_gif_resized_copy_is_first_frame_only(self, tmp_path):
        init_config()
        frames = [Image.new("RGB", SIZE, c) for c in ("red", "blue")]
        path = tmp_path / "anim.gif"
        frames[0].save(path, save_all=True, append_images=frames[1:])

        _, out = process(tmp_path, str(path))

        with Image.open(out / "original_img.gif") as original:
            assert original.n_frames == 2
        with Image.open(out / resized_files(out)[0]) as resized:
            assert getattr(resized, "n_frames", 1) == 1

    @pytest.mark.skipif(not HAS_WEBP, reason="Pillow built without WebP")
    def test_animated_webp_resized_copy_is_first_frame_only(self, tmp_path):
        init_config()
        frames = [Image.new("RGB", SIZE, c) for c in ("red", "blue")]
        path = tmp_path / "anim.webp"
        frames[0].save(path, save_all=True, append_images=frames[1:])

        _, out = process(tmp_path, str(path))

        with Image.open(out / "original_img.webp") as original:
            assert original.n_frames == 2
        with Image.open(out / resized_files(out)[0]) as resized:
            assert getattr(resized, "n_frames", 1) == 1

    def test_extension_format_mismatch_is_skipped(self, tmp_path):
        init_config()
        path = tmp_path / "fake.jpg"
        Image.new("RGB", SIZE, "red").save(path, format="PNG")

        with pytest.raises(Exception, match="rename it to match"):
            process(tmp_path, str(path))


def save_with_xmp(path, xmp):
    """Save a small image with raw XMP embedded in the format's native slot."""
    im = Image.new("RGB", SIZE, "red")
    if str(path).endswith(".png"):
        info = PngInfo()
        info.add_itxt("XML:com.adobe.xmp", xmp.decode("utf-8"))
        im.save(path, pnginfo=info)
    else:
        im.save(path, xmp=xmp)
    return str(path)


FACE_XMP = (
    b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF>'
    b'<rdf:Description mwg-rs:type="Face" mwg-rs:name="Jane">'
    b'<mwg-rs:Area stArea:x="0.5" stArea:y="0.5" stArea:w="0.2" stArea:h="0.3"/>'
    b"</rdf:Description></rdf:RDF></x:xmpmeta>"
)
# Element-style MWG regions, as written by exiftool (rdf:parseType="Resource")
FACE_XMP_ELEMENTS = (
    b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF><rdf:Description>'
    b'<mwg-rs:Regions rdf:parseType="Resource"><mwg-rs:RegionList><rdf:Bag>'
    b'<rdf:li rdf:parseType="Resource">'
    b"<mwg-rs:Name>Jane</mwg-rs:Name><mwg-rs:Type>Face</mwg-rs:Type>"
    b'<mwg-rs:Area stArea:x="0.5" stArea:y="0.5" stArea:w="0.2" stArea:h="0.3" stArea:unit="normalized"/>'
    b'</rdf:li><rdf:li rdf:parseType="Resource">'
    b"<mwg-rs:Name>Bob</mwg-rs:Name><mwg-rs:Type>Face</mwg-rs:Type>"
    b'<mwg-rs:Area stArea:x="0.1" stArea:y="0.2" stArea:w="0.1" stArea:h="0.1" stArea:unit="normalized"/>'
    b"</rdf:li></rdf:Bag></mwg-rs:RegionList></mwg-rs:Regions></rdf:Description></rdf:RDF></x:xmpmeta>"
)
DATE_XMP = (
    b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF>'
    b'<rdf:Description xmlns:xmp="http://ns.adobe.com/xap/1.0/" xmp:CreateDate="2020-01-02T03:04:05"/>'
    b"</rdf:RDF></x:xmpmeta>"
)


def assert_metadata_warning(capsys, filename, detail):
    # Rich may wrap a long temporary path in the middle of the filename.
    out = capsys.readouterr().out.replace("\n", "")
    assert filename in out
    assert detail in out


class TestFaceTags:
    def test_unexpected_face_error_is_reported_and_next_packet_is_read(self, tmp_path, mocker, capsys):
        path = save_image(tmp_path / "faces.jpg")
        mocker.patch("fussel.generator.people.iter_xmp_packets", return_value=["bad", FACE_XMP.decode()])
        mocker.patch(
            "fussel.generator.people.parse_xmp_soup",
            side_effect=[RuntimeError("parser failed"), parse_xmp_soup(FACE_XMP)],
        )

        assert [face.name for face in People.instance().extract_faces(path)] == ["Jane"]
        assert_metadata_warning(capsys, "faces.jpg", "RuntimeError")

    @pytest.mark.parametrize("ext", XMP_FORMATS)
    def test_face_tags_are_read_from_xmp(self, tmp_path, ext):
        path = save_with_xmp(tmp_path / f"face{ext}", FACE_XMP)

        faces = People.instance().extract_faces(path)

        assert [f.name for f in faces] == ["Jane"]

    @pytest.mark.parametrize("ext", XMP_FORMATS)
    def test_element_style_mwg_regions_are_read(self, tmp_path, ext):
        path = save_with_xmp(tmp_path / f"face{ext}", FACE_XMP_ELEMENTS)

        faces = People.instance().extract_faces(path)

        assert [(f.name, f.geometry.x) for f in faces] == [("Jane", "0.5"), ("Bob", "0.1")]

    def test_non_face_element_region_is_ignored(self, tmp_path):
        xmp = FACE_XMP_ELEMENTS.replace(b"<mwg-rs:Type>Face</mwg-rs:Type>", b"<mwg-rs:Type>Pet</mwg-rs:Type>")
        path = save_with_xmp(tmp_path / "pet.jpg", xmp)

        assert People.instance().extract_faces(path) == []

    @pytest.mark.parametrize(
        "area",
        [
            'stArea:x="abc" stArea:y="0.5" stArea:w="0.2" stArea:h="0.3"',
            'stArea:x="0.5" stArea:y="0.5" stArea:w="-0.2" stArea:h="0.3"',
            'stArea:x="0.5" stArea:y="0.5" stArea:w="0" stArea:h="0.3"',
            'stArea:x="1.5" stArea:y="0.5" stArea:w="0.2" stArea:h="0.3"',
            'stArea:x="nan" stArea:y="0.5" stArea:w="0.2" stArea:h="0.3"',
            'stArea:x="0.5" stArea:y="0.5" stArea:w="inf" stArea:h="0.3"',
            'stArea:x="0.5" stArea:y="0.5" stArea:w="0.2" stArea:h="2"',
        ],
    )
    def test_face_with_invalid_geometry_is_dropped(self, tmp_path, area):
        xmp = (
            '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF>'
            f'<rdf:Description mwg-rs:type="Face" mwg-rs:name="Bad"><mwg-rs:Area {area}/></rdf:Description>'
            '<rdf:Description mwg-rs:type="Face" mwg-rs:name="Jane">'
            '<mwg-rs:Area stArea:x="0.5" stArea:y="0.5" stArea:w="0.2" stArea:h="0.3"/></rdf:Description>'
            "</rdf:RDF></x:xmpmeta>"
        ).encode()
        path = save_with_xmp(tmp_path / "face.jpg", xmp)

        faces = People.instance().extract_faces(path)

        assert [f.name for f in faces] == ["Jane"]

    def test_dropped_face_is_reported_with_the_photo_and_values(self, tmp_path, capsys):
        xmp = (
            b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF>'
            b'<rdf:Description mwg-rs:type="Face" mwg-rs:name="Bad">'
            b'<mwg-rs:Area stArea:x="0.5" stArea:y="0.5" stArea:w="1.0001" stArea:h="0.3"/>'
            b"</rdf:Description></rdf:RDF></x:xmpmeta>"
        )
        path = save_with_xmp(tmp_path / "face.jpg", xmp)

        assert People.instance().extract_faces(path) == []

        out = capsys.readouterr().out
        assert "Ignoring face area" in out
        assert "Bad" in out
        assert "face.jpg" in out
        assert "1.0001" in out

    def test_names_that_look_like_markup_do_not_stop_detection(self, tmp_path, capsys):
        # rich reads "[/x]" in a message as a closing tag and raises if the text is not escaped
        init_config()
        xmp = FACE_XMP.replace(b'mwg-rs:name="Jane"', b'mwg-rs:name="Jane [/x]"')
        photo_path = save_with_xmp(tmp_path / "face.jpg", xmp)
        photo, out = process(tmp_path, photo_path)
        people = People.instance()

        # The resized image is missing, so this also covers the thumbnail warning
        faces = people.detect_faces(photo, photo_path, str(out / "missing.jpg"), str(out), "/ext")

        assert [f.name for f in faces] == ["Jane [/x]"]
        assert "Jane [/x]" in capsys.readouterr().out

    def test_face_thumbnail_that_cannot_be_made_does_not_stop_detection(self, tmp_path, capsys):
        init_config()
        photo_path = save_with_xmp(tmp_path / "face.jpg", FACE_XMP)
        photo, out = process(tmp_path, photo_path)
        people = People.instance()

        # The resized image to crop from is missing, as if it failed to write
        faces = people.detect_faces(photo, photo_path, str(out / "missing.jpg"), str(out), "/ext")

        assert [f.name for f in faces] == ["Jane"]
        assert [face["name"] for face in photo.faces] == ["Jane"]
        assert people.people["Jane"].src is None
        assert "Could not make a face thumbnail" in capsys.readouterr().out

    def test_gif_has_no_faces_and_no_error(self, tmp_path):
        init_config()
        photo, out = process(tmp_path, save_image(tmp_path / "img.gif"))
        people = People.instance()

        faces = people.detect_faces(photo, str(tmp_path / "img.gif"), str(out), str(out), "/ext")

        assert faces == []
        assert photo.faces == []
        assert people.people == {}


class TestExifAndDate:
    @pytest.mark.parametrize("ext", EXIF_FORMATS)
    def test_embedded_exif_is_read(self, tmp_path, ext):
        path = save_image(tmp_path / f"img{ext}", exif=make_exif())

        assert Photo._extract_date(path) == EXIF_DATE_ISO
        assert Photo._extract_exif(path)["camera"]["make"] == "TestMake"

    @pytest.mark.parametrize("ext", EXIF_FORMATS)
    def test_date_time_original_wins_over_other_exif_dates(self, tmp_path, ext):
        exif = Image.Exif()
        exif[306] = "2019:05:06 07:08:09"  # DateTime (file modified)
        sub = exif.get_ifd(0x8769)
        sub[36868] = "2018:01:01 00:00:00"  # DateTimeDigitized
        sub[36867] = EXIF_DATE  # DateTimeOriginal
        path = save_image(tmp_path / f"img{ext}", exif=exif)

        assert Photo._extract_date(path) == EXIF_DATE_ISO

    @pytest.mark.parametrize("ext", EXIF_FORMATS)
    def test_unparseable_exif_date_falls_through_to_next_tag(self, tmp_path, ext):
        exif = Image.Exif()
        exif[306] = EXIF_DATE
        exif.get_ifd(0x8769)[36867] = "0000:00:00 00:00:00"
        path = save_image(tmp_path / f"img{ext}", exif=exif)

        assert Photo._extract_date(path) == EXIF_DATE_ISO

    @pytest.mark.parametrize("ext", XMP_FORMATS)
    def test_xmp_date_is_used_without_exif(self, tmp_path, ext):
        path = save_with_xmp(tmp_path / f"img{ext}", DATE_XMP)

        assert Photo._extract_date(path) == EXIF_DATE_ISO

    def test_unreadable_exif_is_skipped_quietly(self, tmp_path, mocker, capsys):
        path = save_with_xmp(tmp_path / "date.jpg", DATE_XMP)
        with Image.open(path) as im:
            mocker.patch.object(im, "getexif", side_effect=OSError("broken EXIF"))
            assert Photo._extract_date(path, im) == EXIF_DATE_ISO
            assert Photo._extract_exif(path, im) == {}

        assert capsys.readouterr().out == ""

    def test_unexpected_exif_date_error_is_reported_and_xmp_is_used(self, tmp_path, mocker, capsys):
        path = save_with_xmp(tmp_path / "date.jpg", DATE_XMP)
        with Image.open(path) as im:
            mocker.patch.object(im, "getexif", side_effect=RuntimeError("bad [/tag]"))
            assert Photo._extract_date(path, im) == EXIF_DATE_ISO

        assert_metadata_warning(capsys, "date.jpg", "[/tag]")

    def test_unexpected_xmp_error_is_reported_and_mtime_is_used(self, tmp_path, mocker, capsys):
        path = save_with_xmp(tmp_path / "xmp.jpg", DATE_XMP)
        mocker.patch.object(photo_module, "parse_xmp", side_effect=RuntimeError("parser failed"))

        assert Photo._extract_date(path) == datetime.fromtimestamp(os.path.getmtime(path)).isoformat()
        assert_metadata_warning(capsys, "xmp.jpg", "RuntimeError")

    def test_unexpected_shot_error_is_reported_and_camera_info_is_kept(self, tmp_path, mocker, capsys):
        path = save_image(tmp_path / "[red]shot.jpg", exif=make_camera_exif())
        mocker.patch.object(photo_module, "shot_info", side_effect=AttributeError("unknown tag"))

        assert Photo._extract_exif(path)["camera"] == {"make": "TestMake"}
        assert_metadata_warning(capsys, "[red]shot.jpg", "AttributeError")

    @pytest.mark.parametrize("ext", EXIF_FORMATS)
    def test_shot_settings_are_read_from_exif_sub_ifd(self, tmp_path, ext):
        path = save_image(tmp_path / f"img{ext}", exif=make_camera_exif())

        info = Photo._extract_exif(path)

        assert info["shot"] == {
            "exposure": "1/100s",
            "aperture": "f/2.8",
            "iso": "400",
            "focal_length": "50mm",
            "white_balance": "Auto",
        }
        assert info["image"] == {"color_space": "sRGB"}
        assert Photo._extract_date(path) == EXIF_DATE_ISO

    @pytest.mark.parametrize(
        "seconds, expected",
        [
            (1 / 8000, "1/8000s"),
            (1 / 60, "1/60s"),
            (0.0166, "1/60s"),  # a camera that writes the fraction as a rounded decimal
            (1 / 3, "1/3s"),
            (0.5, "1/2s"),
            (0.8, "0.8s"),
            (0.6, "0.6s"),
            (0.4, "0.4s"),
            (0.3, "0.3s"),
            (0.99, "1.0s"),
            (1, "1.0s"),
            (30, "30.0s"),
        ],
    )
    def test_exposure_time_reads_as_a_fraction_only_when_it_is_one(self, tmp_path, seconds, expected):
        exif = Image.Exif()
        exif.get_ifd(0x8769)[33434] = seconds
        path = save_image(tmp_path / "img.jpg", exif=exif)

        assert Photo._extract_exif(path)["shot"]["exposure"] == expected

    def test_exposure_time_too_close_to_zero_keeps_the_other_shot_settings(self):
        """1 / 1e-320 overflows, which must only drop the exposure, not the rest of the photo's EXIF."""

        class FakeExif(dict):
            def get_ifd(self, ifd):
                return {Base.ExposureTime: 1e-320, Base.FNumber: 2.8} if ifd == IFD.Exif else {}

        class FakeImage:
            def getexif(self):
                return FakeExif({Base.Make: "TestMake"})

        info = Photo._extract_exif("unused.jpg", FakeImage())

        assert info == {"camera": {"make": "TestMake"}, "shot": {"aperture": "f/2.8"}}

    @pytest.mark.parametrize("ext", EXIF_FORMATS)
    def test_every_exif_field_is_extracted(self, tmp_path, ext):
        """Guard the EXIF tag names so a wrong one cannot silently drop a field."""
        exif = Image.Exif()
        exif[271] = "Make"
        exif[272] = "Model"
        exif[305] = "Software"
        exif[315] = "Artist"
        exif[33432] = "Copyright"
        sub = exif.get_ifd(0x8769)
        sub[42036] = "Lens"
        sub[33434] = 0.5
        sub[33437] = 4.0
        sub[34855] = 100
        sub[37386] = 35.0
        sub[34850] = 3
        sub[37380] = 1.0
        sub[37383] = 5
        sub[41987] = 1
        sub[37385] = 0x01
        sub[40961] = 65535
        gps = exif.get_ifd(0x8825)
        gps[1], gps[2] = "N", (37.0, 30.0, 0.0)
        gps[3], gps[4] = "W", (122.0, 15.0, 0.0)
        gps[5], gps[6] = 0, 10.0
        path = save_image(tmp_path / f"img{ext}", exif=exif)

        info = Photo._extract_exif(path)

        assert info["camera"] == {"make": "Make", "model": "Model", "lens": "Lens", "software": "Software"}
        assert info["shot"] == {
            "exposure": "1/2s",
            "aperture": "f/4.0",
            "iso": "100",
            "focal_length": "35mm",
            "exposure_program": "Aperture priority",
            "exposure_compensation": "+1.0 EV",
            "metering_mode": "Multi-segment",
            "white_balance": "Manual",
            "flash": "Flash fired",
        }
        assert info["image"] == {"color_space": "Uncalibrated"}
        assert info["rights"] == {"artist": "Artist", "copyright": "Copyright"}
        assert info["gps"] == {
            "latitude": "37.500000\u00b0 N",
            "longitude": "122.250000\u00b0 W",
            "altitude": "10m above sea level",
        }

    @pytest.mark.parametrize("ext", EXIF_FORMATS)
    @pytest.mark.parametrize(("alt_ref", "expected"), [(0, "above"), (1, "below")])
    def test_gps_altitude_reference(self, tmp_path, ext, alt_ref, expected):
        exif = Image.Exif()
        exif[271] = "Make"  # PNG and AVIF drop EXIF that holds only a GPS IFD
        gps = exif.get_ifd(0x8825)
        gps[5], gps[6] = alt_ref, 25.0
        path = save_image(tmp_path / f"img{ext}", exif=exif)

        assert Photo._extract_exif(path)["gps"] == {"altitude": f"25m {expected} sea level"}

    @pytest.mark.parametrize("ext", ALL_FORMATS)
    def test_without_exif_falls_back_to_mtime(self, tmp_path, ext, capsys):
        path = save_image(tmp_path / f"img{ext}")

        assert Photo._extract_date(path) == datetime.fromtimestamp(os.path.getmtime(path)).isoformat()
        assert Photo._extract_exif(path) == {}
        assert People.instance().extract_faces(path) == []
        assert capsys.readouterr().out == ""


class TestExifOrientation:
    @pytest.mark.parametrize("ext", EXIF_FORMATS)
    def test_orientation_swaps_dimensions(self, tmp_path, ext):
        init_config()
        photo, _ = process(tmp_path, save_image(tmp_path / f"img{ext}", exif=make_exif(orientation=6)))

        assert (photo.width, photo.height) == (SIZE[1], SIZE[0])

    def test_gif_keeps_dimensions(self, tmp_path):
        init_config()
        photo, _ = process(tmp_path, save_image(tmp_path / "img.gif"))

        assert (photo.width, photo.height) == SIZE

    # How each EXIF orientation value turns the stored pixels into the upright picture (EXIF spec, JEITA CP-3451)
    UPRIGHT = {
        1: None,
        2: Image.Transpose.FLIP_LEFT_RIGHT,
        3: Image.Transpose.ROTATE_180,
        4: Image.Transpose.FLIP_TOP_BOTTOM,
        5: Image.Transpose.TRANSPOSE,
        6: Image.Transpose.ROTATE_270,  # the picture is stored turned a quarter circle anticlockwise
        7: Image.Transpose.TRANSVERSE,
        8: Image.Transpose.ROTATE_90,
    }

    @pytest.mark.parametrize("orientation", sorted(UPRIGHT))
    def test_resized_copy_is_upright_without_the_tag(self, tmp_path, orientation):
        init_config()
        # Every pixel has its own colour, so any wrong turn or flip shows
        stored = Image.new("RGB", (6, 4))
        stored.putdata([(10 * x + 1, 20 * y + 1, 7) for y in range(4) for x in range(6)])
        path = tmp_path / "img.png"
        stored.save(path, exif=make_exif(orientation=orientation))

        photo, out = process(tmp_path, str(path))

        expected = stored if self.UPRIGHT[orientation] is None else stored.transpose(self.UPRIGHT[orientation])
        with Image.open(out / resized_files(out)[0]) as resized:
            assert resized.convert("RGB").tobytes() == expected.tobytes()
            assert resized.getexif().get(274) is None
        assert (photo.width, photo.height) == expected.size


class TestWatermark:
    @pytest.mark.parametrize("ext", ALL_FORMATS)
    def test_watermark_is_applied_to_largest_size(self, tmp_path, ext):
        watermark = tmp_path / "wm.png"
        Image.new("RGBA", (20, 20), (0, 255, 0, 255)).save(watermark)
        init_config(
            **{
                "gallery.watermark.enable": True,
                "gallery.watermark.path": str(watermark),
                "gallery.watermark.size_ratio": 0.5,
                "gallery.overwrite": True,
            }
        )

        _, out = process(tmp_path, save_image(tmp_path / f"img{ext}"))

        with Image.open(out / resized_files(out)[0]) as marked:
            r, g, _ = marked.convert("RGB").getpixel((marked.width - 1, marked.height - 1))
        assert g > r

    def test_watermark_is_applied_without_overwrite(self, tmp_path):
        watermark = tmp_path / "wm.png"
        Image.new("RGBA", (20, 20), (0, 255, 0, 255)).save(watermark)
        init_config(
            **{
                "gallery.watermark.enable": True,
                "gallery.watermark.path": str(watermark),
                "gallery.watermark.size_ratio": 0.5,
                "gallery.overwrite": False,
            }
        )

        _, out = process(tmp_path, save_image(tmp_path / "img.jpg"))

        with Image.open(out / resized_files(out)[0]) as marked:
            r, g, _ = marked.convert("RGB").getpixel((marked.width - 1, marked.height - 1))
        assert g > r

    def test_photo_smaller_than_the_largest_size_is_watermarked(self, tmp_path):
        """Sizes larger than the photo all map to the same file, which must still be watermarked."""
        watermark = tmp_path / "wm.png"
        Image.new("RGBA", (20, 20), (0, 255, 0, 255)).save(watermark)
        init_config(
            **{
                "gallery.photo_sizes": [[50, 50], [100, 100], [200, 200], [400, 400]],
                "gallery.watermark.enable": True,
                "gallery.watermark.path": str(watermark),
                "gallery.watermark.size_ratio": 0.5,
                "gallery.overwrite": False,
            }
        )

        _, out = process(tmp_path, save_image(tmp_path / "img.jpg"))

        largest = sorted(resized_files(out), key=lambda f: int(f.split("x")[0]))[-1]
        assert largest.startswith("100x80_")  # the photo is 100x80, so 100, 200 and 400 share one file
        with Image.open(out / largest) as marked:
            r, g, _ = marked.convert("RGB").getpixel((marked.width - 1, marked.height - 1))
        assert g > r

    def test_rerun_without_overwrite_does_not_watermark_again(self, tmp_path, mocker):
        watermark = tmp_path / "wm.png"
        Image.new("RGBA", (20, 20), (0, 255, 0, 255)).save(watermark)
        init_config(
            **{
                "gallery.watermark.enable": True,
                "gallery.watermark.path": str(watermark),
                "gallery.overwrite": False,
            }
        )
        photo = save_image(tmp_path / "img.jpg")
        spy = mocker.spy(photo_module, "apply_watermark")

        process(tmp_path, photo)
        process(tmp_path, photo)

        assert spy.call_count == 1

    def test_rerun_with_overwrite_watermarks_again(self, tmp_path, mocker):
        watermark = tmp_path / "wm.png"
        Image.new("RGBA", (20, 20), (0, 255, 0, 255)).save(watermark)
        init_config(
            **{
                "gallery.watermark.enable": True,
                "gallery.watermark.path": str(watermark),
                "gallery.overwrite": True,
            }
        )
        photo = save_image(tmp_path / "img.jpg")
        spy = mocker.spy(photo_module, "apply_watermark")

        process(tmp_path, photo)
        process(tmp_path, photo)

        assert spy.call_count == 2
