"""
Adversarial inputs: location data hidden in places that a search for GPS tags misses.

Each case plants a recognisable value and checks that no published file carries it when
gallery.exif.gps is not set, and that the photo itself still appears in the gallery.
All files are constructed here; none comes from a real camera, phone or drone.
"""

import io
import json
import os
import shutil
import struct
import zlib

import pytest
import yaml
from PIL import Image, ImageChops
from PIL.PngImagePlugin import PngInfo

from fussel.fussel import YamlConfig
from fussel.generator.generate import SiteGenerator
from fussel.generator.privacy import remove_location
from tests.test_format_support import HAS_AVIF, HAS_WEBP, SIZE, init_config, process, reset_singletons  # noqa: F401

GPS_IFD = 0x8825
SECRET = b"SECRET-LOCATION"
XMP_HEADER = b"http://ns.adobe.com/xap/1.0/\x00"
needs_avif = pytest.mark.skipif(not HAS_AVIF, reason="Pillow built without AVIF")
needs_webp = pytest.mark.skipif(not HAS_WEBP, reason="Pillow built without WebP")


def picture():
    return Image.radial_gradient("L").convert("RGB").resize(SIZE)


def gps_exif(**extra):
    exif = Image.Exif()
    exif[271] = "TestMake"
    ifd = exif.get_ifd(GPS_IFD)
    ifd[1], ifd[2] = "N", (37.0, 30.0, 0.0)
    ifd[18] = SECRET.decode()  # GPSMapDatum, stored as plain text
    for tag, value in extra.items():
        exif[int(tag[1:])] = value
    return exif


def plain_exif():
    exif = Image.Exif()
    exif[271] = "TestMake"
    return exif


def encode(fmt, **kwargs):
    buffer = io.BytesIO()
    picture().save(buffer, fmt, **kwargs)
    return buffer.getvalue()


def segment(marker, body):
    return struct.pack(">BBH", 0xFF, marker, len(body) + 2) + body


def jpeg_with(*segments, **kwargs):
    """A JPEG with extra segments right after the start of image marker."""
    data = encode("JPEG", **kwargs)
    return data[:2] + b"".join(segments) + data[2:]


def xmp(attributes):
    return b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF><rdf:Description ' + attributes + b"/></rdf:RDF></x:xmpmeta>"


def png_chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def png_with_late_chunks(*chunks, **kwargs):
    """A PNG with extra chunks after the image data."""
    data = encode("PNG", **kwargs)
    return data[:-12] + b"".join(chunks) + data[-12:]


def itxt_xmp(packet):
    return png_chunk(b"iTXt", b"XML:com.adobe.xmp\x00\x00\x00\x00\x00" + packet)


def raw_profile(name, payload, compressed=False):
    text = b"\n%s\n%8d\n%s\n" % (name, len(payload), payload.hex().encode())
    keyword = b"Raw profile type " + name + b"\x00"
    if compressed:
        return png_chunk(b"zTXt", keyword + b"\x00" + zlib.compress(text))
    return png_chunk(b"tEXt", keyword + text)


def webp_with(*chunks, exif=None):
    data = encode("WEBP", lossless=True, exif=exif or plain_exif())
    body = data[8:] + b"".join(
        kind + struct.pack("<I", len(value)) + value + b"\x00" * (len(value) % 2) for kind, value in chunks
    )
    return b"RIFF" + struct.pack("<I", len(body)) + body


def maker_note_exif():
    exif = Image.Exif()
    exif[271] = "TestMake"
    exif[270] = SECRET.decode()  # image description
    sub = exif.get_ifd(0x8769)
    sub[37500] = SECRET  # maker note
    sub[37510] = SECRET  # user comment
    return exif


def exif_with_thumbnail():
    """EXIF with a second IFD, where cameras keep a thumbnail that has metadata of its own."""
    thumbnail = jpeg_with(segment(0xE1, XMP_HEADER + xmp(b'exif:GPSLatitude="' + SECRET + b'"')))
    ifd1_offset = 8 + 2 + 4
    data_offset = ifd1_offset + 2 + 24 + 4
    tiff = b"II*\x00" + struct.pack("<IHI", 8, 0, ifd1_offset)
    tiff += struct.pack("<HHHIIHHIII", 2, 513, 4, 1, data_offset, 514, 4, 1, len(thumbnail), 0) + thumbnail
    return b"Exif\x00\x00" + tiff


