"""Tests for Motion Photo handling in the privacy package.

The vectors are synthetic: a tiny JPEG with GPS EXIF plus a minimal MP4
(ftyp + free boxes) appended the way Android cameras write it. No real
photos are needed to pin the container arithmetic.
"""

import struct

import pytest

from fussel.generator.privacy import remove_location
from fussel.generator.privacy.motion import attach_motion, extract_motion, motion_bounds

# 1x1 white JPEG (no metadata), generated once and pinned here.
TINY_JPEG = bytes.fromhex(
    "ffd8ffe000104a46494600010100000100010000ffdb0043000302020302020303030304030304050805050404050a070706080c0a0c0c0b0a0b0b0d0e12100d0e110e0b0b1016101113141515150c0f171816141812141514ffdb00430103040405040509050509140d0b0d141414141414141414141414141414141414141414141414141414141414141414141414141414141414141414141414141414141414ffc00011080001000103012200021101031101ffc4001f0000010501010101010100000000000000000102030405060708090a0bffc400b5100002010303020403050504040000017d01020300041105122131410613516107227114328191a1082342b1c11552d1f02433627282090a161718191a25262728292a3435363738393a434445464748494a535455565758595a636465666768696a737475767778797a838485868788898a92939495969798999a0a23456789a2a3a4a5a6a7a8a9aab2b3b4b5b6b7b8b9bac2c3c4c5c6c7c8c9cad2d3d4d5d6d7d8d9dae1e2e3e4e5e6e7e8e9eaf1f2f3f4f5f6f7f8f9faffc4001f0100030101010101010101010000000000000102030405060708090a0bffc400b51100020102040403040705040400010277000102031104052131061241510761711322328108144291a1b1c109233352f0156272d10a162434e125f11718191a262728292a35363738393a434445464748494a535455565758595a636465666768696a737475767778797a82838485868788898a92939495969798999aa2a3a4a5a6a7a8a9aab2b3b4b5b6b7b8b9bac2c3c4c5c6c7c8c9cad2d3d4d5d6d7d8d9dae2e3e4e5e6e7e8e9eaf2f3f4f5f6f7f8f9faffda000c03010002110311003f00fbfbfbfbffd9"
)

FAKE_MP4 = (
    struct.pack(">I", 24) + b"ftyp" + b"mp42" + struct.pack(">I", 0) + b"mp42isom"
    + struct.pack(">I", 16) + b"free" + b"\x00" * 8
)


def _segment(marker, body):
    return struct.pack(">BBH", 0xFF, marker, len(body) + 2) + body


def _gps_exif_segment():
    """An EXIF block carrying a GPS IFD pointer (tag 0x8825)."""
    tiff = (
        b"II*\x00\x08\x00\x00\x00"  # little-endian header, IFD0 at offset 8
        + struct.pack("<H", 1)  # one entry
        + struct.pack("<HHI", 0x8825, 4, 1) + struct.pack("<I", 26)  # GPSInfo -> offset 26
        + struct.pack("<I", 0)  # no next IFD
        + struct.pack("<H", 0) + struct.pack("<I", 0)  # empty GPS IFD
    )
    return _segment(0xE1, b"Exif\x00\x00" + tiff)


def _xmp_segment(packet):
    return _segment(0xE1, b"http://ns.adobe.com/xap/1.0/\x00" + packet)


def _container_packet(video_length, padding=0, element_form=True):
    if element_form:
        items = (
            "<Container:Directory><rdf:Seq>"
            '<rdf:li rdf:parseType="Resource"><Container:Item>'
            "<Item:Mime>image/jpeg</Item:Mime><Item:Semantic>Primary</Item:Semantic>"
            "<Item:Length>0</Item:Length><Item:Padding>0</Item:Padding>"
            "</Container:Item></rdf:li>"
            '<rdf:li rdf:parseType="Resource"><Container:Item>'
            "<Item:Mime>video/mp4</Item:Mime><Item:Semantic>MotionPhoto</Item:Semantic>"
            f"<Item:Length>{video_length}</Item:Length><Item:Padding>{padding}</Item:Padding>"
            "</Container:Item></rdf:li>"
            "</rdf:Seq></Container:Directory>"
        )
    else:
        items = (
            "<Container:Directory><rdf:Seq>"
            '<rdf:li Item:Mime="image/jpeg" Item:Semantic="Primary" Item:Length="0" Item:Padding="0"/>'
            f'<rdf:li Item:Mime="video/mp4" Item:Semantic="MotionPhoto" Item:Length="{video_length}" Item:Padding="{padding}"/>'
            "</rdf:Seq></Container:Directory>"
        )
    return (
        '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        '<rdf:Description rdf:about=""'
        ' xmlns:GCamera="http://ns.google.com/photos/1.0/camera/"'
        ' xmlns:Container="http://ns.google.com/photos/1.0/container/"'
        ' xmlns:Item="http://ns.google.com/photos/1.0/container/item/"'
        ' GCamera:MotionPhoto="1">'
        + items
        + "</rdf:Description></rdf:RDF></x:xmpmeta>"
    ).encode()


