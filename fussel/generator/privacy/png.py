"""PNG: keep the picture chunks and a cleaned EXIF chunk. Text and private chunks are left out."""

import struct
import zlib

from .exif import clean_exif

SIGNATURE = b"\x89PNG\r\n\x1a\n"
_CHUNKS = frozenset(
    b"IHDR PLTE IDAT IEND tRNS cHRM gAMA iCCP sBIT sRGB cICP mDCV cLLI bKGD hIST pHYs tIME acTL fcTL fdAT".split()
)


def _png_chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def clean(data):
    out = [SIGNATURE]
    position = len(SIGNATURE)
    has_exif = False
    while True:
        length, kind = struct.unpack_from(">I4s", data, position)
        end = position + 12 + length
        if end > len(data):
            raise ValueError("PNG chunk runs past the end of the file")
        if kind == b"IEND":
            # Anything after the end chunk is left behind
            return b"".join(out) + _png_chunk(b"IEND", b"")
        if kind == b"eXIf":
            block = clean_exif(data[position + 8 : end - 4])
            if block is not None and not has_exif:
                out.append(_png_chunk(b"eXIf", block))
                has_exif = True
        elif kind in _CHUNKS:
            out.append(data[position:end])
        elif not kind[0] & 0x20:
            raise ValueError("unknown critical PNG chunk")
        # Other chunks are left out: all text (XMP, raw profiles, comments) and private chunks
        position = end
