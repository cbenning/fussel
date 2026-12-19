"""
Remove location data from published image files.

Nothing here searches for GPS fields. Each file is rebuilt from an allow-list: the parts needed to
show the picture, plus a short list of EXIF camera tags. XMP, IPTC, comments, maker notes, extra
pictures, trailing data and anything unrecognised are left out, so a location cannot get through in
a form this code does not know about. A file that cannot be parsed is reported as unsafe and must not
be published. Image data is copied as it is, never re-encoded.
"""

from .files import TEMPORARY_SUFFIX as TEMPORARY_SUFFIX
from .files import copy_without_location as copy_without_location
from .files import scrub_file as scrub_file
from .location import remove_location as remove_location
from .motion import extract_motion as extract_motion
