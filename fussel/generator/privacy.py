"""
Remove location data from published image files.

Nothing here searches for GPS fields. Each file is rebuilt from an allow-list: the parts needed to
show the picture, plus a short list of EXIF camera tags. XMP, IPTC, comments, maker notes, extra
pictures, trailing data and anything unrecognised are left out, so a location cannot get through in
a form this code does not know about. A file that cannot be parsed is reported as unsafe and must not
be published. Image data is copied as it is, never re-encoded.
"""

import io
import os
import re
import struct
import zlib

from PIL import Image

# Suffix of files being written. A run that is interrupted can leave one behind; the sweep removes it.
TEMPORARY_SUFFIX = ".fussel-tmp"

# EXIF (TIFF) field types
_TIFF_TYPE_SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8, 13: 4}
_TEXT = (2,)
_NUMBER = (1, 3, 4, 5, 8, 9, 10, 11, 12)
_VERSION = (7,)
_EXIF_IFD_POINTER = 34665

# Tags kept from the base IFD: make, model, orientation, resolution, software, date, artist, YCbCr positioning, copyright
_BASE_TAGS = {
    271: _TEXT,
    272: _TEXT,
    274: _NUMBER,
    282: _NUMBER,
    283: _NUMBER,
    296: _NUMBER,
    305: _TEXT,
    306: _TEXT,
    315: _TEXT,
    531: _NUMBER,
    33432: _TEXT,
    _EXIF_IFD_POINTER: (4, 13),
}
# Tags kept from the Exif sub-IFD: versions, dates, lens and shot settings. No maker note and no user comment.
_SHOT_TAGS = {
    **dict.fromkeys((36867, 36868, 37520, 37521, 37522, 42035, 42036), _TEXT),
    **dict.fromkeys((36864, 37121, 40960), _VERSION),
    **dict.fromkeys(
        (33434, 33437, 34850, 34855, 34864, 37377, 37378, 37379, 37380, 37381, 37382, 37383, 37384, 37385, 37386)
        + (40961, 40962, 40963, 41495, 41985, 41986, 41987, 41988, 41989, 41990, 41991, 41992, 41993, 41994, 42034),
        _NUMBER,
    ),
}
# A TIFF block with no entries, for containers that must keep an EXIF block
_EMPTY_TIFF = b"II*\x00\x08\x00\x00\x00\x00\x00\x00\x00\x00\x00"


def _read_ifd(tiff, endian, offset, allowed):
    """Return {tag: (type, count, value bytes)} for the allowed, well formed entries of one IFD."""
    entries = {}
    if offset < 8 or offset + 2 > len(tiff):
        return entries
    for index in range(struct.unpack_from(endian + "H", tiff, offset)[0]):
        position = offset + 2 + 12 * index
        if position + 12 > len(tiff):
            break
        tag, kind, count = struct.unpack_from(endian + "HHI", tiff, position)
        if kind not in allowed.get(tag, ()):
            continue
        # Size limits keep large blobs from riding along under an allowed tag
        if count < 1 or count > (1024 if kind == 2 else 8) or (kind == 7 and count != 4):
            continue
        size = _TIFF_TYPE_SIZES[kind] * count
        start = position + 8 if size <= 4 else struct.unpack_from(endian + "I", tiff, position + 8)[0]
        if start + size <= len(tiff):
            entries.setdefault(tag, (kind, count, tiff[start : start + size]))
    return entries


def _write_ifd(endian, entries, offset):
    """Serialise one IFD, with its values, to be placed at offset."""
    table = struct.pack(endian + "H", len(entries))
    values = b""
    values_offset = offset + 2 + 12 * len(entries) + 4
    for tag in sorted(entries):
        kind, count, value = entries[tag]
        table += struct.pack(endian + "HHI", tag, kind, count)
        if len(value) <= 4:
            table += value.ljust(4, b"\x00")
        else:
            table += struct.pack(endian + "I", values_offset + len(values))
            values += value + b"\x00" * (len(value) % 2)
    return table + bytes(4) + values  # no next IFD, so no embedded thumbnail


