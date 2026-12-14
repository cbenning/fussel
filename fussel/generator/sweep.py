"""
Clean up files that earlier runs, or failed photos, left in <output>/static/_gallery/albums.

Only files physically inside that folder are changed or deleted. Links to folders are never followed,
and a link to a file is replaced or removed itself, never its target.
"""

import os

from rich import print

from .config import Config
from .privacy import TEMPORARY_SUFFIX, scrub_file
from .util import extract_extension

ORIGINAL_PREFIX = "original_"


def _is_within(path, parent):
    # Not os.path.commonpath, which raises for paths on different Windows drives
    return path == parent or path.startswith(os.path.join(parent, ""))


def check_gallery_is_separate(input_dir, output_dir):
    """Stop if cleaning the generated gallery could touch input photos."""
    real_input = os.path.realpath(input_dir)
    gallery = os.path.join(output_dir, "static", "_gallery")
    expected = os.path.join(os.path.realpath(output_dir), "static", "_gallery")
    for folder, plain in ((gallery, expected), (os.path.join(gallery, "albums"), os.path.join(expected, "albums"))):
        real = os.path.realpath(folder)
        # An output folder inside the input folder is fine. An input folder inside the generated gallery,
        # or a link that leads from the gallery into the input folder, is not.
        redirected = real != plain and _is_within(real, real_input)
        if _is_within(real_input, real) or redirected:
            print(
                f"[red]The input folder and the generated gallery overlap:[/red] [magenta]{folder}[/magenta]\n"
                "Set gallery.output_path to a folder that does not contain or link to your input photos."
            )
            raise SystemExit(1)


def _generated_files(albums_dir):
    """Yield (name, path) for every generated image, and every unfinished write, under albums_dir."""
    for folder, subfolders, names in os.walk(albums_dir):
        for subfolder in subfolders:
            if os.path.islink(os.path.join(folder, subfolder)):
                print(
                    f"[yellow]Not cleaning linked folder[/yellow] [magenta]{os.path.join(folder, subfolder)}[/magenta]"
                )
        for name in names:
            if name.endswith(TEMPORARY_SUFFIX) or extract_extension(name) in Config.instance().supported_extensions:
                yield name, os.path.join(folder, name)


def _remove(path, reason):
    print(f"Removing [magenta]{path}[/magenta] ({reason})")
    os.remove(path)


def scrub_gallery(albums_dir):
    """Remove location data from every file already in the gallery, deleting any that cannot be cleaned."""
    for name, path in _generated_files(albums_dir):
        if name.endswith(TEMPORARY_SUFFIX):
            _remove(path, "unfinished file")
        elif not scrub_file(path):
            _remove(path, "cannot be shown to be free of location data")


def remove_unpublished_originals(albums_dir, published):
    """Delete originals that this run did not publish: of removed, hidden or failed photos and removed albums.

    published holds the paths of files in use. A face thumbnail of a person called "original" has the
    same name prefix as an original, so it has to be listed there too.
    """
    keep = {os.path.normpath(path) for path in published}
    for name, path in _generated_files(albums_dir):
        if name.startswith(ORIGINAL_PREFIX) and os.path.normpath(path) not in keep:
            _remove(path, "original no longer published")
