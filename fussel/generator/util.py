import os
import re
import shutil
import struct
import zlib

from PIL import Image, JpegImagePlugin
from PIL.ExifTags import IFD
from slugify import slugify

from .config import Config


def is_supported_album(path):
    folder_name = os.path.basename(path)
    return not folder_name.startswith(".") and os.path.isdir(path)


def extract_extension(path):
    return os.path.splitext(path)[1].lower()


def is_supported_photo(path):
    ext = extract_extension(path)
    return ext in Config.instance().supported_extensions


def find_unique_slug(slugs, lock, name):

    slug = slugify(name, allow_unicode=False, max_length=0, word_boundary=True, separator="-", save_order=True)
    if not slug:
        # Names with nothing to transliterate (only emoji or symbols) would otherwise get an
        # empty slug, which puts their files in the parent folder and breaks their URLs
        slug = "untitled"
    lock.acquire()
    try:
        if slug not in slugs:
            slugs.add(slug)
            return slug
        count = 1
        while True:
            new_slug = slug + "-" + str(count)
            if new_slug not in slugs:
                slug = new_slug
                break
            count += 1

        slugs.add(slug)
        return slug
    finally:
        lock.release()


def calculate_new_size(input_size, desired_size):
    if input_size[0] <= desired_size[0]:
        return input_size
    reduction_factor = input_size[0] / desired_size[0]
    return int(input_size[0] / reduction_factor), int(input_size[1] / reduction_factor)


def increase_w(left, top, right, bottom, w, h, target_ratio):
    # print("increase width")
    f_l = left
    f_r = right
    f_w = f_r - f_l
    f_h = bottom - top
    next_step_ratio = float((f_w + 1) / f_h)
    # print("%d/%d = %f = %f" % (f_w, f_h, next_step_ratio, target_ratio))
    while next_step_ratio < target_ratio and f_l - 1 > 0 and f_r + 1 < w:
        f_l -= 1
        f_r += 1
        f_w = f_r - f_l
        next_step_ratio = float((f_w + 1) / f_h)
        # print("%d/%d = %f = %f" % (f_w, f_h, next_step_ratio, target_ratio))
    return (f_l, top, f_r, bottom)


def increase_h(left, top, right, bottom, w, h, target_ratio):
    # print("increase height")
    f_t = top
    f_b = bottom
    f_w = right - left
    f_h = f_b - f_t
    next_step_ratio = float((f_w + 1) / f_h)
    # print("%d/%d = %f = %f" % (f_w, f_h, next_step_ratio, target_ratio))
    while next_step_ratio > target_ratio and f_t - 1 > 0 and f_b + 1 < h:
        f_t -= 1
        f_b += 1
        f_h = f_b - f_t  # Recalculate height (f_w stays constant as width doesn't change)
        next_step_ratio = float((f_w + 1) / f_h)
        # print("%d/%d = %f = %f" % (f_w, f_h, next_step_ratio, target_ratio))
    return (left, f_t, right, f_b)


def increase_size(left, top, right, bottom, w, h, target_ratio):
    # print("increase size")
    f_t = top
    f_b = bottom
    f_l = left
    f_r = right
    f_w = f_r - f_l
    original_f_w = f_r - f_l
    next_step_ratio = float((f_w + 1) / original_f_w)
    while next_step_ratio < target_ratio and f_t - 1 > 0 and f_b + 1 < h and f_l - 1 > 0 and f_r + 1 < w:
        f_t -= 1
        f_b += 1
        f_l -= 1
        f_r += 1
        f_w = f_r - f_l
        next_step_ratio = float((f_w + 1) / original_f_w)
        # print("%d/%d = %f = %f" % (f_w, f_h, float((f_w + 1) / original_f_w), target_ratio))
    return (f_l, f_t, f_r, f_b)


