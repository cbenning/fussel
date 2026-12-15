"""Where to crop a person's thumbnail around a detected face."""

# Smallest face box, in pixels, used when cropping a person's thumbnail
MIN_FACE_SIDE = 16
# The crop is widened or heightened towards this width / height ratio ...
TARGET_RATIO = 4 / 3
# ... and then grown on all sides until it is this many times as wide as the face box, if there is room
TARGET_GROWTH = 2.5


def _widen(left, top, right, bottom, image_width, target_ratio):
    """Move the left and right edges out, one pixel each, until the box is wide enough or reaches the image edge."""
    height = bottom - top
    while (right - left + 1) / height < target_ratio and left - 1 > 0 and right + 1 < image_width:
        left -= 1
        right += 1
    return left, top, right, bottom


def _heighten(left, top, right, bottom, image_height, target_ratio):
    """Move the top and bottom edges out, one pixel each, until the box is tall enough or reaches the image edge."""
    width = right - left + 1
    while width / (bottom - top) > target_ratio and top - 1 > 0 and bottom + 1 < image_height:
        top -= 1
        bottom += 1
    return left, top, right, bottom


def _grow(left, top, right, bottom, image_width, image_height, target_growth):
    """Move all four edges out, one pixel each, until the box is `target_growth` times as wide as it was."""
    original_width = right - left
    while (
        (right - left + 1) / original_width < target_growth
        and top - 1 > 0
        and bottom + 1 < image_height
        and left - 1 > 0
        and right + 1 < image_width
    ):
        top -= 1
        bottom += 1
        left -= 1
        right += 1
    return left, top, right, bottom


def _fit_span(start, end, size):
    """Fit the span from start to end inside 0 to size - 1: first shift it, so it keeps its length, then clamp."""
    if start < 0:
        end -= start
        start = 0
    if end >= size:
        start -= end - size + 1
        end = size - 1

    start = max(0, min(start, size - 1))
    end = max(start + 1, min(end, size - 1))
    return start, end


def calculate_face_crop_dimensions(input_size, face_size, face_position):
    """The (left, top, right, bottom) of a 4:3 thumbnail around a face.

    `face_size` and `face_position` are the face box's size and centre as fractions of the image.
    """
    image_width, image_height = input_size

    x = int(image_width * float(face_position[0]))
    y = int(image_height * float(face_position[1]))
    # A face box only a few pixels across would otherwise grow into a full-width strip 1 px high
    min_side = min(MIN_FACE_SIDE, image_width, image_height)
    width = max(int(image_width * float(face_size[0])), min_side)
    height = max(int(image_height * float(face_size[1])), min_side)

    left = x - int(width / 2) + 1
    right = x + int(width / 2) - 1
    top = y - int(height / 2) + 1
    bottom = y + int(height / 2) - 1

    current_ratio = (right - left + 1) / (bottom - top + 1)
    if current_ratio < TARGET_RATIO:
        left, top, right, bottom = _widen(left, top, right, bottom, image_width, TARGET_RATIO)
    elif current_ratio > TARGET_RATIO:
        left, top, right, bottom = _heighten(left, top, right, bottom, image_height, TARGET_RATIO)

    left, top, right, bottom = _grow(left, top, right, bottom, image_width, image_height, TARGET_GROWTH)

    left, right = _fit_span(left, right, image_width)
    top, bottom = _fit_span(top, bottom, image_height)
    return left, top, right, bottom
