"""Android Motion Photos: an MP4 appended after the JPEG, described by XMP.

A Motion Photo is a JPEG whose XMP packet declares ``GCamera:MotionPhoto=1``
and a Container directory whose MotionPhoto item (``Semantic=MotionPhoto``,
``Mime=video/mp4``) locates the video at the end of the file:
``start = file_size - Padding - Length``. Older files instead carry
``GCamera:MicroVideoOffset``, the distance from the end of the file to the
start of the video. Either way the candidate bytes must start with an MP4
``ftyp`` box before they are trusted.

Cleaning a Motion Photo therefore has three steps: take the video out,
clean the still with the usual allow-list rebuild, then put the video back
behind a freshly written container description. The description is rebuilt
from scratch (Primary + MotionPhoto items only), so nothing from the
original XMP packet survives into the published file.
"""

import re

_XMP_HEADER = b"http://ns.adobe.com/xap/1.0/\x00"
_MOTION_FLAG = re.compile(r"GCamera:MotionPhoto\s*=\s*[\"']?1\b")
_MICRO_VIDEO_OFFSET = re.compile(r"(?:GCamera:)?MicroVideoOffset\s*=\s*[\"']?(\d+)")
_ITEM_BLOCKS = (
    re.compile(
        r"<(?P<tag>(?:[A-Za-z_][\w.-]*:)?li)\b(?P<attrs>[^>]*?)"
        r"(?:/>|>(?P<body>.*?)</(?P=tag)\s*>)",
        re.S,
    ),
    re.compile(
        r"<(?P<tag>(?:[A-Za-z_][\w.-]*:)?Item)\b(?P<attrs>[^>]*?)"
        r"(?:/>|>(?P<body>.*?)</(?P=tag)\s*>)",
        re.S,
    ),
)


def _xmp_packet(data):
    """The first XMP packet in a JPEG, or None. Stops at the image data."""
    if not data.startswith(b"\xff\xd8"):
        return None
    position = 2
    while position + 4 <= len(data):
        if data[position] != 0xFF:
            return None
        marker = data[position + 1]
        if marker in (0xDA, 0xD9):  # scan data or end of image: metadata is over
            return None
        length = int.from_bytes(data[position + 2 : position + 4], "big")
        if length < 2 or position + 2 + length > len(data):
            return None
        body = data[position + 4 : position + 2 + length]
        if marker == 0xE1 and body.startswith(_XMP_HEADER):
            return body[len(_XMP_HEADER) :]
        position += 2 + length
    return None


def _attr(attrs, name):
    match = re.search(rf"(?:[A-Za-z_][\w.-]*:)?{name}\s*=\s*([\"'])(.*?)\1", attrs, re.S)
    return match.group(2) if match else None


def _child(body, name):
    if not body:
        return None
    match = re.search(
        rf"<(?:[A-Za-z_][\w.-]*:)?{name}\b[^>]*>(.*?)</(?:[A-Za-z_][\w.-]*:)?{name}\s*>",
        body,
        re.S,
    )
    if not match:
        return None
    value = re.sub(r"<[^>]+>", "", match.group(1)).strip()
    return value or None


def _field(attrs, body, name):
    value = _attr(attrs, name)
    return value.strip() if value is not None else _child(body, name)


def _container_tail(text):
    """(length, padding) of the MotionPhoto item, or None.

    Item fields may be attributes or child elements, in any order. Only an
    item that is both Semantic=MotionPhoto and Mime=video/mp4 counts, so a
    GainMap or DepthMap item in the same directory is never mistaken for
    the video.
    """
    for block_re in _ITEM_BLOCKS:
        for match in block_re.finditer(text):
            attrs = match.group("attrs") or ""
            body = match.group("body")
            if _field(attrs, body, "Semantic") != "MotionPhoto":
                continue
            if _field(attrs, body, "Mime") != "video/mp4":
                continue
            length = _field(attrs, body, "Length")
            padding = _field(attrs, body, "Padding")
            if length and padding and length.isdigit() and padding.isdigit():
                return int(length), int(padding)
    return None


def motion_bounds(data):
    """Absolute (start, end) of the embedded MP4 in a JPEG, or None."""
    packet = _xmp_packet(data)
    if packet is None:
        return None
    text = packet.decode("utf-8", "ignore")
    if not _MOTION_FLAG.search(text):
        return None
    legacy = _MICRO_VIDEO_OFFSET.search(text)
    if legacy:
        offset = int(legacy.group(1))
        if 12 < offset < len(data):
            return len(data) - offset, len(data)
    tail = _container_tail(text)
    if tail is None:
        return None
    length, padding = tail
    start = len(data) - padding - length
    end = start + length
    if length >= 12 and 0 <= start < end <= len(data):
        return start, end
    return None


def extract_motion(data):
    """The embedded MP4 bytes of a Motion Photo, or None if there is none."""
    bounds = motion_bounds(data)
    if bounds is None:
        return None
    start, end = bounds
    candidate = data[start:end]
    if len(candidate) < 12 or candidate[4:8] != b"ftyp":
        return None
    return candidate


def _container_xmp(video_length):
    """A minimal XMP packet describing a Primary image + MotionPhoto video."""
    return (
        '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        '<rdf:Description rdf:about=""'
        ' xmlns:GCamera="http://ns.google.com/photos/1.0/camera/"'
        ' xmlns:Container="http://ns.google.com/photos/1.0/container/"'
        ' xmlns:Item="http://ns.google.com/photos/1.0/container/item/"'
        ' GCamera:MotionPhoto="1" GCamera:MotionPhotoVersion="1"'
        ' GCamera:MotionPhotoPresentationTimestampUs="-1">'
        "<Container:Directory><rdf:Seq>"
        '<rdf:li rdf:parseType="Resource">'
        "<Container:Item>"
        '<Item:Mime>image/jpeg</Item:Mime>'
        '<Item:Semantic>Primary</Item:Semantic>'
        '<Item:Length>0</Item:Length><Item:Padding>0</Item:Padding>'
        "</Container:Item></rdf:li>"
        '<rdf:li rdf:parseType="Resource">'
        "<Container:Item>"
        '<Item:Mime>video/mp4</Item:Mime>'
        '<Item:Semantic>MotionPhoto</Item:Semantic>'
        f"<Item:Length>{video_length}</Item:Length><Item:Padding>0</Item:Padding>"
        "</Container:Item></rdf:li>"
        "</rdf:Seq></Container:Directory>"
        "</rdf:Description></rdf:RDF></x:xmpmeta>"
    ).encode("utf-8")


def attach_motion(still, video):
    """Append ``video`` to a cleaned JPEG still as a valid Motion Photo.

    The container description is inserted as the first APP1 segment after
    the SOI marker; the video bytes follow the still's EOI marker.
    """
    body = _XMP_HEADER + _container_xmp(len(video))
    segment = b"\xff\xe1" + (len(body) + 2).to_bytes(2, "big") + body
    return still[:2] + segment + still[2:] + video