def truncated_gps_ifd():
    """EXIF whose GPS IFD claims more entries than the block holds."""
    tiff = b"II*\x00" + struct.pack("<IHHHIII", 8, 1, GPS_IFD, 4, 1, 26, 0)
    return b"Exif\x00\x00" + tiff + struct.pack("<H", 200) + SECRET


DJI = (
    b'xmlns:drone-dji="http://www.dji.com/drone-dji/1.0/" drone-dji:GpsLatitude="'
    + SECRET
    + b'" drone-dji:GpsLongtitude="'
    + SECRET
    + b'"'
)
ADOBE_GPS = b'exif:GPSLatitude="' + SECRET + b'"'
UTF16 = xmp(ADOBE_GPS).decode().encode("utf-16")
EXTENDED = segment(
    0xE1, b"http://ns.adobe.com/xmp/extension/\x00" + b"A" * 32 + struct.pack(">II", 100, 0) + xmp(ADOBE_GPS)
)


def second_picture_with_gps():
    """A multi-picture JPEG where only the second picture has a location."""
    buffer = io.BytesIO()
    picture().save(buffer, "MPO", save_all=True, append_images=[picture()])
    data = buffer.getvalue()
    second = data.index(b"\xff\xd8\xff", 2)
    exif = gps_exif().tobytes()
    return data[: second + 2] + segment(0xE1, exif) + data[second + 2 :]


