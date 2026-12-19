"""JPEG: keep the picture, the colour profile and a cleaned EXIF block. Everything else is left out."""

import re
import struct

from .exif import clean_exif
from .motion import attach_motion, extract_motion

# A marker inside JPEG data: 0xFF followed by anything but a stuffed zero, a restart marker or a fill byte
_JPEG_MARKER = re.compile(rb"\xff[^\x00\xd0-\xd7\xff]")
# Frame headers, Huffman and quantization tables, scans and related segments: everything needed to decode
_JPEG_IMAGE_MARKERS = {*range(0xC0, 0xD0), *range(0xDA, 0xE0)} - {0xC8}


def _clean_segment(marker, body, has_exif):
    """The body to keep of a segment that is not picture data, or None to leave the segment out."""
    if marker == 0xE0 and body.startswith(b"JFIF\x00") and len(body) >= 14:
        return body[: 14 + 3 * body[12] * body[13]]
    if marker == 0xE1 and body.startswith(b"Exif\x00\x00") and not has_exif:
        block = clean_exif(body)
        return None if block is None else b"Exif\x00\x00" + block
    if marker == 0xE2 and body.startswith(b"ICC_PROFILE\x00"):
        return body
    if marker == 0xEE and body.startswith(b"Adobe"):
        return body[:12]  # says how the colour channels are encoded
    if 0xE0 <= marker <= 0xFE:
        return None  # every other application segment (XMP, extended XMP, IPTC, MPF, ...) and comments
    raise ValueError(f"unexpected JPEG marker {marker:#x}")


def clean(data):
    out = [b"\xff\xd8"]
    position = 2
    has_exif = False
    while True:
        found = _JPEG_MARKER.search(data, position)
        if not found:
            raise ValueError("JPEG without an end of image marker")
        marker = data[found.start() + 1]
        position = found.start() + 2
        if marker == 0xD9:
            # Anything after the first image is left behind (extra MPO pictures),
            # except a Motion Photo video, which is put back behind a rebuilt
            # container description so the photo stays a Motion Photo.
            still = b"".join(out) + b"\xff\xd9"
            video = extract_motion(data)
            return attach_motion(still, video) if video is not None else still
        if marker == 0x01:
            continue
        length = struct.unpack_from(">H", data, position)[0]
        if length < 2 or position + length > len(data):
            raise ValueError("JPEG segment runs past the end of the file")
        segment = data[found.start() : position + length]
        position += length
        if marker in _JPEG_IMAGE_MARKERS:
            out.append(segment)
            if marker == 0xDA:
                end = _JPEG_MARKER.search(data, position)
                if not end:
                    raise ValueError("JPEG without an end of image marker")
                out.append(data[position : end.start()])
                position = end.start()
            continue
        body = _clean_segment(marker, segment[4:], has_exif)
        if body is None:
            continue
        has_exif = has_exif or marker == 0xE1
        out.append(struct.pack(">BBH", 0xFF, marker, len(body) + 2) + body)
