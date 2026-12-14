import os
import re
from urllib.parse import quote

from PIL import Image
from slugify import slugify

from .config import Config

# Smallest face box, in pixels, used when cropping a person's thumbnail
MIN_FACE_SIDE = 16


def is_supported_album(path):
    folder_name = os.path.basename(path)
    return not folder_name.startswith(".") and os.path.isdir(path)


def extract_extension(path):
    return os.path.splitext(path)[1].lower()


def is_supported_photo(path):
    ext = extract_extension(path)
    return ext in Config.instance().supported_extensions


# "https://host:port" or "//host" at the start of a URL
URL_ORIGIN = re.compile(r"^(?:[a-zA-Z][a-zA-Z0-9+.-]*:)?//[^/]*")


def quote_url(url):
    """URL-encode a URL built from site.http_root.

    http_root may be a path ("/my/album/") or a full URL ("https://example.com/my/album/"). The
    scheme and host are kept as they are and only the path after them is encoded.
    """
    match = URL_ORIGIN.match(url)
    origin = match.group(0) if match else ""
    # Repeated slashes in the path would be a different key on some hosts, as normpath used to clean them up
    return origin + quote(re.sub("/{2,}", "/", url[len(origin) :]))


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
    # A face box only a few pixels across would otherwise grow into a full-width strip 1 px high
    min_side = min(MIN_FACE_SIDE, input_size[0], input_size[1])
    w = max(int(input_size[0] * float(face_size[0])), min_side)
    h = max(int(input_size[1] * float(face_size[1])), min_side)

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
        # An RGB profile still fits the RGBA result. A CMYK or greyscale profile does not, so drop it
        icc_profile = opened_image.info.get("icc_profile") if opened_image.mode in ("RGB", "RGBA", "P") else None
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
    composed.save(base_image_path, format=image_format, icc_profile=icc_profile)


def pick_album_thumbnail(album_photos):
    if len(album_photos) > 0:
        return album_photos[0].thumb
    return ""
