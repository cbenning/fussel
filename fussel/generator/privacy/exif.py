"""Rebuild an EXIF (TIFF) block from an allow-list of tags. JPEG, PNG, WebP and AVIF carry one."""

import struct

from PIL.ExifTags import Base

# EXIF (TIFF) field types
_TIFF_TYPE_SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8, 13: 4}
_TEXT = (2,)
_NUMBER = (1, 3, 4, 5, 8, 9, 10, 11, 12)
_VERSION = (7,)
_EXIF_IFD_POINTER = Base.ExifOffset

# Tags kept from the base IFD: make, model, orientation, resolution, software, date, artist, YCbCr positioning, copyright
_BASE_TAGS = {
    **dict.fromkeys((Base.Make, Base.Model, Base.Software, Base.DateTime, Base.Artist, Base.Copyright), _TEXT),
    **dict.fromkeys(
        (Base.Orientation, Base.XResolution, Base.YResolution, Base.ResolutionUnit, Base.YCbCrPositioning), _NUMBER
    ),
    _EXIF_IFD_POINTER: (4, 13),
}
# Tags kept from the Exif sub-IFD: versions, dates, lens and shot settings. No maker note and no user comment.
_SHOT_TAGS = {
    **dict.fromkeys(
        (
            Base.DateTimeOriginal,
            Base.DateTimeDigitized,
            Base.SubsecTime,
            Base.SubsecTimeOriginal,
            Base.SubsecTimeDigitized,
            Base.LensMake,
            Base.LensModel,
        ),
        _TEXT,
    ),
    **dict.fromkeys((Base.ExifVersion, Base.ComponentsConfiguration, Base.FlashPixVersion), _VERSION),
    **dict.fromkeys(
        (
            Base.ExposureTime,
            Base.FNumber,
            Base.ExposureProgram,
            Base.ISOSpeedRatings,
            Base.SensitivityType,
            Base.ShutterSpeedValue,
            Base.ApertureValue,
            Base.BrightnessValue,
            Base.ExposureBiasValue,
            Base.MaxApertureValue,
            Base.SubjectDistance,
            Base.MeteringMode,
            Base.LightSource,
            Base.Flash,
            Base.FocalLength,
            Base.ColorSpace,
            Base.ExifImageWidth,
            Base.ExifImageHeight,
            Base.SensingMethod,
            Base.CustomRendered,
            Base.ExposureMode,
            Base.WhiteBalance,
            Base.DigitalZoomRatio,
            Base.FocalLengthIn35mmFilm,
            Base.SceneCaptureType,
            Base.GainControl,
            Base.Contrast,
            Base.Saturation,
            Base.Sharpness,
            Base.LensSpecification,
        ),
        _NUMBER,
    ),
}
# A TIFF block with no entries, for containers that must keep an EXIF block
EMPTY_TIFF = b"II*\x00\x08\x00\x00\x00\x00\x00\x00\x00\x00\x00"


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


def clean_exif(tiff):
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