def vectors():
    """name -> (file name, file bytes, byte strings that must not be published)"""
    cases = {
        "jpeg-dji": ("a.jpg", jpeg_with(segment(0xE1, XMP_HEADER + xmp(DJI))), []),
        "jpeg-dji-with-exif-gps": ("a.jpg", jpeg_with(segment(0xE1, XMP_HEADER + xmp(DJI)), exif=gps_exif()), []),
        "jpeg-lowercase-xmp": (
            "a.jpg",
            jpeg_with(segment(0xE1, XMP_HEADER + xmp(ADOBE_GPS.lower()))),
            [SECRET.lower()],
        ),
        "jpeg-textual-location": (
            "a.jpg",
            jpeg_with(segment(0xE1, XMP_HEADER + xmp(b'photoshop:City="' + SECRET + b'"'))),
            [],
        ),
        "jpeg-two-xmp-segments": (
            "a.jpg",
            jpeg_with(segment(0xE1, XMP_HEADER + xmp(ADOBE_GPS)), segment(0xE1, XMP_HEADER + xmp(b'a="1"'))),
            [],
        ),
        "jpeg-extended-xmp": ("a.jpg", jpeg_with(segment(0xE1, XMP_HEADER + xmp(b'a="1"')), EXTENDED), []),
        "jpeg-utf16-xmp": (
            "a.jpg",
            jpeg_with(segment(0xE1, XMP_HEADER + UTF16)),
            [SECRET.decode().encode("utf-16-le")],
        ),
        "jpeg-unknown-xmp-header": ("a.jpg", jpeg_with(segment(0xE1, b"XMP\x00" + xmp(ADOBE_GPS))), []),
        "jpeg-iptc": ("a.jpg", jpeg_with(segment(0xED, b"Photoshop 3.0\x008BIM" + SECRET)), []),
        "jpeg-comment": ("a.jpg", jpeg_with(segment(0xFE, SECRET)), []),
        "jpeg-unknown-app-segment": ("a.jpg", jpeg_with(segment(0xE5, SECRET)), []),
        "jpeg-trailer": ("a.jpg", encode("JPEG") + b"\x00\x00\x00\x18ftypmp42" + SECRET, []),
        "jpeg-second-mpo-picture": ("a.jpg", second_picture_with_gps(), []),
        "jpeg-maker-note": ("a.jpg", encode("JPEG", exif=maker_note_exif()), []),
        "jpeg-exif-thumbnail": ("a.jpg", jpeg_with(segment(0xE1, exif_with_thumbnail())), []),
        "jpeg-second-exif-segment": (
            "a.jpg",
            jpeg_with(segment(0xE1, plain_exif().tobytes()), segment(0xE1, gps_exif().tobytes())),
            [],
        ),
        "jpeg-truncated-gps-ifd": ("a.jpg", jpeg_with(segment(0xE1, truncated_gps_ifd())), []),
        "png-late-xmp": ("a.png", png_with_late_chunks(itxt_xmp(xmp(ADOBE_GPS))), []),
        "png-late-xmp-with-exif-gps": ("a.png", png_with_late_chunks(itxt_xmp(xmp(ADOBE_GPS)), exif=gps_exif()), []),
        "png-late-xmp-with-plain-exif": ("a.png", png_with_late_chunks(itxt_xmp(xmp(DJI)), exif=plain_exif()), []),
        "png-raw-profile-xmp": (
            "a.png",
            png_with_late_chunks(raw_profile(b"xmp", xmp(ADOBE_GPS))),
            [SECRET.hex().encode()],
        ),
        "png-raw-profile-app1": (
            "a.png",
            png_with_late_chunks(raw_profile(b"APP1", gps_exif().tobytes())),
            [SECRET.hex().encode()],
        ),
        "png-raw-profile-and-exif": (
            "a.png",
            png_with_late_chunks(raw_profile(b"exif", gps_exif().tobytes()), exif=gps_exif()),
            [SECRET.hex().encode()],
        ),
        "png-compressed-raw-profile": (
            "a.png",
            png_with_late_chunks(raw_profile(b"exif", gps_exif().tobytes(), compressed=True)),
            [b"Raw profile"],
        ),
        "png-private-chunk": ("a.png", png_with_late_chunks(png_chunk(b"prVt", SECRET)), []),
        "png-trailer": ("a.png", encode("PNG") + SECRET, []),
        "gif-xmp-and-comment": (
            "a.gif",
            encode("GIF", comment=SECRET)[:-1]
            + b"\x21\xff\x0bXMP DataXMP"
            + bytes([len(SECRET)])
            + SECRET
            + b"\x00\x3b"
            + SECRET,
            [],
        ),
    }
    if HAS_WEBP:
        cases.update(
            {
                "webp-exif-gps": ("a.webp", encode("WEBP", exif=gps_exif()), []),
                "webp-utf16-xmp": (
                    "a.webp",
                    encode("WEBP", xmp=UTF16, exif=plain_exif()),
                    [SECRET.decode().encode("utf-16-le")],
                ),
                "webp-two-exif-chunks": ("a.webp", webp_with((b"EXIF", gps_exif().tobytes())), []),
                "webp-unknown-chunk": ("a.webp", webp_with((b"ABCD", SECRET)), []),
                "webp-truncated-gps-ifd": ("a.webp", encode("WEBP", exif=truncated_gps_ifd()), []),
                "webp-trailer": ("a.webp", encode("WEBP") + SECRET, []),
            }
        )
    if HAS_AVIF:
        cases.update(
            {
                "avif-exif-and-xmp": ("a.avif", encode("AVIF", exif=gps_exif(), xmp=xmp(DJI)), []),
                "avif-free-box": (
                    "a.avif",
                    encode("AVIF") + struct.pack(">I4s", 8 + len(SECRET), b"free") + SECRET,
                    [],
                ),
            }
        )
    return cases


VECTORS = vectors()


def assert_clean(path, needles):
    data = path.read_bytes()
    for needle in [SECRET, *needles]:
        assert needle not in data, f"{path.name} still holds {needle!r}"
    with Image.open(path) as im:
        im.load()
        assert dict(im.getexif().get_ifd(GPS_IFD)) == {}, path.name
        assert not any(str(key).startswith("Raw profile") for key in im.info), path.name
        assert not (im.info.get("xmp") or b"").strip(b"\x00"), path.name


