"""Publish an image without location data, or clean a published file in place."""

import io
import os

from PIL import Image

from .location import remove_location

# Suffix of files being written. A run that is interrupted can leave one behind; the sweep removes it.
TEMPORARY_SUFFIX = ".fussel-tmp"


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


def _decodes(data):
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
        if cleaned is not None and _decodes(cleaned):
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
