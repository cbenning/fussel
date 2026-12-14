#!/usr/bin/env python3

import json
import math
import os
import posixpath
import shutil
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import datetime
from multiprocessing import Pool
from threading import RLock
from urllib.parse import quote, unquote

from bs4 import BeautifulSoup
from PIL import Image, ImageFile, ImageOps, UnidentifiedImageError
from PIL.ExifTags import GPS, IFD, Base
from PIL.Image import registered_extensions
from rich import print
from rich.markup import escape

from .config import Config
from .people_manifest import write_people_manifest
from .privacy import copy_without_location, scrub_file
from .sweep import check_gallery_is_separate, remove_unpublished_originals, scrub_gallery
from .util import (
    apply_watermark,
    calculate_face_crop_dimensions,
    calculate_new_size,
    extract_extension,
    find_unique_slug,
    is_supported_album,
    is_supported_photo,
    pick_album_thumbnail,
    quote_url,
)

ImageFile.LOAD_TRUNCATED_IMAGES = True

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


def _iter_xmp_packets(im):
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


def _parse_xmp_soup(packet):
    """Parse an XMP packet into a BeautifulSoup tree."""
    try:
        soup = BeautifulSoup(packet, "xml")
    except Exception:
        # lxml is not a dependency, so this is the usual path
        import warnings

        from bs4 import XMLParsedAsHTMLWarning

        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)
            soup = BeautifulSoup(packet, "html.parser")
    return soup


def _parse_xmp(packet):
    """Parse an XMP packet and return its rdf:Description elements."""
    soup = _parse_xmp_soup(packet)
    return soup.find_all("rdf:description") or soup.find_all("description")


def _is_valid_face_area(w, h, x, y):
    """True for an MWG face area in normalized coordinates: a centre inside the image and a non-zero size."""
    try:
        w, h, x, y = (float(value) for value in (w, h, x, y))
    except (TypeError, ValueError):
        return False
    if not all(math.isfinite(value) for value in (w, h, x, y)):
        return False
    return 0 < w <= 1 and 0 < h <= 1 and 0 <= x <= 1 and 0 <= y <= 1


def _region_field(element, field):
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


def _parse_xmp_date(value):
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


class SimpleEncoder(json.JSONEncoder):
    def default(self, o):
        if hasattr(o, "json_dump_obj"):
            return o.json_dump_obj()
        return o.__dict__


class Site:
    _instance = None

    def __init__(self):
        raise RuntimeError("Call instance() instead")

    @classmethod
    def instance(cls):
        if cls._instance is None:
            cls._instance = cls.__new__(cls)
            cls._instance.__init()
        return cls._instance

    def __init(self):
        self.site_name = Config.instance().site_name
        self.people_enabled = Config.instance().people_enabled
        self.albums_enabled = Config.instance().albums_enabled
        self.photos_enabled = Config.instance().photos_enabled
        self.allow_download = Config.instance().allow_download


@dataclass
class FaceGeometry:
    w: str
    h: str
    x: str
    y: str


@dataclass
class Face:
    name: str
    geometry: FaceGeometry


