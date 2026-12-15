import os
import re
from urllib.parse import quote

from slugify import slugify

from .config import Config


def is_supported_album(path):
    folder_name = os.path.basename(path)
    return not folder_name.startswith(".") and os.path.isdir(path)


def extract_extension(path):
    return os.path.splitext(path)[1].lower()


def is_supported_photo(path):
    ext = extract_extension(path)
    return ext in Config.instance().supported_extensions


# "https://host:port" or "//host" at the start of a URL
URL_ORIGIN = re.compile(r"^(?:[a-zA-Z][a-zA-Z0-9+.-]*:)?//[^/]*")


def quote_url(url):
    """URL-encode a URL built from site.http_root.

    http_root may be a path ("/my/album/") or a full URL ("https://example.com/my/album/"). The
    scheme and host are kept as they are and only the path after them is encoded.
    """
    match = URL_ORIGIN.match(url)
    origin = match.group(0) if match else ""
    # Repeated slashes in the path would be a different key on some hosts, as normpath used to clean them up
    return origin + quote(re.sub("/{2,}", "/", url[len(origin) :]))


def find_unique_slug(slugs, lock, name):

    slug = slugify(name, allow_unicode=False, max_length=0, word_boundary=True, separator="-", save_order=True)
    if not slug:
        # Names with nothing to transliterate (only emoji or symbols) would otherwise get an
        # empty slug, which puts their files in the parent folder and breaks their URLs
        slug = "untitled"
    lock.acquire()
    try:
        if slug not in slugs:
            slugs.add(slug)
            return slug
        count = 1
        while True:
            new_slug = slug + "-" + str(count)
            if new_slug not in slugs:
                slug = new_slug
                break
            count += 1

        slugs.add(slug)
        return slug
    finally:
        lock.release()
