"""Resizing and watermarking photos."""

from PIL import Image


def calculate_new_size(input_size, desired_size):
    if input_size[0] <= desired_size[0]:
        return input_size
    reduction_factor = input_size[0] / desired_size[0]
    return int(input_size[0] / reduction_factor), int(input_size[1] / reduction_factor)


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