@pytest.mark.parametrize("name", VECTORS)
@pytest.mark.parametrize("exif_transpose", [False, True])
def test_no_published_file_carries_the_location(tmp_path, name, exif_transpose):
    init_config(**{"gallery.exif_transpose": exif_transpose, "gallery.watermark.enable": False})
    filename, data, needles = VECTORS[name]
    source = tmp_path / filename
    source.write_bytes(data)

    photo, out = process(tmp_path, str(source))

    assert photo.src
    assert "gps" not in photo.exif
    published = sorted(out.iterdir())
    assert any(not p.name.startswith("original_") for p in published)
    for path in published:
        assert_clean(path, needles)
    # Every one of these can be cleaned, so the original stays downloadable, with the same pixels
    assert photo.originalSrc
    with Image.open(out / f"original_img{source.suffix}") as copy, Image.open(source) as original:
        assert ImageChops.difference(copy.convert("RGB"), original.convert("RGB")).getbbox() is None
    assert source.read_bytes() == data


@pytest.mark.parametrize("name", VECTORS)
def test_cleaning_is_stable(name):
    """A cleaned file is left alone by later runs."""
    cleaned = remove_location(VECTORS[name][1])

    assert remove_location(cleaned) == cleaned


@pytest.mark.parametrize("ext", [".jpg", ".png", pytest.param(".webp", marks=needs_webp)])
def test_orientation_and_camera_tags_survive(tmp_path, ext):
    init_config()
    source = tmp_path / f"a{ext}"
    exif = gps_exif(t274=6, t315="An Artist", t33432="A Copyright")
    sub = exif.get_ifd(0x8769)
    sub[36867] = "2020:01:02 03:04:05"
    sub[33437] = 2.8
    picture().save(source, exif=exif)

    _, out = process(tmp_path, str(source))

    with Image.open(out / f"original_img{ext}") as copy:
        kept = copy.getexif()
        assert (kept[271], kept[274], kept[315], kept[33432]) == ("TestMake", 6, "An Artist", "A Copyright")
        assert kept.get_ifd(0x8769)[36867] == "2020:01:02 03:04:05"
        assert float(kept.get_ifd(0x8769)[33437]) == pytest.approx(2.8)
        assert GPS_IFD not in kept


def test_tags_with_the_wrong_type_do_not_lose_the_photo(tmp_path):
    """Finding 5: Pillow cannot re-serialise these, so they are dropped from the copy instead."""
    init_config()
    source = tmp_path / "a.jpg"
    entries = [(270, 5, 1, 0), (282, 2, 4, 0x00323700), (GPS_IFD, 4, 1, 0)]
    tiff = b"II*\x00" + struct.pack("<IH", 8, len(entries))
    tiff += b"".join(struct.pack("<HHII", *entry) for entry in entries) + bytes(4)
    source.write_bytes(jpeg_with(segment(0xE1, b"Exif\x00\x00" + tiff)))

    photo, out = process(tmp_path, str(source))

    assert photo.originalSrc
    assert_clean(out / "original_img.jpg", [])


def unpublishable():
    cases = {}
    if HAS_AVIF:
        frames = io.BytesIO()
        picture().save(frames, "AVIF", save_all=True, append_images=[picture().rotate(90)], xmp=xmp(ADOBE_GPS))
        cases["animated-avif"] = ("a.avif", frames.getvalue())
        cases["avif-uuid-box"] = (
            "a.avif",
            encode("AVIF") + struct.pack(">I4s", 24 + len(SECRET), b"uuid") + bytes(16) + SECRET,
        )
    cases["truncated-jpeg"] = ("a.jpg", encode("JPEG", exif=gps_exif())[:-40])
    return cases


@pytest.mark.parametrize("name", unpublishable())
def test_a_file_that_cannot_be_cleaned_appears_without_a_download(tmp_path, name):
    init_config()
    filename, data = unpublishable()[name]
    source = tmp_path / filename
    source.write_bytes(data)

    photo, out = process(tmp_path, str(source))

    assert photo.originalSrc is None
    assert "originalSrc" not in photo.json_dump_obj()
    published = list(out.iterdir())
    assert published and not any(p.name.startswith("original_") for p in published)
    for path in published:
        assert_clean(path, [])


