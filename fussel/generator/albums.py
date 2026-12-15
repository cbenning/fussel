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


def _entries(folder):
    """The paths inside folder, sorted so that names which slugify the same get the same slugs on every run."""
    return [os.path.join(folder, name) for name in sorted(os.listdir(folder))]


def _is_hidden(path):
    return os.path.basename(path).startswith(".")


def _photo_jobs(photo_files, external_path, album_folder):
    """One (external_path, file, name, slug, album_folder) job per photo, each with a slug unique in its album."""
    slugs_lock = RLock()
    slugs = set()
    jobs = []
    for photo_file in photo_files:
        filename = os.path.basename(photo_file)
        jobs.append((external_path, photo_file, filename, find_unique_slug(slugs, slugs_lock, filename), album_folder))
    return jobs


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

        pending = []
        for album_path in _entries(root_path):
            if is_supported_album(album_path) and not _is_hidden(album_path):
                self.process_album_path(
                    album_path,
                    os.path.basename(album_path),
                    output_albums_photos_path,
                    external_root,
                    yaml_config,
                    pending,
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

        real_dir = os.path.realpath(album_dir)
        if self._links_back(album_dir, real_dir):
            return
        self.open_dirs.add(real_dir)

        album_obj, jobs, sub_album_dirs = self._collect_album(
            album_dir, album_name, output_albums_photos_path, external_root
        )
        pending.append((album_obj, jobs))

        if Config.instance().recursive_albums:
            for sub_album_dir in sub_album_dirs:
                sub_album_name = Config.instance().recursive_albums_name_pattern
                sub_album_name = sub_album_name.replace("{parent_album}", album_name)
                sub_album_name = sub_album_name.replace("{album}", os.path.basename(sub_album_dir))
                self.process_album_path(
                    sub_album_dir, sub_album_name, output_albums_photos_path, external_root, yaml_config, pending
                )

        self.open_dirs.discard(real_dir)

        if standalone:
            self.finish_albums(pending, yaml_config)

    def _links_back(self, album_dir, real_dir):
        """True, with a message, if album_dir leads to a folder being walked or to one above it.

        Such a symlink would recurse forever or climb out of the input folder. Other links, including a second
        path to the same folder, are ordinary albums.
        """
        if any(_is_same_or_above(real_dir, open_dir) for open_dir in self.open_dirs):
            print(
                f"[yellow]Skipping [magenta]{album_dir}[/magenta]: "
                "links back to the input folder, a parent album or a folder above them[/yellow]"
            )
            return True
        return False

    def _collect_album(self, album_dir, album_name, output_albums_photos_path, external_root):
        """Make the album's output folder and list its work. Return the album, its photo jobs and its sub-folders."""
        unique_album_slug = find_unique_slug(self.slugs, self.slugs_lock, album_name)
        print(
            f"Importing [magenta]{album_dir}[/magenta] as [green]{album_name}[/green] ([yellow]{unique_album_slug}[/yellow])"
        )

        album_name_folder = os.path.basename(unique_album_slug)
        album_folder = os.path.join(output_albums_photos_path, album_name_folder)
        external_path = posixpath.join(external_root, album_name_folder)
        os.makedirs(album_folder, exist_ok=True)

        entries = [entry for entry in _entries(album_dir) if not _is_hidden(entry)]
        photo_files = [entry for entry in entries if is_supported_photo(entry)]
        sub_album_dirs = [entry for entry in entries if is_supported_album(entry)]

        jobs = _photo_jobs(photo_files, external_path, album_folder)
        print(f"Found [cyan]{len(jobs)}[/cyan] photos to process")
        if len(jobs) == 0:
            print("[yellow]No photos found in this album[/yellow]")
        return Album(album_name, unique_album_slug), jobs, sub_album_dirs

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