def calculate_face_crop_dimensions(input_size, face_size, face_position):

    target_ratio = float(4 / 3)
    target_upsize_ratio = float(2.5)

    x = int(input_size[0] * float(face_position[0]))
    y = int(input_size[1] * float(face_position[1]))
    w = int(input_size[0] * float(face_size[0]))
    h = int(input_size[1] * float(face_size[1]))

    left = x - int(w / 2) + 1
    right = x + int(w / 2) - 1
    top = y - int(h / 2) + 1
    bottom = y + int(h / 2) - 1

    # try to increase
    current_ratio = float((right - left + 1) / (bottom - top + 1))
    if current_ratio < target_ratio:  # horizontal expansion needed
        left, top, right, bottom = increase_w(left, top, right, bottom, input_size[0], input_size[1], target_ratio)
    elif current_ratio > target_ratio:  # vertical expansion needed
        left, top, right, bottom = increase_h(left, top, right, bottom, input_size[0], input_size[1], target_ratio)

    # attempt to expand photo
    left, top, right, bottom = increase_size(
        left, top, right, bottom, input_size[0], input_size[1], target_upsize_ratio
    )

    # Clamp to image boundaries to avoid negative values
    if left < 0:
        right = right - left  # Adjust right to maintain width
        left = 0
    if top < 0:
        bottom = bottom - top  # Adjust bottom to maintain height
        top = 0
    if right >= input_size[0]:
        left = left - (right - input_size[0] + 1)  # Adjust left to maintain width
        right = input_size[0] - 1
    if bottom >= input_size[1]:
        top = top - (bottom - input_size[1] + 1)  # Adjust top to maintain height
        bottom = input_size[1] - 1

    # Final clamp to ensure we're within bounds
    left = max(0, min(left, input_size[0] - 1))
    top = max(0, min(top, input_size[1] - 1))
    right = max(left + 1, min(right, input_size[0] - 1))
    bottom = max(top + 1, min(bottom, input_size[1] - 1))

    return left, top, right, bottom


def apply_watermark(base_image_path, watermark_image, watermark_ratio):
    """Draw the watermark in the bottom-right corner of the image file, in place.

    Images too small to hold a watermark at least one pixel wide and high are left unchanged.
    """
    with Image.open(base_image_path) as opened_image:
        image_format = opened_image.format
        width, height = opened_image.size
        orig_watermark_width, orig_watermark_height = watermark_image.size
        watermark_width = int(width * watermark_ratio)
        watermark_height = int(watermark_width / orig_watermark_width * orig_watermark_height)
        if watermark_width < 1 or watermark_height < 1:
            return

        # Composite in RGBA, so greyscale, palette and CMYK images and watermarks without alpha all work
        composed = opened_image.convert("RGBA")
        watermark = watermark_image.convert("RGBA").resize((watermark_width, watermark_height))
        composed.alpha_composite(watermark, dest=(width - watermark_width, height - watermark_height))

    # JPEG cannot store an alpha channel
    if image_format in ("JPEG", "MPO"):
        composed = composed.convert("RGB")
    composed.save(base_image_path, format=image_format)


# Bytes per value for each TIFF field type, used to find GPS values stored outside their IFD entry
_TIFF_TYPE_SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8, 13: 4}
# GPS fields in XMP, as attributes (exif:GPSLatitude="...") or elements (<exif:GPSLatitude>...</exif:GPSLatitude>)
_XMP_GPS_ATTRIBUTE = re.compile(rb"""[\w.-]+:GPS\w*\s*=\s*(["'])(.*?)\1""", re.S)
_XMP_GPS_ELEMENT = re.compile(rb"<([\w.-]+:GPS\w*)\b[^>]*>(.*?)</\1\s*>", re.S)


def _xmp_packet(im):
    xmp = im.info.get("xmp") or im.info.get("XML:com.adobe.xmp")
    return xmp.encode("utf-8") if isinstance(xmp, str) else xmp


def _blank_xmp_gps(xmp):
    """Return the XMP packet with every GPS value replaced by spaces of the same length."""

    def blank(match):
        start, end = match.span(2)
        return match.group(0)[: start - match.start()] + b" " * (end - start) + match.group(0)[end - match.start() :]

    return _XMP_GPS_ELEMENT.sub(blank, _XMP_GPS_ATTRIBUTE.sub(blank, xmp))


