"""The albums of a gallery: walk the input folders, process their photos in a worker pool, tag faces."""

import os
import posixpath
from multiprocessing import Pool
from threading import RLock
from urllib.parse import unquote

from rich import print
from rich.markup import escape

from .config import Config
from .people import People
from .photo import process_photo_job
from .util import find_unique_slug, is_supported_album, is_supported_photo, pick_album_thumbnail


class Album:
    def __init__(self, name, slug):
        self.name = name
        self.slug = slug
        self.photos: list = []
        self.src: str | None = None

    def add_photo(self, photo):
        self.photos.append(photo)


def _is_same_or_above(folder, other):
    """True if folder is other, or one of the folders that contain it. Both must be real paths."""
    try:
        return os.path.commonpath([folder, other]) == folder
    except ValueError:  # on Windows, paths on different drives have nothing in common
        return False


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