class People:
    _instance = None

    def __init__(self):
        raise RuntimeError("Call instance() instead")

    @classmethod
    def instance(cls):
        if cls._instance is None:
            cls._instance = cls.__new__(cls)
            cls._instance.__init()
        return cls._instance

    def __init(self):
        self.people: dict = {}
        self.people_lock = RLock()
        self.slugs = set()
        self.slugs_lock = RLock()
        self.thumbnail_files: set = set()  # face thumbnails written in this run

    def json_dump_obj(self):
        r = {}
        for v in self.people.values():
            r[v.slug] = v
        return r

    def detect_faces(self, photo, original_src, largest_src, output_path, external_path):

        print(f"Searching in [magenta]{original_src}[/magenta]...")
        faces = self.extract_faces(original_src)

        # Store face data on the photo object
        photo.faces = []
        listed_people = set()  # a person tagged more than once in a photo lists the photo only once
        for face in faces:
            print(f" ------> Found: [cyan]{escape(face.name)}[/cyan]")

            if face.name not in self.people.keys():
                unique_person_slug = find_unique_slug(self.slugs, self.slugs_lock, face.name)

                self.people[face.name] = Person(face.name, unique_person_slug)

            person = self.people[face.name]
            if face.name not in listed_people:
                listed_people.add(face.name)
                person.photos.append(photo)

            # Store face data (name + slug + geometry) on photo
            photo.faces.append(
                {
                    "name": face.name,
                    "slug": person.slug,
                    "geometry": {
                        "x": float(face.geometry.x),
                        "y": float(face.geometry.y),
                        "w": float(face.geometry.w),
                        "h": float(face.geometry.h),
                    },
                }
            )

            if not person.has_thumbnail():
                try:
                    person.src = self._make_face_thumbnail(
                        face, person, photo, original_src, largest_src, output_path, external_path
                    )
                except Exception as e:
                    # The person keeps no thumbnail for now; a later photo of them can still provide one
                    print(
                        f"[yellow]Could not make a face thumbnail[/yellow] for [cyan]{escape(face.name)}[/cyan] "
                        f"from [magenta]{escape(str(largest_src))}[/magenta]: [red]{type(e).__name__}: {escape(str(e))}[/red]"
                    )

        return faces

    def _make_face_thumbnail(self, face, person, photo, original_src, largest_src, output_path, external_path):
        """Crop the face out of the largest resized image and return the thumbnail's URL."""
        with Image.open(largest_src) as im:
            face_size = face.geometry.w, face.geometry.h
            face_position = face.geometry.x, face.geometry.y
            # Named after the photo slug like the other generated images, never the original file name.
            # The face_ prefix keeps a person called "Original" or "600x400" from hitting another copy.
            new_face_photo = os.path.join(
                output_path,
                "face_%s_%s%s" % (person.slug, os.path.basename(photo.slug), extract_extension(original_src)),
            )
            box = calculate_face_crop_dimensions(im.size, face_size, face_position)
            im.crop(box).save(new_face_photo)
        self.thumbnail_files.add(new_face_photo)
        return "%s/%s" % (quote_url(external_path), quote(os.path.basename(new_face_photo)))

    def extract_faces(self, photo_path):
        """Extract face tags from image XMP metadata (MWG format).
        Handles variations in namespace prefixes and XML structure."""
        faces = []
        seen_faces = set()  # Track (name, x, y) to avoid duplicates

        with Image.open(photo_path) as im:
            for packet in _iter_xmp_packets(im):
                try:
                    soup = _parse_xmp_soup(packet)
                    # MWG regions come in two serializations: attributes on rdf:Description,
                    # or child elements inside rdf:li (rdf:parseType="Resource").
                    candidates = soup.find_all("rdf:description") or soup.find_all("description")
                    candidates += soup.find_all("rdf:li")
                    for desc in candidates:
                        desc_type = _region_field(desc, "type")
                        name = _region_field(desc, "name")

                        # Find areas (try both namespace formats and recursive search)
                        areas = desc.find_all("mwg-rs:area", recursive=False)
                        if not areas:
                            areas = desc.find_all("area", recursive=False)
                        if not areas:
                            areas = desc.find_all("mwg-rs:area")
                            if not areas:
                                areas = desc.find_all("area")

                        # Process Face regions, or untyped regions with a name and areas (some writers omit the type)
                        if desc_type == "Face" or (not desc_type and name and areas):
                            for area in areas:
                                # Get area attributes (try both namespace formats)
                                w = area.get("starea:w") or area.get("w") or ""
                                h = area.get("starea:h") or area.get("h") or ""
                                x = area.get("starea:x") or area.get("x") or ""
                                y = area.get("starea:y") or area.get("y") or ""

                                # Only add if we have valid coordinates and haven't seen this face before
                                if not _is_valid_face_area(w, h, x, y):
                                    print(
                                        f"[yellow]Ignoring face area[/yellow] of [cyan]{escape(name)}[/cyan] in "
                                        f"[magenta]{escape(str(photo_path))}[/magenta]: "
                                        f"w={escape(str(w))} h={escape(str(h))} x={escape(str(x))} y={escape(str(y))}"
                                    )
                                    continue
                                face_key = (name, x, y)
                                if face_key not in seen_faces:
                                    seen_faces.add(face_key)
                                    faces.append(Face(name=name, geometry=FaceGeometry(w=w, h=h, x=x, y=y)))
                except Exception:
                    # One bad packet must not break face detection for the photo
                    continue

        return faces


class Person:
    def __init__(self, name, slug):

        self.name = name
        self.slug = slug
        self.src = None
        self.photos: list = []

    def has_thumbnail(self):
        return self.src is not None


