"""Pick the cleaner for an image file's format."""

import struct

from . import avif, gif, jpeg, png, webp


def remove_location(data):
    """Return the image file without anything that could hold a location, or None if that cannot be guaranteed."""
    if data.startswith(b"\xff\xd8"):
        clean = jpeg.clean
    elif data.startswith(png.SIGNATURE):
        clean = png.clean
    elif data.startswith((b"GIF87a", b"GIF89a")):
        clean = gif.clean
    elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        clean = webp.clean
    elif data[4:8] == b"ftyp":
        clean = avif.clean
    else:
        return None
    try:
        return clean(data)
    except (ValueError, IndexError, KeyError, struct.error):
        return None
