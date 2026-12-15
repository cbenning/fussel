"""Resizing and watermarking photos."""

from PIL import Image


def calculate_new_size(input_size, desired_size):
    """The (width, height) to resize a photo to: as wide as asked, with the height following its aspect ratio.

    Only the width of desired_size is used. A photo that is not wider than that keeps its size.
    """
    width, height = input_size
    desired_width = desired_size[0]
    if width <= desired_width:
        return input_size
    # Whole-number arithmetic: dividing floats can land just under the width and truncate to one pixel less
    return desired_width, height * desired_width // width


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
