"""The people found in a gallery: face tags read from XMP and a thumbnail for each person."""

import os
from dataclasses import dataclass
from threading import RLock
from urllib.parse import quote

from PIL import Image
from rich import print
from rich.markup import escape

from .facecrop import calculate_face_crop_dimensions
from .metadata import (
    QUARTER_TURNS,
    applied_to_size,
    is_valid_face_area,
    iter_xmp_packets,
    parse_xmp_soup,
    reading_metadata,
    region_field,
    upright_face_area,
)
from .singleton import Singleton
from .util import extract_extension, find_unique_slug, quote_url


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


class Person:
    def __init__(self, name, slug):

        self.name = name
        self.slug = slug
        self.src = None
        self.photos: list = []

    def has_thumbnail(self):
        return self.src is not None


def _faces_in_packet(packet, photo_path, stored_size, orientation):
    """Yield each Face tagged in an XMP packet. Areas that are not valid are reported and skipped.

    orientation is the EXIF orientation that turns the picture, stored_size its size before that.
    """
    soup = parse_xmp_soup(packet)
    # MWG areas are relative to the stored pixels. Some writers use the picture as shown instead, which
    # shows when the size they applied the areas to is the turned one. Only a quarter turn changes the size.
    if orientation in QUARTER_TURNS:
        applied = applied_to_size(soup)
        if applied != stored_size and applied == stored_size[::-1]:
            orientation = 1
    # MWG regions come in two serializations: attributes on rdf:Description,
    # or child elements inside rdf:li (rdf:parseType="Resource").
    candidates = soup.find_all("rdf:description") or soup.find_all("description")
    candidates += soup.find_all("rdf:li")
    for desc in candidates:
        desc_type = region_field(desc, "type")
        name = region_field(desc, "name")
        areas = _region_areas(desc)

        # Process Face regions, or untyped regions with a name and areas (some writers omit the type)
        if desc_type == "Face" or (not desc_type and name and areas):
            for area in areas:
                w, h, x, y = _area_values(area)
                if not is_valid_face_area(w, h, x, y):
                    print(
                        f"[yellow]Ignoring face area[/yellow] of [cyan]{escape(name)}[/cyan] in "
                        f"[magenta]{escape(str(photo_path))}[/magenta]: "
                        f"w={escape(str(w))} h={escape(str(h))} x={escape(str(x))} y={escape(str(y))}"
                    )
                    continue
                w, h, x, y = upright_face_area(w, h, x, y, orientation)
                yield Face(name=name, geometry=FaceGeometry(w=w, h=h, x=x, y=y))


def _region_areas(desc):
    """The mwg-rs:area elements of a region, with or without the prefix: its direct children, else any inside it."""
    return (
        desc.find_all("mwg-rs:area", recursive=False)
        or desc.find_all("area", recursive=False)
        or desc.find_all("mwg-rs:area")
        or desc.find_all("area")
    )


def _area_values(area):
    """The (w, h, x, y) of an area, as the text it was written with. Missing values are empty."""

    def value(field):
        return area.get(f"starea:{field}") or area.get(field) or ""

    return value("w"), value("h"), value("x"), value("y")


class People(Singleton):
    def _setup(self):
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

    def detect_faces(self, photo, original_src, largest_src, output_path, external_path, orientation=1):

        print(f"Searching in [magenta]{original_src}[/magenta]...")
        faces = self.extract_faces(original_src, orientation)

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

    def extract_faces(self, photo_path, orientation=1):
        """Extract face tags from image XMP metadata (MWG format).
        Handles variations in namespace prefixes and XML structure.
        The areas returned are for the picture turned by orientation, as the resized copies show it."""
        faces = []
        seen_faces = set()  # Track (name, x, y) to avoid duplicates

        with Image.open(photo_path) as im:
            for packet in iter_xmp_packets(im):
                # A bad packet must not prevent reading the remaining face tags.
                with reading_metadata(photo_path, "XMP face tags"):
                    for face in _faces_in_packet(packet, photo_path, im.size, orientation):
                        face_key = (face.name, face.geometry.x, face.geometry.y)
                        if face_key not in seen_faces:
                            seen_faces.add(face_key)
                            faces.append(face)

        return faces
