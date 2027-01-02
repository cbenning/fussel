"""Read photo metadata: EXIF tags, GPS location and XMP packets.

Helpers with no dependence on the gallery state. The generator turns what they return into
`Photo` fields and face tags.
"""

import math
from contextlib import contextmanager
from datetime import datetime

from bs4 import BeautifulSoup, FeatureNotFound, ParserRejectedMarkup
from PIL.ExifTags import GPS, IFD, Base
from rich import print
from rich.markup import escape

# DateTimeOriginal, DateTimeDigitized, DateTime, in order of preference
EXIF_DATE_TAGS = (Base.DateTimeOriginal, Base.DateTimeDigitized, Base.DateTime)
XMP_MARKER = "http://ns.adobe.com/xap/1.0/"
XMP_DATE_FIELDS = [
    "photoshop:DateCreated",
    "DateCreated",
    "xmp:CreateDate",
    "CreateDate",
    "exif:DateTimeOriginal",
    "DateTimeOriginal",
    "xmp:ModifyDate",
    "ModifyDate",
    "xmp:MetadataDate",
    "MetadataDate",
    "dc:date",
    "date",
]

EXPOSURE_PROGRAMS = {
    0: "Not defined",
    1: "Manual",
    2: "Normal",
    3: "Aperture priority",
    4: "Shutter priority",
    5: "Creative",
    6: "Action",
    7: "Portrait",
    8: "Landscape",
}
METERING_MODES = {
    0: "Unknown",
    1: "Average",
    2: "Center-weighted",
    3: "Spot",
    4: "Multi-spot",
    5: "Multi-segment",
    6: "Partial",
}
FLASH_VALUES = {
    0x00: "No flash",
    0x01: "Flash fired",
    0x05: "Flash fired, no return",
    0x07: "Flash fired, return",
    0x09: "Flash on, compulsory",
    0x10: "Flash off",
    0x18: "Flash off, auto",
    0x19: "Flash auto",
    0x1D: "Flash auto, no return",
    0x1F: "Flash auto, return",
    0x20: "No flash function",
    0x41: "Flash fired, red-eye",
    0x45: "Flash fired, red-eye, no return",
    0x47: "Flash fired, red-eye, return",
}
CAMERA_FIELDS = (
    (Base.Make, "make"),
    (Base.Model, "model"),
    (Base.LensModel, "lens"),
    (Base.Software, "software"),
)
RIGHTS_FIELDS = ((Base.Artist, "artist"), (Base.Copyright, "copyright"))


@contextmanager
def reading_metadata(photo, section):
    """Skip missing or malformed metadata quietly, but report unexpected failures without losing the photo."""
    try:
        yield
    except (ValueError, TypeError, KeyError, OSError, OverflowError, ParserRejectedMarkup):
        pass
    except Exception as exc:
        print(
            f"[yellow]Could not read {section}[/yellow] from [magenta]{escape(str(photo))}[/magenta]: "
            f"[red]{type(exc).__name__}: {escape(str(exc))}[/red]"
        )


def iter_xmp_packets(im):
    """Yield each XMP packet embedded in an open image, as a str.

    JPEG keeps XMP in APP1 segments (``im.applist``). Other formats expose it
    through ``im.info``: ``xmp`` (WebP, AVIF, TIFF) or ``XML:com.adobe.xmp``
    (PNG). Formats without XMP (GIF) yield nothing.
    """
    if hasattr(im, "applist"):
        for segment, content in im.applist:
            if segment != "APP1":
                continue
            # Content is either \x00<marker>\x00<body> or <marker>\x00<body>
            parts = content.split(b"\x00", 2)
            if len(parts) >= 3:
                marker, body = parts[1], parts[2]
            elif len(parts) == 2:
                marker, body = parts[0], parts[1]
            else:
                continue
            if marker.decode("utf-8", errors="ignore") != XMP_MARKER:
                continue
            try:
                yield body.decode("utf-8")
            except UnicodeDecodeError:
                continue
        return

    for key in ("xmp", "XML:com.adobe.xmp"):
        packet = im.info.get(key)
        if isinstance(packet, bytes):
            try:
                packet = packet.decode("utf-8")
            except UnicodeDecodeError:
                continue
        if isinstance(packet, str) and packet:
            yield packet


