"""
Check that the current user can read everything the generator reads from the input.

The generator skips a photo it cannot open and still exits successfully. docker/start.sh runs this
first when it generates as a user other than root:  python -m fussel.check_input --config <file>
"""

import os
import stat
import sys

from .fussel import YamlConfig, parse_args
from .generator import Config
from .generator.util import is_supported_photo

MAX_EXAMPLES = 5


def find_unreadable():
    """The input files and folders, and the watermark, that this user is not permitted to read."""
    config = Config.instance()
    unreadable = []

    def check_file(path):
        try:
            with open(path, "rb"):
                pass
        except PermissionError:
            unreadable.append(path)

    def walk(folder, is_album, ancestors):
        try:
            info = os.stat(folder)
            names = sorted(os.listdir(folder))
        except PermissionError:
            unreadable.append(folder)
            return
        key = (info.st_dev, info.st_ino)
        if key in ancestors:  # a symlink back to a parent folder
            return
        for name in names:
            if name.startswith("."):
                continue
            path = os.path.join(folder, name)
            try:
                mode = os.stat(path).st_mode
            except PermissionError:
                unreadable.append(path)
                continue
            except OSError:
                continue  # broken or circular link, not a permission problem
            if stat.S_ISDIR(mode):
                # Folders in the input root are albums, folders inside those only count with recursion on
                if not is_album or config.recursive_albums:
                    walk(path, True, ancestors | {key})
            # Photos directly in the input root are not part of any album
            elif is_album and stat.S_ISREG(mode) and is_supported_photo(path):
                check_file(path)

    walk(os.path.normpath(config.input_photos_dir), False, frozenset())
    if config.watermark_enabled and os.path.isfile(config.watermark_path):
        check_file(config.watermark_path)
    return unreadable


def main(argv=None):
    args = parse_args(argv)
    Config.init(YamlConfig(args.config))

    unreadable = find_unreadable()
    if not unreadable:
        return
    examples = "".join(f"  {path}\n" for path in unreadable[:MAX_EXAMPLES])
    print(
        f"Error: uid {os.geteuid()} (gid {os.getegid()}) is not permitted to read everything the gallery "
        f"needs. Unreadable files or folders: {len(unreadable)}, for example:\n{examples}"
        "Nothing was generated. Give that user read access (folders also need execute permission), set PGID "
        "to a group that has it or add one with --group-add (group_add in compose), or run the container "
        "without PUID, PGID and --user to read the photos as root.",
        file=sys.stderr,
    )
    sys.exit(1)


if __name__ == "__main__":
    main()
