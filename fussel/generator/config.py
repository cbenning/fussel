import os
import sys

from .singleton import Singleton

DEFAULT_WATERMARK_PATH = "web/src/images/fussel-watermark.png"
# The "fussel" package folder. The web app and the bundled watermark live under it.
PACKAGE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_WATERMARK_SIZE_RATIO = 0.3
DEFAULT_RECURSIVE_ALBUMS_NAME_PATTERN = "{parent_album} > {album}"
DEFAULT_OUTPUT_PATH = "site/"
DEFAULT_SITE_TITLE = "Fussel Gallery"
DEFAULT_PEOPLE_MANIFEST_PHOTOS = 6
DEFAULT_PHOTO_SIZES = [(500, 500), (800, 800), (1024, 1024), (1600, 1600)]
DEFAULT_HTTP_ROOT = "/"
DEFAULT_PHOTOS_SORT_BY = "date"
DEFAULT_PHOTOS_SORT_ORDER = "desc"
VALID_THEMES = ("light", "dark", "dim", "nord", "silk", "coffee", "lofi", "dracula")
VALID_THEME_DEFAULTS = ("auto", "light", "dark")
DEFAULT_THEME_LIGHT = "light"
DEFAULT_THEME_DARK = "dark"
DEFAULT_THEME_DEFAULT = "auto"
DEFAULT_THEME_ALLOW_TOGGLE = True


def parse_choice(key, value, valid_choices):
    """Read a string choice setting strictly against an allowlist."""
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in valid_choices:
            return lowered
    choices_str = ", ".join(valid_choices)
    print(f"Invalid value for {key}: {value!r}. Choose one of: {choices_str}.")
    sys.exit(1)


def resolve_watermark_path(path):
    """Find the watermark image for a configured path.

    A relative path is looked up in the current directory first, then in the fussel package
    folder, where the bundled watermark lives. The default path is relative to the package
    folder, but the process usually runs from somewhere else (the Docker image runs from /).
    """
    if os.path.isabs(path) or os.path.exists(path):
        return path
    packaged = os.path.join(PACKAGE_DIR, path)
    return packaged if os.path.exists(packaged) else path


TRUE_STRINGS = ("true", "yes", "on")
FALSE_STRINGS = ("false", "no", "off")


def parse_bool(key, value):
    """Read a boolean setting strictly.

    bool("false") is True, so a quoted "false" used to switch an option on. Accept real booleans and
    the strings true/false/yes/no/on/off in any case; anything else is a config error.
    """
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in TRUE_STRINGS:
            return True
        if lowered in FALSE_STRINGS:
            return False
    print(f"Invalid value for {key}: {value!r}. Use true or false.")
    sys.exit(1)


def get_bool(yaml_config, key, default):
    return parse_bool(key, yaml_config.getKey(key, default))


class Config(Singleton):
    # Set by init(). Declared here so type checkers and editors know the attribute names and types.
    input_photos_dir: str
    people_enabled: bool
    people_manifest_photos: int
    albums_enabled: bool
    photos_enabled: bool
    watermark_enabled: bool
    watermark_path: str
    watermark_ratio: float
    recursive_albums: bool
    recursive_albums_name_pattern: str
    overwrite: bool
    output_path: str
    http_root: str
    site_name: str
    theme_light: str
    theme_dark: str
    theme_default: str
    theme_allow_toggle: bool
    supported_extensions: tuple[str, ...]
    parallel_tasks: int
    exif_gps: bool
    allow_download: bool
    photos_sort_by: str
    photos_sort_order: str
    photo_sizes: list[tuple[int, ...]]

    @classmethod
    def init(cls, yaml_config):
        instance = cls.__new__(cls)
        cls._populate_instance(instance, yaml_config)
        cls._instance = instance

    @classmethod
    def _populate_instance(cls, instance, yaml_config):
        instance.input_photos_dir = str(yaml_config.getKey("gallery.input_path"))
        instance.people_enabled = get_bool(yaml_config, "gallery.people.enable", True)
        instance.people_manifest_photos = int(
            yaml_config.getKey("gallery.people.manifest_photos", DEFAULT_PEOPLE_MANIFEST_PHOTOS)
        )
        instance.albums_enabled = get_bool(yaml_config, "gallery.albums.enable", True)
        instance.photos_enabled = get_bool(yaml_config, "gallery.photos.enable", True)
        instance.watermark_enabled = get_bool(yaml_config, "gallery.watermark.enable", True)
        instance.watermark_path = resolve_watermark_path(
            str(yaml_config.getKey("gallery.watermark.path", DEFAULT_WATERMARK_PATH))
        )
        instance.watermark_ratio = float(
            yaml_config.getKey("gallery.watermark.size_ratio", DEFAULT_WATERMARK_SIZE_RATIO)
        )
        instance.recursive_albums = get_bool(yaml_config, "gallery.albums.recursive", True)
        instance.recursive_albums_name_pattern = str(
            yaml_config.getKey("gallery.albums.recursive_name_pattern", DEFAULT_RECURSIVE_ALBUMS_NAME_PATTERN)
        )
        instance.overwrite = get_bool(yaml_config, "gallery.overwrite", False)
        instance.output_path = os.path.abspath(str(yaml_config.getKey("gallery.output_path", DEFAULT_OUTPUT_PATH)))
        instance.http_root = str(yaml_config.getKey("site.http_root", DEFAULT_HTTP_ROOT))
        instance.site_name = str(yaml_config.getKey("site.title", DEFAULT_SITE_TITLE))
        instance.theme_light = parse_choice(
            "site.theme.light",
            yaml_config.getKey("site.theme.light", DEFAULT_THEME_LIGHT),
            VALID_THEMES,
        )
        instance.theme_dark = parse_choice(
            "site.theme.dark",
            yaml_config.getKey("site.theme.dark", DEFAULT_THEME_DARK),
            VALID_THEMES,
        )
        instance.theme_default = parse_choice(
            "site.theme.default",
            yaml_config.getKey("site.theme.default", DEFAULT_THEME_DEFAULT),
            VALID_THEME_DEFAULTS,
        )
        instance.theme_allow_toggle = get_bool(yaml_config, "site.theme.allow_toggle", DEFAULT_THEME_ALLOW_TOGGLE)
        instance.supported_extensions = (".avif", ".jpg", ".jpeg", ".gif", ".png", ".webp")

        default_parallel_tasks = max(1, (os.cpu_count() or 2) // 2)
        instance.parallel_tasks = int(yaml_config.getKey("gallery.parallel_tasks", default_parallel_tasks))

        # Only true publishes locations: a quoted "false" must not count as set
        instance.exif_gps = str(yaml_config.getKey("gallery.exif.gps", False)).strip().lower() == "true"

        instance.allow_download = get_bool(yaml_config, "gallery.allow_download", True)

        instance.photos_sort_by = str(yaml_config.getKey("gallery.photos.sort_by", DEFAULT_PHOTOS_SORT_BY))
        instance.photos_sort_order = str(yaml_config.getKey("gallery.photos.sort_order", DEFAULT_PHOTOS_SORT_ORDER))

        raw_sizes = yaml_config.getKey("gallery.photo_sizes", None)
        if raw_sizes:
            instance.photo_sizes = [tuple(size) for size in raw_sizes]
        else:
            instance.photo_sizes = DEFAULT_PHOTO_SIZES
