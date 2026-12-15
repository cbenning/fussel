"""The people found in a gallery: face tags read from XMP and a thumbnail for each person."""

import os
from dataclasses import dataclass
from threading import RLock
from urllib.parse import quote

from PIL import Image
from rich import print
from rich.markup import escape

from .metadata import is_valid_face_area, iter_xmp_packets, parse_xmp_soup, region_field
from .util import calculate_face_crop_dimensions, extract_extension, find_unique_slug, quote_url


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
            for packet in iter_xmp_packets(im):
                try:
                    soup = parse_xmp_soup(packet)
                    # MWG regions come in two serializations: attributes on rdf:Description,
                    # or child elements inside rdf:li (rdf:parseType="Resource").
                    candidates = soup.find_all("rdf:description") or soup.find_all("description")
                    candidates += soup.find_all("rdf:li")
                    for desc in candidates:
                        desc_type = region_field(desc, "type")
                        name = region_field(desc, "name")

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
                                if not is_valid_face_area(w, h, x, y):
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
