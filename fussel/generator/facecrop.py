"""Where to crop a person's thumbnail around a detected face."""

# Smallest face box, in pixels, used when cropping a person's thumbnail
MIN_FACE_SIDE = 16


def increase_w(left, top, right, bottom, w, h, target_ratio):
    # print("increase width")
    f_l = left
    f_r = right
    f_w = f_r - f_l
    f_h = bottom - top
    next_step_ratio = float((f_w + 1) / f_h)
    # print("%d/%d = %f = %f" % (f_w, f_h, next_step_ratio, target_ratio))
    while next_step_ratio < target_ratio and f_l - 1 > 0 and f_r + 1 < w:
        f_l -= 1
        f_r += 1
        f_w = f_r - f_l
        next_step_ratio = float((f_w + 1) / f_h)
        # print("%d/%d = %f = %f" % (f_w, f_h, next_step_ratio, target_ratio))
    return (f_l, top, f_r, bottom)


def increase_h(left, top, right, bottom, w, h, target_ratio):
    # print("increase height")
    f_t = top
    f_b = bottom
    f_w = right - left
    f_h = f_b - f_t
    next_step_ratio = float((f_w + 1) / f_h)
    # print("%d/%d = %f = %f" % (f_w, f_h, next_step_ratio, target_ratio))
    while next_step_ratio > target_ratio and f_t - 1 > 0 and f_b + 1 < h:
        f_t -= 1
        f_b += 1
        f_h = f_b - f_t  # Recalculate height (f_w stays constant as width doesn't change)
        next_step_ratio = float((f_w + 1) / f_h)
        # print("%d/%d = %f = %f" % (f_w, f_h, next_step_ratio, target_ratio))
    return (left, f_t, right, f_b)


def increase_size(left, top, right, bottom, w, h, target_ratio):
    # print("increase size")
    f_t = top
    f_b = bottom
    f_l = left
    f_r = right
    f_w = f_r - f_l
    original_f_w = f_r - f_l
    next_step_ratio = float((f_w + 1) / original_f_w)
    while next_step_ratio < target_ratio and f_t - 1 > 0 and f_b + 1 < h and f_l - 1 > 0 and f_r + 1 < w:
        f_t -= 1
        f_b += 1
        f_l -= 1
        f_r += 1
        f_w = f_r - f_l
        next_step_ratio = float((f_w + 1) / original_f_w)
        # print("%d/%d = %f = %f" % (f_w, f_h, float((f_w + 1) / original_f_w), target_ratio))
    return (f_l, f_t, f_r, f_b)


def calculate_face_crop_dimensions(input_size, face_size, face_position):

    target_ratio = float(4 / 3)
    target_upsize_ratio = float(2.5)

    x = int(input_size[0] * float(face_position[0]))
    y = int(input_size[1] * float(face_position[1]))
    # A face box only a few pixels across would otherwise grow into a full-width strip 1 px high
    min_side = min(MIN_FACE_SIDE, input_size[0], input_size[1])
    w = max(int(input_size[0] * float(face_size[0])), min_side)
    h = max(int(input_size[1] * float(face_size[1])), min_side)

    left = x - int(w / 2) + 1
    right = x + int(w / 2) - 1
    top = y - int(h / 2) + 1
    bottom = y + int(h / 2) - 1

    # try to increase
    current_ratio = float((right - left + 1) / (bottom - top + 1))
    if current_ratio < target_ratio:  # horizontal expansion needed
        left, top, right, bottom = increase_w(left, top, right, bottom, input_size[0], input_size[1], target_ratio)
    elif current_ratio > target_ratio:  # vertical expansion needed
        left, top, right, bottom = increase_h(left, top, right, bottom, input_size[0], input_size[1], target_ratio)

    # attempt to expand photo
    left, top, right, bottom = increase_size(
        left, top, right, bottom, input_size[0], input_size[1], target_upsize_ratio
    )

    # Clamp to image boundaries to avoid negative values
    if left < 0:
        right = right - left  # Adjust right to maintain width
        left = 0
    if top < 0:
        bottom = bottom - top  # Adjust bottom to maintain height
        top = 0
    if right >= input_size[0]:
        left = left - (right - input_size[0] + 1)  # Adjust left to maintain width
        right = input_size[0] - 1
    if bottom >= input_size[1]:
        top = top - (bottom - input_size[1] + 1)  # Adjust top to maintain height
        bottom = input_size[1] - 1

    # Final clamp to ensure we're within bounds
    left = max(0, min(left, input_size[0] - 1))
    top = max(0, min(top, input_size[1] - 1))
    right = max(left + 1, min(right, input_size[0] - 1))
    bottom = max(top + 1, min(bottom, input_size[1] - 1))

    return left, top, right, bottom
