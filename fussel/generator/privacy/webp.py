"""WebP: keep the picture chunks and a cleaned EXIF chunk. XMP and unknown chunks are left out."""

import struct

from .exif import clean_exif


def _riff_chunks(data, position, end):
    while position < end:
        kind, size = struct.unpack_from("<4sI", data, position)
        if position + 8 + size > end:
            raise ValueError("WebP chunk runs past the end of the file")
        yield kind, data[position + 8 : position + 8 + size]
        position += 8 + size + size % 2


def _riff_chunk(kind, body):
    return kind + struct.pack("<I", len(body)) + body + b"\x00" * (len(body) % 2)


def clean(data):
    end = 8 + struct.unpack_from("<I", data, 4)[0]
    if end > len(data):
        raise ValueError("truncated WebP file")
    chunks = []
    has_exif = False
    for kind, body in _riff_chunks(data, 12, end):
        if kind == b"EXIF":
            block = clean_exif(body)
            if block is None or has_exif:
                continue
            body = block
            has_exif = True
        elif kind == b"ANMF":
            # An animation frame holds chunks of its own
            frame = _riff_chunks(body, 16, len(body))
            body = body[:16] + b"".join(_riff_chunk(k, v) for k, v in frame if k in (b"VP8 ", b"VP8L", b"ALPH"))
        elif kind not in (b"VP8 ", b"VP8L", b"VP8X", b"ICCP", b"ANIM", b"ALPH"):
            continue
        chunks.append((kind, body))
    out = b"WEBP"
    for kind, body in chunks:
        if kind == b"VP8X":
            # Clear the "has EXIF" and "has XMP" flags, then set EXIF again if a block is kept
            body = bytes([body[0] & ~0x0C | (0x08 if has_exif else 0)]) + body[1:]
        out += _riff_chunk(kind, body)
    return b"RIFF" + struct.pack("<I", len(out)) + out