def _clean_exif(tiff):
    """Rebuild an EXIF (TIFF) block from the allowed tags only. Returns None if nothing can be kept."""
    if tiff.startswith(b"Exif\x00\x00"):
        tiff = tiff[6:]
    endian = {b"II*\x00": "<", b"MM\x00*": ">"}.get(tiff[:4])
    if endian is None or len(tiff) < 8:
        return None
    base = _read_ifd(tiff, endian, struct.unpack_from(endian + "I", tiff, 4)[0], _BASE_TAGS)
    shot = {}
    pointer = base.pop(_EXIF_IFD_POINTER, None)
    if pointer and len(pointer[2]) == 4:
        shot = _read_ifd(tiff, endian, struct.unpack(endian + "I", pointer[2])[0], _SHOT_TAGS)
    if not base and not shot:
        return None
    if shot:
        base[_EXIF_IFD_POINTER] = (4, 1, bytes(4))
        offset = 8 + len(_write_ifd(endian, base, 8))
        base[_EXIF_IFD_POINTER] = (4, 1, struct.pack(endian + "I", offset))
    block = tiff[:4] + struct.pack(endian + "I", 8) + _write_ifd(endian, base, 8)
    if shot:
        block += _write_ifd(endian, shot, len(block))
    return block


# A marker inside JPEG data: 0xFF followed by anything but a stuffed zero, a restart marker or a fill byte
_JPEG_MARKER = re.compile(rb"\xff[^\x00\xd0-\xd7\xff]")
# Frame headers, Huffman and quantization tables, scans and related segments: everything needed to decode
_JPEG_IMAGE_MARKERS = {*range(0xC0, 0xD0), *range(0xDA, 0xE0)} - {0xC8}


def _clean_jpeg(data):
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
            # Anything after the first image is left behind: extra MPO pictures, motion photo videos
            return b"".join(out) + b"\xff\xd9"
        if marker == 0x01:
            continue
        length = struct.unpack_from(">H", data, position)[0]
        if length < 2 or position + length > len(data):
            raise ValueError("JPEG segment runs past the end of the file")
        segment = data[found.start() : position + length]
        body = segment[4:]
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
        if marker == 0xE0 and body.startswith(b"JFIF\x00") and len(body) >= 14:
            body = body[: 14 + 3 * body[12] * body[13]]
        elif marker == 0xE1 and body.startswith(b"Exif\x00\x00") and not has_exif:
            block = _clean_exif(body)
            if block is None:
                continue
            body = b"Exif\x00\x00" + block
            has_exif = True
        elif marker == 0xE2 and body.startswith(b"ICC_PROFILE\x00"):
            pass
        elif marker == 0xEE and body.startswith(b"Adobe"):
            body = body[:12]  # says how the colour channels are encoded
        elif 0xE0 <= marker <= 0xFE:
            continue  # every other application segment (XMP, extended XMP, IPTC, MPF, ...) and comments
        else:
            raise ValueError(f"unexpected JPEG marker {marker:#x}")
        out.append(struct.pack(">BBH", 0xFF, marker, len(body) + 2) + body)


_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_PNG_CHUNKS = frozenset(
    b"IHDR PLTE IDAT IEND tRNS cHRM gAMA iCCP sBIT sRGB cICP mDCV cLLI bKGD hIST pHYs tIME acTL fcTL fdAT".split()
)


def _png_chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def _clean_png(data):
    out = [_PNG_SIGNATURE]
    position = len(_PNG_SIGNATURE)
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
            block = _clean_exif(data[position + 8 : end - 4])
            if block is not None and not has_exif:
                out.append(_png_chunk(b"eXIf", block))
                has_exif = True
        elif kind in _PNG_CHUNKS:
            out.append(data[position:end])
        elif not kind[0] & 0x20:
            raise ValueError("unknown critical PNG chunk")
        # Other chunks are left out: all text (XMP, raw profiles, comments) and private chunks
        position = end


def _riff_chunks(data, position, end):
    while position < end:
        kind, size = struct.unpack_from("<4sI", data, position)
        if position + 8 + size > end:
            raise ValueError("WebP chunk runs past the end of the file")
        yield kind, data[position + 8 : position + 8 + size]
        position += 8 + size + size % 2


def _riff_chunk(kind, body):
    return kind + struct.pack("<I", len(body)) + body + b"\x00" * (len(body) % 2)


def _clean_webp(data):
    end = 8 + struct.unpack_from("<I", data, 4)[0]
    if end > len(data):
        raise ValueError("truncated WebP file")
    chunks = []
    has_exif = False
    for kind, body in _riff_chunks(data, 12, end):
        if kind == b"EXIF":
            block = _clean_exif(body)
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


# Application extensions needed to show a GIF: animation looping and the colour profile
_GIF_APPLICATIONS = (b"NETSCAPE2.0", b"ANIMEXTS1.0", b"ICCRGBG1012")