def make_motion_photo(element_form=True, padding=0, with_gps=True):
    head = TINY_JPEG[:2]
    if with_gps:
        head += _gps_exif_segment()
    head += _xmp_segment(_container_packet(len(FAKE_MP4), padding, element_form))
    return head + TINY_JPEG[2:] + FAKE_MP4 + b"\x00" * padding


@pytest.mark.parametrize("element_form", [True, False])
def test_extract_motion_both_container_forms(element_form):
    photo = make_motion_photo(element_form=element_form)
    assert extract_motion(photo) == FAKE_MP4
    start, end = motion_bounds(photo)
    assert photo[start:end] == FAKE_MP4


def test_extract_motion_with_padding():
    photo = make_motion_photo(padding=7)
    assert extract_motion(photo) == FAKE_MP4


def test_gainmap_item_is_not_mistaken_for_motion():
    packet = (
        '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        '<rdf:Description rdf:about=""'
        ' xmlns:GCamera="http://ns.google.com/photos/1.0/camera/"'
        ' xmlns:Container="http://ns.google.com/photos/1.0/container/"'
        ' xmlns:Item="http://ns.google.com/photos/1.0/container/item/"'
        ' GCamera:MotionPhoto="1">'
        "<Container:Directory><rdf:Seq>"
        '<rdf:li rdf:parseType="Resource"><Container:Item>'
        "<Item:Mime>image/jpeg</Item:Mime><Item:Semantic>GainMap</Item:Semantic>"
        f"<Item:Length>{len(FAKE_MP4)}</Item:Length><Item:Padding>0</Item:Padding>"
        "</Container:Item></rdf:li>"
        "</rdf:Seq></Container:Directory>"
        "</rdf:Description></rdf:RDF></x:xmpmeta>"
    ).encode()
    photo = TINY_JPEG[:2] + _xmp_segment(packet) + TINY_JPEG[2:] + FAKE_MP4
    assert extract_motion(photo) is None


def test_non_ftyp_tail_is_not_motion():
    photo = make_motion_photo()
    broken = photo[: len(photo) - len(FAKE_MP4)] + b"\x00" * len(FAKE_MP4)
    assert extract_motion(broken) is None


def test_plain_jpeg_has_no_motion():
    assert extract_motion(TINY_JPEG) is None
    assert motion_bounds(TINY_JPEG) is None


def test_cleaned_motion_photo_keeps_video_and_drops_gps():
    photo = make_motion_photo()
    cleaned = remove_location(photo)
    assert cleaned is not None
    # The video survives byte for byte and is still findable by the container.
    assert extract_motion(cleaned) == FAKE_MP4
    assert cleaned.endswith(FAKE_MP4)
    # GPS is gone: no GPS IFD pointer tag in the published bytes.
    assert struct.pack("<HHI", 0x8825, 4, 1) not in cleaned
    # The still part cleans to the same bytes as the plain tiny JPEG:
    # only the rebuilt container description differs, and plain cleaning
    # drops it again.
    start, _ = motion_bounds(cleaned)
    assert cleaned[:start].endswith(b"\xff\xd9")
    assert remove_location(cleaned[:start]) == remove_location(TINY_JPEG)


def test_cleaned_plain_jpeg_unchanged_by_motion_handling():
    photo = TINY_JPEG[:2] + _gps_exif_segment() + TINY_JPEG[2:]
    cleaned = remove_location(photo)
    assert cleaned is not None
    assert extract_motion(cleaned) is None
    assert struct.pack("<HHI", 0x8825, 4, 1) not in cleaned


def test_attach_motion_round_trip():
    cleaned = remove_location(TINY_JPEG)
    assert cleaned is not None
    attached = attach_motion(cleaned, FAKE_MP4)
    assert extract_motion(attached) == FAKE_MP4
    # Re-cleaning an attached file is a fixed point.
    assert remove_location(attached) == attached