def parse_xmp_soup(packet):
    """Parse an XMP packet into a BeautifulSoup tree."""
    try:
        soup = BeautifulSoup(packet, "xml")
    except (FeatureNotFound, ParserRejectedMarkup):
        # lxml is not a dependency, so this is the usual path
        import warnings

        from bs4 import XMLParsedAsHTMLWarning

        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)
            soup = BeautifulSoup(packet, "html.parser")
    return soup


def parse_xmp(packet):
    """Parse an XMP packet and return its rdf:Description elements."""
    soup = parse_xmp_soup(packet)
    return soup.find_all("rdf:description") or soup.find_all("description")


def is_valid_face_area(w, h, x, y):
    """True for an MWG face area in normalized coordinates: a centre inside the image and a non-zero size."""
    try:
        w, h, x, y = (float(value) for value in (w, h, x, y))
    except (TypeError, ValueError):
        return False
    if not all(math.isfinite(value) for value in (w, h, x, y)):
        return False
    return 0 < w <= 1 and 0 < h <= 1 and 0 <= x <= 1 and 0 <= y <= 1


# Where each EXIF orientation takes a point of the stored picture, in fractions of its size
_UPRIGHT_POINT = {
    2: lambda x, y: (1 - x, y),
    3: lambda x, y: (1 - x, 1 - y),
    4: lambda x, y: (x, 1 - y),
    5: lambda x, y: (y, x),
    6: lambda x, y: (1 - y, x),
    7: lambda x, y: (1 - y, 1 - x),
    8: lambda x, y: (y, 1 - x),
}
# The orientations that turn the picture a quarter circle, swapping its width and height
QUARTER_TURNS = (5, 6, 7, 8)


def upright_face_area(w, h, x, y, orientation):
    """The (w, h, x, y) of a face area on the stored picture, as it lies once the picture is turned upright."""
    if orientation not in _UPRIGHT_POINT:
        return w, h, x, y
    x, y = _UPRIGHT_POINT[orientation](float(x), float(y))
    if orientation in QUARTER_TURNS:
        w, h = h, w
    return str(w), str(h), str(x), str(y)


def applied_to_size(soup):
    """The (width, height) that MWG regions say they were written against, or None."""
    dimensions = soup.find("mwg-rs:appliedtodimensions") or soup.find("appliedtodimensions")
    if not dimensions:
        return None
    size = []
    for field in ("w", "h"):
        value = dimensions.get(f"stdim:{field}")
        if not value:
            child = dimensions.find(f"stdim:{field}")
            value = child.get_text() if child else ""
        try:
            size.append(float(value))
        except ValueError:
            return None
    return tuple(size)


def region_field(element, field):
    """Read an MWG region field (e.g. "name") given as an attribute or a child element."""
    value = element.get(f"mwg-rs:{field}") or element.get(field)
    if not value:
        child = element.find(f"mwg-rs:{field}", recursive=False) or element.find(field, recursive=False)
        value = child.get_text() if child else ""
    return value.strip()


def _format_exposure(seconds):
    """Show a shutter speed the way cameras do: 1/250s for fast ones, 0.8s for slow ones."""
    if seconds <= 0:
        return None
    if seconds < 1:
        # A fraction of a second only reads as 1/N when N is a whole number, so 0.8s is not "1/1s"
        denominator = round(1 / seconds)
        if denominator >= 2 and abs(1 / seconds - denominator) <= 0.03 * denominator:
            return f"1/{denominator}s"
    return f"{seconds:.1f}s"


def exif_with_sub_ifd(base_exif):
    """All the tags of an image's EXIF as one dict. Shot settings, lens and dates are in the Exif sub-IFD."""
    exif = dict(base_exif)
    exif.update(base_exif.get_ifd(IFD.Exif))
    return exif


def _exif_text(value):
    """A text tag without surrounding spaces, or None when it is missing, empty or not text."""
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _exif_number(value):
    """A tag value as a float, or None when it is missing or not a number."""
    try:
        return float(value)
    except (ValueError, TypeError, OverflowError, ZeroDivisionError):
        return None


def _text_fields(exif, fields):
    """{name: text} for each (tag, name) in fields whose tag holds text."""
    found = {}
    for tag_id, name in fields:
        text = _exif_text(exif.get(tag_id))
        if text:
            found[name] = text
    return found


