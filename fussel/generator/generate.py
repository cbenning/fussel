#!/usr/bin/env python3

import json
import os
import posixpath
import shutil
from datetime import datetime
from multiprocessing import Pool
from threading import RLock
from urllib.parse import unquote

from PIL import Image, ImageFile
from rich import print
from rich.markup import escape

from .config import Config
from .people import People
from .people_manifest import write_people_manifest
from .photo import process_photo_job
from .sweep import check_gallery_is_separate, remove_unpublished_originals, scrub_gallery
from .util import (
    find_unique_slug,
    is_supported_album,
    is_supported_photo,
    pick_album_thumbnail,
)

ImageFile.LOAD_TRUNCATED_IMAGES = True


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
                results = P.map(process_photo_job, jobs)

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
                album_obj.src = pick_album_thumbnail(album_obj.photos)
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
