"""
Face tags on photos that are turned upright by their EXIF orientation.

MWG face areas are relative to the stored pixels, but the gallery shows the upright copies,
so the areas have to be turned with the picture.
"""

import pytest
from PIL import Image, ImageDraw

from fussel.generator.people import People
from fussel.generator.photo import Photo
from tests.test_format_support import TestExifOrientation, init_config, make_exif

UPRIGHT = TestExifOrientation.UPRIGHT
# The transpose that takes the upright picture back to the stored pixels
STORED = dict(UPRIGHT)
STORED[6], STORED[8] = UPRIGHT[8], UPRIGHT[6]

UPRIGHT_SIZE = (300, 400)
FACE_BOX = (45, 50, 105, 170)  # left, top, right, bottom on the upright picture
FACE_AREA = {"x": 0.25, "y": 0.275, "w": 0.2, "h": 0.3}  # the same box as fractions


def upright_picture():
    picture = Image.new("RGB", UPRIGHT_SIZE, "white")
    ImageDraw.Draw(picture).rectangle((FACE_BOX[0], FACE_BOX[1], FACE_BOX[2] - 1, FACE_BOX[3] - 1), fill="red")
    return picture


def stored_picture(orientation):
    picture = upright_picture()
    return picture if STORED[orientation] is None else picture.transpose(STORED[orientation])


def area_of_red(picture):
    """The MWG area of the red box as it lies in a picture."""
    left, top, right, bottom = picture.split()[1].point(lambda v: 255 if v < 128 else 0).getbbox()
    width, height = picture.size
    return {
        "x": (left + right) / 2 / width,
        "y": (top + bottom) / 2 / height,
        "w": (right - left) / width,
        "h": (bottom - top) / height,
    }


def face_xmp(area, extra=""):
    return (
        '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" '
        'xmlns:mwg-rs="http://www.metadataworkinggroup.com/schemas/regions/" '
        'xmlns:stArea="http://ns.adobe.com/xmp/sType/Area#" '
        'xmlns:stDim="http://ns.adobe.com/xap/1.0/sType/Dimensions#">'
        f'<rdf:Description>{extra}<rdf:Description mwg-rs:type="Face" mwg-rs:name="Ada">'
        f'<mwg-rs:Area stArea:x="{area["x"]}" stArea:y="{area["y"]}" stArea:w="{area["w"]}" stArea:h="{area["h"]}"/>'
        "</rdf:Description></rdf:Description></rdf:RDF></x:xmpmeta>"
    ).encode()


def tag_faces(tmp_path, picture, xmp, exif=None):
    """Save a photo, build it as the gallery does, and return it with its face tags."""
    init_config(**{"gallery.photo_sizes": [[1000, 1000]]})
    path = tmp_path / "face.jpg"
    picture.save(path, xmp=xmp, quality=95, **({"exif": exif} if exif else {}))
    out = tmp_path / "out"
    out.mkdir()
    face_jobs = []
    photo = Photo.process_photo("/ext", str(path), "face.jpg", "face", str(out), face_jobs)
    for job in face_jobs:
        People.instance().detect_faces(photo, *job)
    return photo, out


def is_red(pixel):
    return pixel[0] > 200 and pixel[1] < 60 and pixel[2] < 60


@pytest.mark.parametrize("orientation", sorted(UPRIGHT))
def test_face_tag_and_thumbnail_follow_the_orientation(tmp_path, orientation):
    stored = stored_picture(orientation)

    photo, out = tag_faces(tmp_path, stored, face_xmp(area_of_red(stored)), make_exif(orientation))

    assert photo.faces[0]["geometry"] == pytest.approx(FACE_AREA)
    with Image.open(out / "face_ada_face.jpg") as thumbnail:
        assert is_red(thumbnail.convert("RGB").getpixel((thumbnail.width // 2, thumbnail.height // 2)))


def applied_to(size, as_attributes):
    width, height = size
    if as_attributes:
        return f'<mwg-rs:AppliedToDimensions stDim:w="{width}" stDim:h="{height}" stDim:unit="pixel"/>'
    return (
        '<mwg-rs:AppliedToDimensions rdf:parseType="Resource">'
        f"<stDim:w>{width}</stDim:w><stDim:h>{height}</stDim:h></mwg-rs:AppliedToDimensions>"
    )


@pytest.mark.parametrize("as_attributes", [True, False])
@pytest.mark.parametrize("orientation", [5, 6, 7, 8])
def test_areas_written_for_the_upright_picture_are_left_alone(tmp_path, orientation, as_attributes):
    # Some writers ignore the MWG rule and tag the picture as shown. AppliedToDimensions gives that away.
    xmp = face_xmp(FACE_AREA, applied_to(UPRIGHT_SIZE, as_attributes))

    photo, _ = tag_faces(tmp_path, stored_picture(orientation), xmp, make_exif(orientation))

    assert photo.faces[0]["geometry"] == pytest.approx(FACE_AREA)


@pytest.mark.parametrize("as_attributes", [True, False])
def test_areas_written_for_the_stored_picture_are_turned(tmp_path, as_attributes):
    stored = stored_picture(6)
    xmp = face_xmp(area_of_red(stored), applied_to(stored.size, as_attributes))

    photo, _ = tag_faces(tmp_path, stored, xmp, make_exif(6))

    assert photo.faces[0]["geometry"] == pytest.approx(FACE_AREA)


def test_areas_stay_put_when_the_copies_are_not_turned(tmp_path):
    # An orientation held only in XMP is stripped with the location data, so the copies stay as stored
    picture = upright_picture()
    xmp = face_xmp(FACE_AREA).replace(
        b"<rdf:Description>",
        b'<rdf:Description xmlns:tiff="http://ns.adobe.com/tiff/1.0/" tiff:Orientation="6">',
        1,
    )

    photo, _ = tag_faces(tmp_path, picture, xmp)

    assert (photo.width, photo.height) == picture.size
    assert photo.faces[0]["geometry"] == pytest.approx(FACE_AREA)