# Whole runs


def run(tmp_path, input_dir=None, output_dir=None, **gallery):
    settings = {
        "input_path": str(input_dir or tmp_path / "in"),
        "output_path": str(output_dir or tmp_path / "out"),
        "photo_sizes": [[50, 50], [200, 200]],
        "watermark": {"enable": False},
        "parallel_tasks": 1,
        **gallery,
    }
    config_file = tmp_path / "config.yml"
    config_file.write_text(yaml.safe_dump({"gallery": settings}))
    for cls_name in ("Site", "People", "Albums", "Photos"):
        from fussel.generator import generate

        getattr(generate, cls_name)._instance = None
    SiteGenerator(YamlConfig(str(config_file))).generate()
    return tmp_path / "out" if output_dir is None else output_dir


def gallery_files(out):
    return sorted(p for p in (out / "static" / "_gallery" / "albums").rglob("*") if p.is_file())


@pytest.fixture
def old_gallery(tmp_path):
    """A gallery whose published files all carry GPS, as earlier versions wrote it."""
    album, gone = tmp_path / "in" / "alb", tmp_path / "in" / "gone"
    album.mkdir(parents=True)
    gone.mkdir()
    for path in (album / "kept.jpg", album / "removed.jpg", album / "broken.jpg", gone / "x.jpg"):
        picture().save(path, exif=gps_exif())
    if HAS_WEBP:
        picture().save(album / "bad.webp", exif=truncated_gps_ifd())
    if HAS_AVIF:
        picture().save(album / "av.avif", exif=gps_exif(), xmp=xmp(DJI))
    # exif.gps: True copies originals byte for byte, which is what earlier versions always did
    out = run(tmp_path, exif={"gps": True})
    assert any(SECRET in p.read_bytes() for p in gallery_files(out))
    (album / "removed.jpg").unlink()
    (album / "broken.jpg").write_bytes((album / "broken.jpg").read_bytes()[:300])
    shutil.rmtree(gone)
    return out


def test_upgrading_without_overwrite_leaves_no_location_behind(tmp_path, old_gallery):
    run(tmp_path)

    files = gallery_files(old_gallery)
    for path in files:
        assert SECRET not in path.read_bytes(), path
    names = {p.name for p in files}
    assert "original_kept-jpg.jpg" in names
    assert not names & {"original_removed-jpg.jpg", "original_broken-jpg.jpg", "original_x-jpg.jpg"}


def test_upgraded_gallery_references_only_files_that_exist(tmp_path, old_gallery):
    run(tmp_path)

    albums = json.loads((old_gallery / "static" / "_gallery" / "data" / "albums.json").read_text())
    for album in albums.values():
        for photo in album["photos"]:
            for url in [photo["src"], photo["thumb"], photo.get("originalSrc")]:
                assert url is None or (old_gallery / url.lstrip("/")).is_file(), url


def test_original_of_a_photo_that_fails_after_the_copy_is_removed(tmp_path, mocker):
    from fussel.generator import generate

    init_config()
    source = tmp_path / "in" / "alb" / "a.jpg"
    source.parent.mkdir(parents=True)
    picture().save(source, exif=gps_exif())
    mocker.patch.object(generate, "calculate_new_size", side_effect=OSError("disk full"))
    mocker.patch.object(generate, "Pool", InlinePool)

    out = run(tmp_path)

    assert gallery_files(out) == []


class InlinePool:
    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def map(self, function, jobs):
        return [function(job) for job in jobs]


def test_face_thumbnail_of_a_person_called_original_is_kept(tmp_path):
    album = tmp_path / "in" / "alb"
    album.mkdir(parents=True)
    region = (
        b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="r"><rdf:Description mwg-rs:Name="Original"'
        b' mwg-rs:Type="Face"><mwg-rs:Area stArea:x="0.5" stArea:y="0.5" stArea:w="0.2" stArea:h="0.2"/>'
        b"</rdf:Description></rdf:RDF></x:xmpmeta>"
    )
    picture().save(album / "p.jpg", xmp=region)

    out = run(tmp_path)

    people = json.loads((out / "static" / "_gallery" / "data" / "people.json").read_text())
    assert (out / people["original"]["src"].lstrip("/")).is_file()


