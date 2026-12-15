"""AVIF: blank every byte that is not picture data, keeping all offsets, and clean the EXIF item."""

import struct

from .exif import EMPTY_TIFF, clean_exif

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


def _meta_children(data, top):
    """The boxes inside the single meta box, after checking that the file has only boxes this code knows."""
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
    return children


def _check_properties(data, iprp):
    """Refuse an item property box that holds a property this code does not know."""
    for kind, body, end in _boxes(data, *iprp):
        if kind == b"ipco":
            if {k for k, _, _ in _boxes(data, body, end)} - _AVIF_PROPERTIES:
                raise ValueError("unsupported item property")
        elif kind != b"ipma":
            raise ValueError("unsupported item property box")


def _inside(regions, start, end):
    return any(low <= start and end <= high for low, high in regions)


def _rewrite_exif_item(data, out, found, regions, pictures):
    """Replace an EXIF item in out by its cleaned block. The item keeps its place and size."""
    if len(found) != 1 or not _inside(regions, *found[0]):
        raise ValueError("unsupported EXIF item")
    start, end = found[0]
    if any(start < high and low < end for low, high in pictures):
        raise ValueError("EXIF item overlaps picture data")
    payload = data[start:end]
    header = struct.unpack_from(">I", payload)[0]
    prefix, tiff = payload[4 : 4 + header], payload[4 + header :]
    cleaned = clean_exif(tiff)
    if prefix in (b"", b"Exif\x00\x00") and cleaned == tiff:
        out[start:end] = payload
        return
    # The EXIF item must stay a valid block, in the same space, or the decoder rejects the file
    block = bytes(4) + (cleaned or EMPTY_TIFF)
    if len(block) > end - start:
        raise ValueError("cannot rewrite the EXIF item")
    out[start:end] = block.ljust(end - start, b"\x00")


def clean(data):
    """Blank every byte of item data that is not picture data, keeping all offsets.

    Image sequences (moov) and files with unknown boxes or properties are refused.
    """
    out = bytearray(data)
    top = list(_boxes(data, 0, len(data)))
    children = _meta_children(data, top)
    meta = {kind: (body, end) for kind, body, end in children}
    _check_properties(data, meta[b"iprp"])
    types = _avif_item_types(data, *meta[b"iinf"])
    extents = _avif_item_extents(data, meta[b"iloc"][0], meta.get(b"idat"))
    regions = [(body, end) for kind, body, end in top if kind == b"mdat"]
    if b"idat" in meta:
        regions.append(meta[b"idat"])

    pictures = [e for item, found in extents.items() if types.get(item) in _AVIF_IMAGE_ITEMS for e in found]
    if not all(_inside(regions, *extent) for extent in pictures):
        raise ValueError("picture data outside the data boxes")
    for low, high in regions + [(body, end) for kind, body, end in top + children if kind in (b"free", b"skip")]:
        out[low:high] = bytes(high - low)
    for start, end in pictures:
        out[start:end] = data[start:end]
    for item, found in extents.items():
        if types.get(item) == b"Exif":
            _rewrite_exif_item(data, out, found, regions, pictures)
    return bytes(out)
