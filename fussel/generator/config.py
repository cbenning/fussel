import os
import sys

DEFAULT_WATERMARK_PATH = "web/src/images/fussel-watermark.png"
# The "fussel" package folder. The web app and the bundled watermark live under it.
PACKAGE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_WATERMARK_SIZE_RATIO = 0.3
DEFAULT_RECURSIVE_ALBUMS_NAME_PATTERN = "{parent_album} > {album}"
DEFAULT_OUTPUT_PATH = "site/"
DEFAULT_SITE_TITLE = "Fussel Gallery"
DEFAULT_PEOPLE_MANIFEST_PHOTOS = 6
DEFAULT_PHOTO_SIZES = [(500, 500), (800, 800), (1024, 1024), (1600, 1600)]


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


class Config:
    _instance: "Config | None" = None
    _yaml_config = None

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
    supported_extensions: tuple[str, ...]
    parallel_tasks: int
    exif_transpose: bool
    exif_gps: bool
    allow_download: bool
    photos_sort_by: str
    photos_sort_order: str
    photo_sizes: list[tuple[int, ...]]

    def __init__(self):
        raise RuntimeError("Call instance() instead")

    @classmethod
    def instance(cls) -> "Config":
        if cls._instance is None:
            cls._instance = cls.__new__(cls)
            # Put any initialization here.
        return cls._instance

    @classmethod
    def init(cls, yaml_config):
        instance = cls.__new__(cls)
        cls._yaml_config = yaml_config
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
        instance.http_root = str(yaml_config.getKey("site.http_root", "/"))
        instance.site_name = str(yaml_config.getKey("site.title", DEFAULT_SITE_TITLE))
        instance.supported_extensions = (".avif", ".jpg", ".jpeg", ".gif", ".png", ".webp")

        _parallel_tasks = (os.cpu_count() or 2) / 2
        if _parallel_tasks < 1:
            _parallel_tasks = 1
        instance.parallel_tasks = int(yaml_config.getKey("gallery.parallel_tasks", _parallel_tasks))

        instance.exif_transpose = get_bool(yaml_config, "gallery.exif_transpose", False)
        # Only true publishes locations: a quoted "false" must not count as set
        instance.exif_gps = str(yaml_config.getKey("gallery.exif.gps", False)).strip().lower() == "true"

        instance.allow_download = get_bool(yaml_config, "gallery.allow_download", True)

        instance.photos_sort_by = str(yaml_config.getKey("gallery.photos.sort_by", "date"))
        instance.photos_sort_order = str(yaml_config.getKey("gallery.photos.sort_order", "desc"))

        _raw_sizes = yaml_config.getKey("gallery.photo_sizes", None)
        if _raw_sizes:
            instance.photo_sizes = [tuple(s) for s in _raw_sizes]
        else:
            instance.photo_sizes = DEFAULT_PHOTO_SIZES