def snapshot(folder, skip):
    return {
        p: p.read_bytes()
        for p in folder.rglob("*")
        if p.is_file() and not p.is_symlink() and skip not in p.parents and p.name != "config.yml"
    }


@pytest.mark.parametrize("where", ["site", "alb/site"])
def test_an_output_inside_the_input_is_refused_and_the_input_is_untouched(tmp_path, where):
    root = tmp_path / "in"
    (root / "alb").mkdir(parents=True)
    picture().save(root / "alb" / "original_a.jpg", exif=gps_exif())
    picture().save(root / "alb" / "b.jpg", exif=gps_exif())
    out = root / where
    before = snapshot(root, out)

    with pytest.raises(SystemExit):
        run(tmp_path, output_dir=out)

    assert snapshot(root, out) == before
    assert not out.exists()


@pytest.mark.parametrize("link", ["static", "static/_gallery", "static/_gallery/albums"])
def test_a_gallery_folder_that_links_into_the_input_stops_the_run(tmp_path, link):
    root = tmp_path / "in"
    (root / "alb").mkdir(parents=True)
    picture().save(root / "alb" / "original_a.jpg", exif=gps_exif())
    before = snapshot(root, root / "none")
    path = tmp_path / "out" / link
    path.parent.mkdir(parents=True)
    path.symlink_to(root, target_is_directory=True)

    with pytest.raises(SystemExit):
        run(tmp_path)

    assert snapshot(root, root / "none") == before


def test_an_input_folder_inside_the_gallery_stops_the_run(tmp_path):
    root = tmp_path / "out" / "static" / "_gallery" / "albums"
    (root / "alb").mkdir(parents=True)
    picture().save(root / "alb" / "original_a.jpg", exif=gps_exif())
    before = (root / "alb" / "original_a.jpg").read_bytes()

    with pytest.raises(SystemExit):
        run(tmp_path, input_dir=root)

    assert (root / "alb" / "original_a.jpg").read_bytes() == before


def test_links_inside_the_gallery_never_change_their_targets(tmp_path):
    root = tmp_path / "in"
    (root / "alb").mkdir(parents=True)
    picture().save(root / "alb" / "a.jpg", exif=gps_exif())
    precious = tmp_path / "precious"
    precious.mkdir()
    picture().save(precious / "original_keep.jpg", exif=gps_exif())
    before = (precious / "original_keep.jpg").read_bytes()
    albums = tmp_path / "out" / "static" / "_gallery" / "albums"
    (albums / "alb").mkdir(parents=True)
    (albums / "linked-folder").symlink_to(precious, target_is_directory=True)
    (albums / "alb" / "original_a-jpg.jpg").symlink_to(root / "alb" / "a.jpg")
    (albums / "alb" / "original_old.jpg").symlink_to(precious / "original_keep.jpg")
    source = (root / "alb" / "a.jpg").read_bytes()

    run(tmp_path)

    assert (precious / "original_keep.jpg").read_bytes() == before
    assert (root / "alb" / "a.jpg").read_bytes() == source
    assert not os.path.lexists(albums / "alb" / "original_old.jpg")
    assert SECRET not in (albums / "alb" / "original_a-jpg.jpg").read_bytes()


def test_xmp_item_variants_do_not_reach_the_png_resized_copy_of_an_old_run(tmp_path):
    """Resized copies written by an earlier version are cleaned too, not only originals."""
    album = tmp_path / "in" / "alb"
    album.mkdir(parents=True)
    picture().save(album / "a.png", exif=gps_exif())
    out = run(tmp_path, exif={"gps": True})
    resized = out / "static" / "_gallery" / "albums" / "alb" / "50x40_a-png.png"
    info = PngInfo()
    info.add_text("Raw profile type exif", SECRET.hex())
    picture().resize((50, 40)).save(resized, pnginfo=info, exif=gps_exif())

    run(tmp_path)

    assert_clean(resized, [SECRET.hex().encode()])