def _gif_blocks_end(data, position):
    """Return the position after a run of GIF data sub-blocks."""
    while data[position]:
        position += 1 + data[position]
    return position + 1


def _gif_table_size(flags):
    return 3 * 2 ** ((flags & 0x07) + 1) if flags & 0x80 else 0


def _clean_gif(data):
    position = 13 + _gif_table_size(data[10])
    out = [data[:position]]
    while True:
        introducer = data[position]
        if introducer == 0x3B:
            return b"".join(out) + b"\x3b"
        if introducer == 0x2C:
            end = _gif_blocks_end(data, position + 10 + _gif_table_size(data[position + 9]) + 1)
            out.append(data[position:end])
        elif introducer == 0x21:
            label = data[position + 1]
            end = _gif_blocks_end(data, position + 2)
            # Comments, plain text and other applications (XMP among them) are left out
            if label == 0xF9 or (label == 0xFF and data[position + 3 : position + 14] in _GIF_APPLICATIONS):
                out.append(data[position:end])
        else:
            raise ValueError("unknown GIF block")
        position = end


_AVIF_IMAGE_ITEMS = (b"av01", b"grid", b"iovl", b"iden", b"tmap")
_AVIF_PROPERTIES = frozenset(
    b"ispe pixi av1C colr pasp clap irot imir auxC a1op lsel a1lx clli mdcv cclv amve rloc".split()
)


def _boxes(data, start, end):
    """Yield (type, body start, box end) for each ISO media box between start and end."""
    position = start
    while position < end:
        size, kind = struct.unpack_from(">I4s", data, position)
        header = 8
        if size == 1:
            size, header = struct.unpack_from(">Q", data, position + 8)[0], 16
        elif size == 0:
            size = end - position
        if size < header or position + size > end:
            raise ValueError("box runs past the end of its container")
        yield kind, position + header, position + size
        position += size


def _read_uint(data, position, size):
    if size not in (0, 2, 4, 8) or position + size > len(data):
        raise ValueError("bad item location")
    return int.from_bytes(data[position : position + size], "big"), position + size


def _avif_item_types(data, start, end):
    version = data[start]
    position = start + 4 + (2 if version == 0 else 4)
    types = {}
    for kind, body, _ in _boxes(data, position, end):
        if kind != b"infe" or data[body] not in (2, 3):
            raise ValueError("unsupported item information")
        id_size = 2 if data[body] == 2 else 4
        item, position = _read_uint(data, body + 4, id_size)
        types[item] = data[position + 2 : position + 6]
    return types


def _avif_item_extents(data, start, idat):
    """Return {item id: [(start, end) in the file]} from an iloc box."""
    version = data[start]
    if version > 2:
        raise ValueError("unsupported item location version")
    offset_size, length_size = data[start + 4] >> 4, data[start + 4] & 0x0F
    base_size, index_size = data[start + 5] >> 4, data[start + 5] & 0x0F if version else 0
    id_size = 2 if version < 2 else 4
    count, position = _read_uint(data, start + 6, id_size)
    items = {}
    for _ in range(count):
        item, position = _read_uint(data, position, id_size)
        method = 0
        if version:
            method, position = _read_uint(data, position, 2)
        reference, position = _read_uint(data, position, 2)
        base, position = _read_uint(data, position, base_size)
        extent_count, position = _read_uint(data, position, 2)
        # Only data stored in this file, at a file offset or in idat, can be checked
        if reference or method & 0x0F > 1 or (method & 0x0F == 1 and idat is None):
            raise ValueError("unsupported item location")
        if method & 0x0F:
            base += idat[0]
        extents = items.setdefault(item, [])
        for _ in range(extent_count):
            _, position = _read_uint(data, position, index_size)
            offset, position = _read_uint(data, position, offset_size)
            length, position = _read_uint(data, position, length_size)
            if not length:
                raise ValueError("item extent without a length")
            extents.append((base + offset, base + offset + length))
    return items