def camera_info(exif):
    return _text_fields(exif, CAMERA_FIELDS)


def rights_info(exif):
    return _text_fields(exif, RIGHTS_FIELDS)


def shot_info(exif):
    shot = {}

    exposure_time = _exif_number(exif.get(Base.ExposureTime))
    if exposure_time is not None:
        try:
            exposure = _format_exposure(exposure_time)
        except OverflowError:  # a speed too close to zero to turn into a fraction
            exposure = None
        if exposure:
            shot["exposure"] = exposure

    f_number = _exif_number(exif.get(Base.FNumber))
    if f_number is not None:
        shot["aperture"] = f"f/{f_number:.1f}"

    iso = exif.get(Base.ISOSpeedRatings)
    if iso is not None:
        shot["iso"] = str(iso)

    focal_length = _exif_number(exif.get(Base.FocalLength))
    if focal_length is not None:
        shot["focal_length"] = f"{focal_length:.0f}mm"

    program = exif.get(Base.ExposureProgram)
    if program is not None:
        shot["exposure_program"] = EXPOSURE_PROGRAMS.get(program, str(program))

    bias = _exif_number(exif.get(Base.ExposureBiasValue))
    if bias is not None:
        shot["exposure_compensation"] = f"{bias:+.1f} EV"

    metering = exif.get(Base.MeteringMode)
    if metering is not None:
        shot["metering_mode"] = METERING_MODES.get(metering, str(metering))

    white_balance = exif.get(Base.WhiteBalance)
    if white_balance is not None:
        shot["white_balance"] = "Auto" if white_balance == 0 else "Manual"

    flash = exif.get(Base.Flash)
    if flash is not None:
        shot["flash"] = FLASH_VALUES.get(flash, f"0x{flash:02x}")

    return shot


def image_info(exif):
    color_space = exif.get(Base.ColorSpace)
    if color_space is None:
        return {}
    if color_space == 1:
        return {"color_space": "sRGB"}
    if color_space == 65535:
        return {"color_space": "Uncalibrated"}
    return {"color_space": str(color_space)}


def _degrees(dms, ref):
    """Degrees, minutes and seconds as signed decimal degrees: south and west are negative."""
    decimal = float(dms[0]) + float(dms[1]) / 60 + float(dms[2]) / 3600
    return -decimal if ref in ("S", "W") else decimal


def gps_info(base_exif):
    """Latitude, longitude and altitude as text. Empty when there is no usable location."""
    gps = {}
    try:
        gps_ifd = base_exif.get_ifd(IFD.GPSInfo)
        if not gps_ifd:
            return gps
        lat_ref = gps_ifd.get(GPS.GPSLatitudeRef)
        lat = gps_ifd.get(GPS.GPSLatitude)
        lon_ref = gps_ifd.get(GPS.GPSLongitudeRef)
        lon = gps_ifd.get(GPS.GPSLongitude)
        alt_ref = gps_ifd.get(GPS.GPSAltitudeRef)
        alt = gps_ifd.get(GPS.GPSAltitude)

        if lat and lon and lat_ref and lon_ref:
            lat_dec = _degrees(lat, lat_ref)
            lon_dec = _degrees(lon, lon_ref)
            gps["latitude"] = f"{abs(lat_dec):.6f}° {'N' if lat_dec >= 0 else 'S'}"
            gps["longitude"] = f"{abs(lon_dec):.6f}° {'E' if lon_dec >= 0 else 'W'}"

        if alt is not None:
            try:
                # GPSAltitudeRef is a BYTE: Pillow returns b"\x00" or b"\x01", both truthy
                below = alt_ref in (1, b"\x01")
                gps["altitude"] = f"{float(alt):.0f}m {'below' if below else 'above'} sea level"
            except (ValueError, TypeError, OverflowError, ZeroDivisionError):
                pass
    except (ValueError, TypeError, KeyError, IndexError, OSError, OverflowError, ZeroDivisionError):
        return {}
    return gps


def parse_xmp_date(value):
    """Parse an XMP date string to ISO format, or return None."""
    value = str(value).strip().replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(value).isoformat()
    except (ValueError, TypeError):
        pass
    for fmt in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y/%m/%d %H:%M:%S"):
        try:
            return datetime.strptime(value, fmt).isoformat()
        except (ValueError, TypeError):
            continue
    return None
