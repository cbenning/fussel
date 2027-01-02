"""Processing of one photo: resize, watermark, strip location, read metadata."""

import os
import shutil
from contextlib import nullcontext
from datetime import datetime
from urllib.parse import quote

from PIL import Image, ImageOps, UnidentifiedImageError
from PIL.ExifTags import Base
from PIL.Image import registered_extensions
from rich import print

from .config import Config
from .imaging import apply_watermark, calculate_new_size
from .metadata import (
    EXIF_DATE_TAGS,
    QUARTER_TURNS,
    XMP_DATE_FIELDS,
    camera_info,
    exif_with_sub_ifd,
    gps_info,
    image_info,
    iter_xmp_packets,
    parse_xmp,
    parse_xmp_date,
    reading_metadata,
    rights_info,
    shot_info,
)
from .privacy import copy_without_location, scrub_file
from .util import extract_extension, quote_url


class PhotoProcessingFailure(Exception):
    def __init__(self, message="Failed to process photo"):
        self.message = message
        super().__init__(self.message)


def _file_url(external_path, file_path):
    """The URL of a generated file in an album's output folder."""
    return "%s/%s" % (quote_url(external_path), quote(os.path.basename(file_path)))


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

        with reading_metadata(photo, "capture date"):
            with nullcontext(image) if image is not None else Image.open(photo) as im:
                date_str = cls._exif_date(im, photo) or cls._xmp_date(im, photo)

        if not date_str:
            with reading_metadata(photo, "modification time"):
                date_str = datetime.fromtimestamp(os.path.getmtime(photo)).isoformat()

        return date_str

    @staticmethod
    def _exif_date(im, photo):
        """Return the capture date from EXIF (base IFD plus Exif sub-IFD), or None."""
        with reading_metadata(photo, "EXIF date"):
            base_exif = im.getexif()
            if not base_exif:
                return None
            exif = exif_with_sub_ifd(base_exif)
            for tag_id in EXIF_DATE_TAGS:
                value = exif.get(tag_id)
                if value and isinstance(value, str):
                    try:
                        return datetime.strptime(value, "%Y:%m:%d %H:%M:%S").isoformat()
                    except (ValueError, TypeError):
                        continue
        return None

    @staticmethod
    def _xmp_date(im, photo):
        """Return the capture date from embedded XMP, or None."""
        with reading_metadata(photo, "XMP date"):
            for packet in iter_xmp_packets(im):
                for desc in parse_xmp(packet):
                    # html.parser lowercases attribute names, so compare case-insensitively
                    attrs = {k.lower(): v for k, v in desc.attrs.items()}
                    for field in XMP_DATE_FIELDS:
                        value = attrs.get(field.lower()) or attrs.get(field.split(":")[-1].lower())
                        date_str = parse_xmp_date(value) if value else None
                        if date_str:
                            return date_str
        return None

    @classmethod
    def _extract_exif(cls, photo, image=None):
        """Extract camera and shot metadata from a photo's EXIF data. image is the same file already open."""
        result = {}

        with reading_metadata(photo, "EXIF"):
            with nullcontext(image) if image is not None else Image.open(photo) as im:
                if not hasattr(im, "getexif"):
                    return result
                base_exif = im.getexif()
                if not base_exif:
                    return result
                exif = exif_with_sub_ifd(base_exif)

                # In this order, so that a tag that cannot be read keeps the sections before it
                for name, read in (
                    ("camera", camera_info),
                    ("shot", shot_info),
                    ("image", image_info),
                    ("rights", rights_info),
                ):
                    info = read(exif)
                    if info:
                        result[name] = info
                gps = gps_info(base_exif)
                if gps:
                    result["gps"] = gps
        return result

    @classmethod
    def process_photo(cls, external_path, photo, filename, slug, output_path, face_jobs: list):
        new_original_photo = os.path.join(
            output_path, "original_%s%s" % (os.path.basename(slug), extract_extension(photo))
        )

        date_str, exif_data = cls._verify(photo)
        has_original = cls._copy_original(photo, new_original_photo)

        # Resize from the copy, so the input is read only twice, which matters on a network share. The copy
        # keeps the EXIF orientation. Without a copy, read the input itself.
        resize_from = new_original_photo if has_original else photo

        width, height, orientation = cls._upright_size(resize_from, new_original_photo)
        srcSet, smallest_src, largest_src = cls._write_sizes(
            resize_from, photo, slug, output_path, external_path, (width, height)
        )

        # Construct original photo path for downloads
        original_src = _file_url(external_path, new_original_photo) if has_original else None

        photo_obj = Photo(
            filename,
            width,
            height,
            _file_url(external_path, largest_src),
            _file_url(external_path, smallest_src),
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
                    orientation,  # the one the resized copies are turned by, to turn the face areas alike
                )
            )

        return photo_obj

    @classmethod
    def _verify(cls, photo):
        """Check that the file decodes and has the format its extension says. Return its date and EXIF data."""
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
        return date_str, exif_data

    @staticmethod
    def _copy_original(photo, new_original_photo):
        """Copy the original next to the resized copies for download. Return whether one is published."""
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
        return has_original

    @staticmethod
    def _upright_size(resize_from, new_original_photo):
        """The (width, height) of the photo as the upright resized copies show it, and the EXIF orientation."""
        try:
            with Image.open(resize_from) as im:
                width, height = im.size
                # EXIF orientations 5-8 are 90 degree rotations, so the upright copies have width and height swapped
                orientation = im.getexif().get(Base.Orientation, 1)
                if orientation in QUARTER_TURNS:
                    width, height = height, width
                return width, height, orientation
        except UnidentifiedImageError as e:
            if os.path.exists(new_original_photo):
                os.remove(new_original_photo)
            raise PhotoProcessingFailure(message=str(e))

    @classmethod
    def _write_sizes(cls, resize_from, photo, slug, output_path, external_path, original_size):
        """Write a resized copy for each configured size. Return the srcSet and the smallest and largest file."""
        largest_src = None
        generated = set()  # files written in this run
        smallest_src = None

        srcSet = {}

        msg = " ------> Generating photo sizes: "
        for size in Config.instance().photo_sizes:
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
                cls._write_resized(resize_from, new_sub_photo, new_size)
                generated.add(new_sub_photo)
            # Keyed by the width asked for, as in an HTML srcset descriptor, e.g. "500w". The file can be
            # a pixel narrower, because resizing keeps the aspect ratio.
            srcSet["%dw" % new_size[0]] = _file_url(external_path, new_sub_photo)

        print(msg)
        return srcSet, smallest_src, largest_src

    @staticmethod
    def _write_resized(resize_from, new_sub_photo, new_size):
        """Save one upright resized copy, with no location data, watermarked when the gallery asks for it."""
        with Image.open(resize_from) as im:
            # Keep the colour profile, or Display P3 and Adobe RGB photos change colour
            icc_profile = im.info.get("icc_profile")
            # Resized copies carry no EXIF orientation tag, so turn the pixels upright here
            im = ImageOps.exif_transpose(im)
            im.thumbnail(new_size)
            im.save(new_sub_photo, icc_profile=icc_profile)
        # Pillow carries some metadata over to the resized copy
        if not Config.instance().exif_gps and not scrub_file(new_sub_photo):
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


def process_photo_job(t):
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