def _blank_gps_ifd(tiff):
    """Return the EXIF (TIFF) block with its GPS IFD emptied and the GPS values zeroed.

    The block keeps its length and every other offset, so it can replace the original bytes in
    any file format without re-encoding the image or moving other metadata such as maker notes.
    """
    endian = "<" if tiff[:2] == b"II" else ">"
    out = bytearray(tiff)

    def u16(pos):
        return struct.unpack_from(endian + "H", tiff, pos)[0]

    def u32(pos):
        return struct.unpack_from(endian + "I", tiff, pos)[0]

    ifd0 = u32(4)
    for i in range(u16(ifd0)):
        entry = ifd0 + 2 + 12 * i
        if u16(entry) != IFD.GPSInfo:
            continue
        gps = u32(entry + 8)
        for j in range(u16(gps)):
            field = gps + 2 + 12 * j
            size = _TIFF_TYPE_SIZES.get(u16(field + 2), 1) * u32(field + 4)
            if size > 4:
                offset = u32(field + 8)
                out[offset : offset + size] = bytes(len(out[offset : offset + size]))
            out[field : field + 12] = bytes(12)
        # No entries left, and the next-IFD pointer that now follows the count is zero
        out[gps : gps + 2] = bytes(2)
    return bytes(out)


def _fix_png_crcs(data):
    """Recompute every chunk checksum of a PNG file."""
    out = bytearray(data)
    pos = 8
    while pos + 12 <= len(out):
        length = struct.unpack_from(">I", out, pos)[0]
        end = pos + 8 + length
        struct.pack_into(">I", out, end, zlib.crc32(out[pos + 4 : end]))
        pos = end + 4
    return bytes(out)


def has_gps(path):
    """Return True if the image file has a GPS location in its EXIF or XMP. An unreadable file has none."""
    try:
        with Image.open(path) as im:
            xmp = _xmp_packet(im)
            return bool(im.getexif().get_ifd(IFD.GPSInfo)) or bool(xmp and _blank_xmp_gps(xmp) != xmp)
    except OSError:
        return False


def copy_without_gps(src, dst):
    """Copy an original photo for download, without its GPS location.

    GPS is removed from EXIF and XMP. A JPEG is re-saved with its own quantization tables, so the
    picture does not visibly change. Other formats are patched byte for byte and not re-encoded.
    Returns False, and writes nothing, if the location cannot be removed safely.
    """
    if not has_gps(src):
        shutil.copyfile(src, dst)
        return True

    with Image.open(src) as im:
        exif = im.getexif()
        has_exif_gps = bool(exif.get_ifd(IFD.GPSInfo))
        xmp = _xmp_packet(im)
        if im.format in ("JPEG", "MPO"):
            exif.pop(IFD.GPSInfo, None)
            # "keep" only accepts format JPEG, so pass what it would use for an MPO (multi-picture JPEG)
            if im.format == "JPEG":
                keep = {"quality": "keep"}
            else:
                keep = {"qtables": im.quantization, "subsampling": JpegImagePlugin.get_sampling(im)}
            im.save(
                dst,
                format="JPEG",
                exif=exif,
                icc_profile=im.info.get("icc_profile"),
                xmp=_blank_xmp_gps(xmp) if xmp else None,
                **keep,
            )
            return True
        raw_exif = im.info.get("exif") or b""

    replacements = []
    if has_exif_gps:
        tiff_start = min((i for i in (raw_exif.find(b"II*\x00"), raw_exif.find(b"MM\x00*")) if i >= 0), default=-1)
        if tiff_start < 0:
            return False
        tiff = raw_exif[tiff_start:]
        replacements.append((tiff, _blank_gps_ifd(tiff)))
    if xmp:
        replacements.append((xmp, _blank_xmp_gps(xmp)))

    with open(src, "rb") as f:
        data = f.read()
    for old, new in replacements:
        if old == new:
            continue
        # Patch only metadata found exactly once as stored, e.g. not compressed PNG text
        if data.count(old) != 1:
            return False
        data = data.replace(old, new)
    if data.startswith(b"\x89PNG"):
        data = _fix_png_crcs(data)
    with open(dst, "wb") as f:
        f.write(data)
    return True


def pick_album_thumbnail(album_photos):
    if len(album_photos) > 0:
        return album_photos[0].thumb
    return ""