class Photo:
    def __init__(self, name, width, height, src, thumb, slug, srcSet, originalSrc=None, date=None):

        self.width = width
        self.height = height
        self.name = name
        self.src = src
        self.thumb = thumb
        self.srcSet = srcSet
        self.faces: list = []
        self.slug = slug
        self.originalSrc = originalSrc
        self.date = date
        self.exif = {}

    def json_dump_obj(self):
        # No originalSrc when there is no original to download
        return {k: v for k, v in self.__dict__.items() if not (k == "originalSrc" and v is None)}

    @classmethod
    def _extract_date(cls, photo, image=None):
        """Extract the capture date from a photo file, or from image, the same file already open.

        Tries EXIF, then XMP, then the file modification time. Returns an ISO-format
        date string, or None if nothing could be found.
        """
        date_str = None

        try:
            with nullcontext(image) if image is not None else Image.open(photo) as im:
                date_str = cls._exif_date(im) or cls._xmp_date(im)
        except Exception:
            pass

        if not date_str:
            try:
                date_str = datetime.fromtimestamp(os.path.getmtime(photo)).isoformat()
            except Exception:
                pass

        return date_str

    @staticmethod
    def _exif_date(im):
        """Return the capture date from EXIF (base IFD plus Exif sub-IFD), or None."""
        try:
            base_exif = im.getexif()
            if not base_exif:
                return None
            # DateTimeOriginal and DateTimeDigitized live in the Exif sub-IFD
            exif = dict(base_exif)
            exif.update(base_exif.get_ifd(IFD.Exif))
            for tag_id in EXIF_DATE_TAGS:
                value = exif.get(tag_id)
                if value and isinstance(value, str):
                    try:
                        return datetime.strptime(value, "%Y:%m:%d %H:%M:%S").isoformat()
                    except (ValueError, TypeError):
                        continue
        except Exception:
            pass
        return None

    @staticmethod
    def _xmp_date(im):
        """Return the capture date from embedded XMP, or None."""
        try:
            for packet in _iter_xmp_packets(im):
                for desc in _parse_xmp(packet):
                    # html.parser lowercases attribute names, so compare case-insensitively
                    attrs = {k.lower(): v for k, v in desc.attrs.items()}
                    for field in XMP_DATE_FIELDS:
                        value = attrs.get(field.lower()) or attrs.get(field.split(":")[-1].lower())
                        date_str = _parse_xmp_date(value) if value else None
                        if date_str:
                            return date_str
        except Exception:
            pass
        return None

    @classmethod
    def _extract_exif(cls, photo, image=None):
        """Extract camera and shot metadata from a photo's EXIF data. image is the same file already open."""
        result = {}

        exposure_programs = {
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
        metering_modes = {
            0: "Unknown",
            1: "Average",
            2: "Center-weighted",
            3: "Spot",
            4: "Multi-spot",
            5: "Multi-segment",
            6: "Partial",
        }
        flash_values = {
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

        try:
            with nullcontext(image) if image is not None else Image.open(photo) as im:
                if not hasattr(im, "getexif"):
                    return result
                base_exif = im.getexif()
                if not base_exif:
                    return result
                # Shot settings, lens and color space live in the Exif sub-IFD, not in the base IFD
                exif = dict(base_exif)
                exif.update(base_exif.get_ifd(IFD.Exif))

                # Camera
                camera = {}
                for tag_id, field in [
                    (Base.Make, "make"),
                    (Base.Model, "model"),
                    (Base.LensModel, "lens"),
                    (Base.Software, "software"),
                ]:
                    val = exif.get(tag_id)
                    if val and isinstance(val, str) and val.strip():
                        camera[field] = val.strip()
                if camera:
                    result["camera"] = camera

                # Shot
                shot = {}

                exp = exif.get(Base.ExposureTime)
                if exp is not None:
                    try:
                        exposure = _format_exposure(float(exp))
                        if exposure:
                            shot["exposure"] = exposure
                    except Exception:
                        pass

                fnumber = exif.get(Base.FNumber)
                if fnumber is not None:
                    try:
                        shot["aperture"] = f"f/{float(fnumber):.1f}"
                    except Exception:
                        pass

                iso = exif.get(Base.ISOSpeedRatings)
                if iso is not None:
                    shot["iso"] = str(iso)

                fl = exif.get(Base.FocalLength)
                if fl is not None:
                    try:
                        shot["focal_length"] = f"{float(fl):.0f}mm"
                    except Exception:
                        pass

                ep = exif.get(Base.ExposureProgram)
                if ep is not None:
                    shot["exposure_program"] = exposure_programs.get(ep, str(ep))

                ec = exif.get(Base.ExposureBiasValue)
                if ec is not None:
                    try:
                        shot["exposure_compensation"] = f"{float(ec):+.1f} EV"
                    except Exception:
                        pass

                mm = exif.get(Base.MeteringMode)
                if mm is not None:
                    shot["metering_mode"] = metering_modes.get(mm, str(mm))

                wb = exif.get(Base.WhiteBalance)
                if wb is not None:
                    shot["white_balance"] = "Auto" if wb == 0 else "Manual"

                flash = exif.get(Base.Flash)
                if flash is not None:
                    shot["flash"] = flash_values.get(flash, f"0x{flash:02x}")

                if shot:
                    result["shot"] = shot

                # Image
                cs = exif.get(Base.ColorSpace)
                if cs is not None:
                    if cs == 1:
                        result["image"] = {"color_space": "sRGB"}
                    elif cs == 65535:
                        result["image"] = {"color_space": "Uncalibrated"}
                    else:
                        result["image"] = {"color_space": str(cs)}

                # Rights
                rights = {}
                artist = exif.get(Base.Artist)
                if artist and isinstance(artist, str) and artist.strip():
                    rights["artist"] = artist.strip()
                copyright_val = exif.get(Base.Copyright)
                if copyright_val and isinstance(copyright_val, str) and copyright_val.strip():
                    rights["copyright"] = copyright_val.strip()
                if rights:
                    result["rights"] = rights

                # GPS
                try:
                    gps_ifd = base_exif.get_ifd(IFD.GPSInfo)
                    if gps_ifd:
                        gps = {}
                        lat_ref = gps_ifd.get(GPS.GPSLatitudeRef)
                        lat = gps_ifd.get(GPS.GPSLatitude)
                        lon_ref = gps_ifd.get(GPS.GPSLongitudeRef)
                        lon = gps_ifd.get(GPS.GPSLongitude)
                        alt_ref = gps_ifd.get(GPS.GPSAltitudeRef)
                        alt = gps_ifd.get(GPS.GPSAltitude)

                        if lat and lon and lat_ref and lon_ref:

                            def _dms(dms, ref):
                                dec = float(dms[0]) + float(dms[1]) / 60 + float(dms[2]) / 3600
                                return -dec if ref in ("S", "W") else dec

                            lat_dec = _dms(lat, lat_ref)
                            lon_dec = _dms(lon, lon_ref)
                            gps["latitude"] = f"{abs(lat_dec):.6f}° {'N' if lat_dec >= 0 else 'S'}"
                            gps["longitude"] = f"{abs(lon_dec):.6f}° {'E' if lon_dec >= 0 else 'W'}"

                        if alt is not None:
                            try:
                                # GPSAltitudeRef is a BYTE: Pillow returns b"\x00" or b"\x01", both truthy
                                below = alt_ref in (1, b"\x01")
                                gps["altitude"] = f"{float(alt):.0f}m {'below' if below else 'above'} sea level"
                            except Exception:
                                pass

                        if gps:
                            result["gps"] = gps
                except Exception:
                    pass

        except Exception:
            pass

        return result

    @classmethod
    def process_photo(cls, external_path, photo, filename, slug, output_path, face_jobs: list):
        new_original_photo = os.path.join(
            output_path, "original_%s%s" % (os.path.basename(slug), extract_extension(photo))
        )

        # Verify original first to avoid PIL errors later when generating thumbnails etc
        try:
            with Image.open(photo) as im:
                actual_format = im.format
                im.verify()
            # Unfortunately verify only catches a few defective images, this transpose catches more. Verify requires subsequent reopen according to Pillow docs.
            with Image.open(photo) as im2:
                im2.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
                # Extract date and EXIF metadata from the ORIGINAL file (before copying/modifying) while it is
                # open. After the transpose, so that a failure to decode is not hidden by reading the metadata.
                date_str = cls._extract_date(photo, im2)
                exif_data = cls._extract_exif(photo, im2)
        except Exception as e:
            raise PhotoProcessingFailure(message="Image Verification: " + str(e))

        # Resized copies are saved by extension, so a mismatch (e.g. a PNG named .jpg) can fail or re-encode
        extension = extract_extension(photo)
        expected_format = registered_extensions().get(extension)
        if expected_format and {"MPO": "JPEG"}.get(actual_format, actual_format) != expected_format:
            raise PhotoProcessingFailure(
                message=f"{actual_format} image found but file has a {extension} extension, rename it to match"
            )

        keep_gps = Config.instance().exif_gps
        # With downloads off no original is published. Copies from earlier runs are removed after the run.
        has_original = Config.instance().allow_download
        # Only copy if overwrite explicitly asked for or if doesn't exist. Without GPS, an earlier copy is
        # also cleaned, and replaced if that is not possible.
        if has_original and (
            Config.instance().overwrite
            or not os.path.exists(new_original_photo)
            or not (keep_gps or scrub_file(new_original_photo))
        ):
            print(f" ----> Copying to [magenta]{new_original_photo}[/magenta]")
            if keep_gps:
                shutil.copyfile(photo, new_original_photo)
            elif not copy_without_location(photo, new_original_photo):
                has_original = False
                print(
                    f"[yellow]Publishing without a downloadable original:[/yellow] [magenta]{photo}[/magenta] "
                    "cannot be shown to be free of location data"
                )

        # Resize from the copy, so the input is read only twice, which matters on a network share. The copy
        # keeps the EXIF orientation. Without a copy, read the input itself.
        resize_from = new_original_photo if has_original else photo

        try:
            with Image.open(resize_from) as im:
                width, height = im.size
                # EXIF orientations 5-8 are 90 degree rotations, so the upright copies have width and height swapped
                if im.getexif().get(Base.Orientation) in (5, 6, 7, 8):
                    width, height = height, width
                original_size = (width, height)
        except UnidentifiedImageError as e:
            if os.path.exists(new_original_photo):
                os.remove(new_original_photo)
            raise PhotoProcessingFailure(message=str(e))

        sizes = Config.instance().photo_sizes
        largest_src = None
        generated = set()  # files written in this run
        smallest_src = None

        srcSet = {}

        msg = " ------> Generating photo sizes: "
        for i, size in enumerate(sizes):
            new_size = calculate_new_size(original_size, size)
            new_sub_photo = os.path.join(
                output_path, "%sx%s_%s%s" % (new_size[0], new_size[1], os.path.basename(slug), extract_extension(photo))
            )
            largest_src = new_sub_photo
            if smallest_src is None:
                smallest_src = new_sub_photo

            # Only generate if overwrite explicitly asked for or if doesn't exist
            msg += f"[cyan]{new_size[0]}x{new_size[1]}[/cyan] "
            # Sizes larger than the photo all map to the same file, so skip one already written in this run
            if new_sub_photo not in generated and (Config.instance().overwrite or not os.path.exists(new_sub_photo)):
                with Image.open(resize_from) as im:
                    # Keep the colour profile, or Display P3 and Adobe RGB photos change colour
                    icc_profile = im.info.get("icc_profile")
                    # Resized copies carry no EXIF orientation tag, so turn the pixels upright here
                    im = ImageOps.exif_transpose(im)
                    im.thumbnail(new_size)
                    im.save(new_sub_photo, icc_profile=icc_profile)
                # Pillow carries some metadata over to the resized copy
                if not keep_gps and not scrub_file(new_sub_photo):
                    os.remove(new_sub_photo)
                    raise PhotoProcessingFailure(message="cannot remove metadata from the resized copy")
                # Watermark every size as soon as it is written. A rerun skips files that exist, so a copy
                # that could not be watermarked must not stay behind.
                if Config.instance().watermark_enabled:
                    try:
                        with Image.open(Config.instance().watermark_path) as watermark_im:
                            apply_watermark(new_sub_photo, watermark_im, Config.instance().watermark_ratio)
                    except Exception as e:
                        os.remove(new_sub_photo)
                        raise PhotoProcessingFailure(message=f"cannot add the watermark: {e}")
                generated.add(new_sub_photo)
            # Keyed by the width asked for, as in an HTML srcset descriptor, e.g. "500w". The file can be
            # a pixel narrower, because resizing keeps the aspect ratio.
            srcSet["%dw" % new_size[0]] = "%s/%s" % (quote_url(external_path), quote(os.path.basename(new_sub_photo)))

        print(msg)

        # Construct original photo path for downloads
        original_src = None
        if has_original:
            original_src = "%s/%s" % (quote_url(external_path), quote(os.path.basename(new_original_photo)))

        photo_obj = Photo(
            filename,
            width,
            height,
            "%s/%s" % (quote_url(external_path), quote(os.path.basename(largest_src))),
            "%s/%s" % (quote_url(external_path), quote(os.path.basename(smallest_src))),
            slug,
            srcSet,
            original_src,
            date_str,
        )
        if not Config.instance().exif_gps:
            exif_data.pop("gps", None)
        photo_obj.exif = exif_data

        # Faces
        if Config.instance().people_enabled:
            # Use original photo file for face detection to preserve all metadata
            face_jobs.append(
                (
                    photo,  # Use original photo instead of new_original_photo
                    largest_src,
                    output_path,
                    external_path,
                )
            )

        return photo_obj


def _process_photo(t):
    """Process one photo in a worker. Returns (photo_file, photo or None, face_jobs).

    face_jobs are returned with the result, not through a queue: a multiprocessing.Queue
    holds only about 64 KB in its pipe, and anything beyond that is lost when the pool is
    terminated before the main process reads it.
    """
    (external_path, photo_file, filename, unique_slug, album_folder) = t
    print(f" --> Processing [magenta]{photo_file}[/magenta]...")
    face_jobs = []
    try:
        photo = Photo.process_photo(external_path, photo_file, filename, unique_slug, album_folder, face_jobs)
        return (photo_file, photo, face_jobs)
    except PhotoProcessingFailure as e:
        print(
            f"[yellow]Skipping processing of image file[/yellow] [magenta]{photo_file}[/magenta] Reason: [red]{str(e)}[/red]"
        )
        return (photo_file, None, [])
    except Exception as e:
        # One unreadable or unwritable photo must not end the build for every other photo
        print(
            f"[yellow]Skipping processing of image file[/yellow] [magenta]{photo_file}[/magenta] "
            f"Reason: [red]unexpected {type(e).__name__}: {e}[/red]"
        )
        return (photo_file, None, [])


def check_output_outside_input(input_dir, output_dir):
    """Stop if the output folder is the input folder or inside it.

    The generated site would sit among the albums and be imported as albums on the next run.
    """
    real_input, real_output = os.path.realpath(input_dir), os.path.realpath(output_dir)
    inside = real_output == real_input or real_output.startswith(real_input + os.sep)
    if not inside and os.path.isdir(output_dir):
        # One folder can have unrelated paths: Docker mounts /input and /output separately, even when
        # the output folder is inside the input folder on the host. So look for it by identity as well.
        output_id = os.stat(output_dir)
        inside = any(os.path.samestat(os.stat(folder), output_id) for folder, _, _ in os.walk(real_input))
    if inside:
        print(
            f"[red]gallery.output_path must not be gallery.input_path or inside it:[/red] "
            f"[magenta]{output_dir}[/magenta]\n"
            "Use a separate folder for the site, for example a 'site' folder next to your photos."
        )
        raise SystemExit(1)


def _is_same_or_above(folder, other):
    """True if folder is other, or one of the folders that contain it. Both must be real paths."""
    try:
        return os.path.commonpath([folder, other]) == folder
    except ValueError:  # on Windows, paths on different drives have nothing in common
        return False


def _check_watermark(path):
    """Exit if the watermark image cannot be decoded.

    Workers open it once per photo, so a bad file would skip every photo and still report success.
    """
    # Decode strictly: a damaged file would otherwise load as a blank watermark
    ImageFile.LOAD_TRUNCATED_IMAGES = False
    try:
        with Image.open(path) as watermark_im:
            watermark_im.load()
    except Exception as e:
        print(
            f"[red]Watermark image cannot be read:[/red] [magenta]{path}[/magenta] ({type(e).__name__}: {e})\n"
            "Set gallery.watermark.path to a PNG image, or set gallery.watermark.enable to False."
        )
        raise SystemExit(1)
    finally:
        ImageFile.LOAD_TRUNCATED_IMAGES = True


def _init_worker(yaml_config):
    # Re-initialize Config in worker process
    Config.init(yaml_config)


class Albums:
    _instance = None

    def __init__(self):
        raise RuntimeError("Call instance() instead")

    @classmethod
    def instance(cls):
        if cls._instance is None:
            cls._instance = cls.__new__(cls)
            cls._instance.__init()
        return cls._instance

    def __init(self):
        self.albums: dict = {}
        self.slugs = set()
        self.slugs_lock = RLock()
        self.open_dirs: set = set()  # real paths of the input folder and the album folders being walked

    def json_dump_obj(self):
        return self.albums

    def add_album(self, album):
        self.albums[album.slug] = album

    def original_files(self, output_albums_photos_path):
        """The files of every original offered for download."""
        return {
            os.path.join(output_albums_photos_path, slug, unquote(photo.originalSrc.rsplit("/", 1)[-1]))
            for slug, album in self.albums.items()
            for photo in album.photos
            if photo.originalSrc
        }

    def __getitem__(self, item):
        return list(self.albums.values())[item]

    def process_path(self, root_path, output_albums_photos_path, external_root, yaml_config):

        # The input folder is not an album itself, but a link back to it must not be imported
        self.open_dirs.add(os.path.realpath(root_path))
        # Sorted, so albums whose names slugify the same get the same slugs on every run
        entries = list(map(lambda e: os.path.join(root_path, e), sorted(os.listdir(root_path))))
        paths = list(filter(lambda e: is_supported_album(e), entries))

        pending = []
        for album_path in paths:
            album_name = os.path.basename(album_path)
            if not album_name.startswith("."):  # skip dotfiles
                self.process_album_path(
                    album_path, album_name, output_albums_photos_path, external_root, yaml_config, pending
                )
        self.finish_albums(pending, yaml_config)

    def process_album_path(
        self, album_dir, album_name, output_albums_photos_path, external_root, yaml_config, pending=None
    ):
        """Collect the photos of an album and its sub-albums as (album, jobs) entries in pending.

        Without pending, the album and its sub-albums are processed right away.
        """
        standalone = pending is None
        if standalone:
            pending = []

        # A symlink to a folder being walked, or to one above it, would recurse forever or climb out of the
        # input folder. Other links, including a second path to the same folder, are ordinary albums.
        real_dir = os.path.realpath(album_dir)
        if any(_is_same_or_above(real_dir, open_dir) for open_dir in self.open_dirs):
            print(
                f"[yellow]Skipping [magenta]{album_dir}[/magenta]: "
                "links back to the input folder, a parent album or a folder above them[/yellow]"
            )
            return
        self.open_dirs.add(real_dir)

        unique_album_slug = find_unique_slug(self.slugs, self.slugs_lock, album_name)
        print(
            f"Importing [magenta]{album_dir}[/magenta] as [green]{album_name}[/green] ([yellow]{unique_album_slug}[/yellow])"
        )

        album_obj = Album(album_name, unique_album_slug)

        album_name_folder = os.path.basename(unique_album_slug)
        album_folder = os.path.join(output_albums_photos_path, album_name_folder)
        # TODO externalize this?
        external_path = posixpath.join(external_root, album_name_folder)
        os.makedirs(album_folder, exist_ok=True)

        entries = list(map(lambda e: os.path.join(album_dir, e), sorted(os.listdir(album_dir))))
        dirs = list(filter(lambda e: is_supported_album(e), entries))
        files = list(filter(lambda e: is_supported_photo(e), entries))

        unique_slugs_lock = RLock()
        unique_slugs = set()

        jobs = []

        for album_file in files:
            if os.path.basename(album_file).startswith("."):  # skip dotfiles
                continue
            photo_file = album_file  # album_file is already the full path from entries
            filename = os.path.basename(photo_file)

            # Get a unique slug
            unique_slug = find_unique_slug(unique_slugs, unique_slugs_lock, filename)

            jobs.append((external_path, photo_file, filename, unique_slug, album_folder))

        print(f"Found [cyan]{len(jobs)}[/cyan] photos to process")
        if len(jobs) == 0:
            print("[yellow]No photos found in this album[/yellow]")
        pending.append((album_obj, jobs))

        # Recursively process sub-dirs
        if Config.instance().recursive_albums:
            for sub_album_dir in dirs:
                if os.path.basename(sub_album_dir).startswith("."):  # skip dotfiles
                    continue
                sub_album_name = "%s" % Config.instance().recursive_albums_name_pattern
                sub_album_name = sub_album_name.replace("{parent_album}", album_name)
                sub_album_name = sub_album_name.replace("{album}", os.path.basename(sub_album_dir))
                self.process_album_path(
                    sub_album_dir, sub_album_name, output_albums_photos_path, external_root, yaml_config, pending
                )

        self.open_dirs.discard(real_dir)

        if standalone:
            self.finish_albums(pending, yaml_config)

    def finish_albums(self, pending, yaml_config):
        """Process the photos of every pending album in one worker pool, then add the albums in the order found.

        Starting a pool costs about a second (each worker imports fussel), so one pool per album made
        galleries with many small albums slow.
        """
        jobs = [job for _, album_jobs in pending for job in album_jobs]
        results = []
        if len(jobs) > 0:
            with Pool(
                processes=min(Config.instance().parallel_tasks, len(jobs)),
                initializer=_init_worker,
                initargs=[yaml_config],
            ) as P:
                results = P.map(_process_photo, jobs)

        people = People.instance()
        start = 0
        for album_obj, album_jobs in pending:
            album_results = results[start : start + len(album_jobs)]
            start += len(album_jobs)

            print(f"Detecting Faces in [green]{album_obj.name}[/green]...")
            for _, photo_obj, face_jobs in album_results:
                for original_photo, largest_src, output_path, face_external_path in face_jobs:
                    try:
                        people.detect_faces(photo_obj, original_photo, largest_src, output_path, face_external_path)
                    except Exception as e:
                        # The photo stays in the album; only its face tags are lost
                        print(
                            f"[yellow]Face detection failed[/yellow] for [magenta]{escape(str(original_photo))}[/magenta]: "
                            f"[red]{type(e).__name__}: {escape(str(e))}[/red]"
                        )

            for _, photo_obj, _ in album_results:
                if photo_obj is not None:
                    album_obj.add_photo(photo_obj)

            if len(album_obj.photos) > 0:
                album_obj.src = pick_album_thumbnail(album_obj.photos)  # TODO internalize
                self.add_album(album_obj)


class Album:
    def __init__(self, name, slug):
        self.name = name
        self.slug = slug
        self.photos: list = []
        self.src: str | None = None

    def add_photo(self, photo):
        self.photos.append(photo)


class Photos:
    _instance = None

    def __init__(self):
        raise RuntimeError("Call instance() instead")

    @classmethod
    def instance(cls):
        if cls._instance is None:
            cls._instance = cls.__new__(cls)
            cls._instance.__init()
        return cls._instance

    def __init(self):
        self.photos: list = []

    def collect_all_photos(self):
        """Collect all photos from all albums and add albumSlug to each photo."""
        self.photos = []
        albums = Albums.instance()
        for album_slug, album in albums.albums.items():
            for photo in album.photos:
                # Add albumSlug to photo for reference
                photo.albumSlug = album_slug
                self.photos.append(photo)

    def sort_photos(self):
        """Sort photos based on configuration."""
        sort_by = Config.instance().photos_sort_by
        sort_order = Config.instance().photos_sort_order

        def sort_key(photo):
            if sort_by == "date":
                if photo.date:
                    try:
                        # Handle various date formats
                        date_str = photo.date
                        if "T" not in date_str and " " in date_str:
                            date_str = date_str.replace(" ", "T")
                        if date_str.endswith("Z"):
                            date_str = date_str.replace("Z", "+00:00")
                        return datetime.fromisoformat(date_str).timestamp()
                    except Exception:
                        return 0
                return 0  # Put photos without dates at the beginning for asc, end for desc
            else:  # filename
                return photo.name.lower()

        self.photos.sort(key=sort_key, reverse=(sort_order == "desc"))

        # For date sorting, put None dates at the end regardless of order
        if sort_by == "date":
            photos_with_date = [p for p in self.photos if p.date]
            photos_without_date = [p for p in self.photos if not p.date]
            if sort_order == "desc":
                self.photos = photos_with_date + photos_without_date
            else:
                self.photos = photos_without_date + photos_with_date

    def json_dump_obj(self):
        return self.photos


def write_json(path, data):
    with open(path, "w") as outfile:
        json.dump(data, outfile, sort_keys=True, indent=3, cls=SimpleEncoder)


class SiteGenerator:
    def __init__(self, yaml_config):

        Config.init(yaml_config)

        self.yaml_config = yaml_config
        self.unique_person_slugs = {}

    def generate(self):

        if Config.instance().watermark_enabled and not os.path.isfile(Config.instance().watermark_path):
            print(
                f"[red]Watermark image not found:[/red] [magenta]{Config.instance().watermark_path}[/magenta]\n"
                "Set gallery.watermark.path to an existing image, or set gallery.watermark.enable to False."
            )
            raise SystemExit(1)
        if Config.instance().watermark_enabled:
            _check_watermark(Config.instance().watermark_path)

        check_output_outside_input(Config.instance().input_photos_dir, Config.instance().output_path)

        print(f"[bold]Generating site from [magenta]{Config.instance().input_photos_dir}[magenta][/bold]")
        site_root = Config.instance().output_path
        output_photos_path = os.path.join(site_root, "static", "_gallery")
        output_data_path = os.path.join(output_photos_path, "data")
        # URLs, not file paths: posixpath keeps "/" on every OS, and no normpath, which turns "https://" into "https:/"
        external_root = posixpath.join(Config.instance().http_root, "static", "_gallery", "albums")

        # Paths
        output_albums_data_file = os.path.join(output_data_path, "albums.json")
        output_people_data_file = os.path.join(output_data_path, "people.json")
        output_site_data_file = os.path.join(output_data_path, "site.json")
        output_photos_data_file = os.path.join(output_data_path, "photos.json")
        output_albums_photos_path = os.path.join(output_photos_path, "albums")

        keep_gps = Config.instance().exif_gps
        # Originals that must not stay published: any without GPS checks, or all of them with downloads off
        remove_old_originals = not keep_gps or not Config.instance().allow_download
        if remove_old_originals:
            check_gallery_is_separate(Config.instance().input_photos_dir, site_root)

        # Cleanup and prep of deploy space
        if Config.instance().overwrite:
            shutil.rmtree(output_photos_path, ignore_errors=True)

        os.makedirs(output_photos_path, exist_ok=True)
        shutil.rmtree(output_data_path, ignore_errors=True)
        os.makedirs(output_data_path, exist_ok=True)

        # Before anything else, so that nothing from an earlier run keeps a location, even if this run stops early
        if not keep_gps:
            scrub_gallery(output_albums_photos_path)

        Albums.instance().process_path(
            Config.instance().input_photos_dir, output_albums_photos_path, external_root, self.yaml_config
        )

        if remove_old_originals:
            remove_unpublished_originals(
                output_albums_photos_path,
                Albums.instance().original_files(output_albums_photos_path) | People.instance().thumbnail_files,
            )

        write_json(output_albums_data_file, Albums.instance())
        write_json(output_people_data_file, People.instance())

        # people.json sits at the site root for other sites to fetch
        write_people_manifest(
            site_root,
            People.instance().people,
            Config.instance().people_enabled,
            Config.instance().people_manifest_photos,
        )

        # Always write photos.json so the web app can fetch it
        if Config.instance().photos_enabled:
            photos = Photos.instance()
            photos.collect_all_photos()
            photos.sort_photos()
            write_json(output_photos_data_file, photos)
        else:
            write_json(output_photos_data_file, [])

        write_json(output_site_data_file, Site.instance())


class PhotoProcessingFailure(Exception):
    def __init__(self, message="Failed to process photo"):
        self.message = message
        super().__init__(self.message)