def _clean_avif(data):
    """Blank every byte of item data that is not picture data, keeping all offsets.

    Image sequences (moov) and files with unknown boxes or properties are refused.
    """
    out = bytearray(data)
    top = list(_boxes(data, 0, len(data)))
    if {kind for kind, _, _ in top} - {b"ftyp", b"meta", b"mdat", b"free", b"skip"}:
        raise ValueError("unsupported top level box")
    metas = [(body, end) for kind, body, end in top if kind == b"meta"]
    if len(metas) != 1:
        raise ValueError("expected one meta box")
    children = list(_boxes(data, metas[0][0] + 4, metas[0][1]))
    kinds = [kind for kind, _, _ in children]
    if set(kinds) - set(b"hdlr pitm iloc iinf iref iprp idat dinf grpl free skip".split()) or len(set(kinds)) != len(
        kinds
    ):
        raise ValueError("unsupported meta box")
    meta = {kind: (body, end) for kind, body, end in children}
    for kind, body, end in _boxes(data, *meta[b"iprp"]):
        if kind == b"ipco":
            if {k for k, _, _ in _boxes(data, body, end)} - _AVIF_PROPERTIES:
                raise ValueError("unsupported item property")
        elif kind != b"ipma":
            raise ValueError("unsupported item property box")
    types = _avif_item_types(data, *meta[b"iinf"])
    extents = _avif_item_extents(data, meta[b"iloc"][0], meta.get(b"idat"))
    regions = [(body, end) for kind, body, end in top if kind == b"mdat"]
    if b"idat" in meta:
        regions.append(meta[b"idat"])

    def inside_a_region(start, end):
        return any(low <= start and end <= high for low, high in regions)

    pictures = [e for item, found in extents.items() if types.get(item) in _AVIF_IMAGE_ITEMS for e in found]
    if not all(inside_a_region(*extent) for extent in pictures):
        raise ValueError("picture data outside the data boxes")
    for low, high in regions + [(body, end) for kind, body, end in top + children if kind in (b"free", b"skip")]:
        out[low:high] = bytes(high - low)
    for start, end in pictures:
        out[start:end] = data[start:end]
    for item, found in extents.items():
        if types.get(item) != b"Exif":
            continue
        if len(found) != 1 or not inside_a_region(*found[0]):
            raise ValueError("unsupported EXIF item")
        start, end = found[0]
        if any(start < high and low < end for low, high in pictures):
            raise ValueError("EXIF item overlaps picture data")
        payload = data[start:end]
        header = struct.unpack_from(">I", payload)[0]
        prefix, tiff = payload[4 : 4 + header], payload[4 + header :]
        cleaned = _clean_exif(tiff)
        if prefix in (b"", b"Exif\x00\x00") and cleaned == tiff:
            out[start:end] = payload
            continue
        # The EXIF item must stay a valid block, in the same space, or the decoder rejects the file
        block = bytes(4) + (cleaned or _EMPTY_TIFF)
        if len(block) > end - start:
            raise ValueError("cannot rewrite the EXIF item")
        out[start:end] = block.ljust(end - start, b"\x00")
    return bytes(out)


def remove_location(data):
    """Return the image file without anything that could hold a location, or None if that cannot be guaranteed."""
    if data.startswith(b"\xff\xd8"):
        clean = _clean_jpeg
    elif data.startswith(_PNG_SIGNATURE):
        clean = _clean_png
    elif data.startswith((b"GIF87a", b"GIF89a")):
        clean = _clean_gif
    elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        clean = _clean_webp
    elif data[4:8] == b"ftyp":
        clean = _clean_avif
    else:
        return None
    try:
        return clean(data)
    except (ValueError, IndexError, KeyError, struct.error):
        return None


def _write_replacing(path, data):
    """Write a new file and move it over path, so a link at path is replaced and never written through."""
    temporary = path + TEMPORARY_SUFFIX
    if os.path.lexists(temporary):
        os.remove(temporary)
    try:
        with open(temporary, "xb") as f:
            f.write(data)
        os.replace(temporary, path)
    finally:
        if os.path.lexists(temporary):
            os.remove(temporary)


def _opens(data):
    try:
        with Image.open(io.BytesIO(data)):
            return True
    except Exception:
        return False


def copy_without_location(src, dst):
    """Publish a copy of an image without location data.

    Returns False if that cannot be guaranteed. In that case, and on any error, dst does not exist afterwards.
    """
    written = False
    try:
        with open(src, "rb") as f:
            cleaned = remove_location(f.read())
        if cleaned is not None and _opens(cleaned):
            _write_replacing(dst, cleaned)
            written = True
    finally:
        if not written and os.path.lexists(dst):
            os.remove(dst)
    return written


def scrub_file(path):
    """Remove location data from a published file. Returns False, leaving the file, if that cannot be guaranteed."""
    try:
        with open(path, "rb") as f:
            data = f.read()
        cleaned = remove_location(data)
        if cleaned is None:
            return False
        if cleaned != data:
            _write_replacing(path, cleaned)
    except OSError:
        return False
    return True
