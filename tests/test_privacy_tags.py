"""The EXIF allow-lists are written with Pillow's tag names. They must equal the plain tag numbers they replaced."""

from fussel.generator.privacy.exif import _BASE_TAGS, _SHOT_TAGS

_TEXT = (2,)
_NUMBER = (1, 3, 4, 5, 8, 9, 10, 11, 12)
_VERSION = (7,)

BASE_TAGS = {
    271: _TEXT,
    272: _TEXT,
    274: _NUMBER,
    282: _NUMBER,
    283: _NUMBER,
    296: _NUMBER,
    305: _TEXT,
    306: _TEXT,
    315: _TEXT,
    531: _NUMBER,
    33432: _TEXT,
    34665: (4, 13),
}
SHOT_TAGS = {
    **dict.fromkeys((36867, 36868, 37520, 37521, 37522, 42035, 42036), _TEXT),
    **dict.fromkeys((36864, 37121, 40960), _VERSION),
    **dict.fromkeys(
        (33434, 33437, 34850, 34855, 34864, 37377, 37378, 37379, 37380, 37381, 37382, 37383, 37384, 37385, 37386)
        + (40961, 40962, 40963, 41495, 41985, 41986, 41987, 41988, 41989, 41990, 41991, 41992, 41993, 41994, 42034),
        _NUMBER,
    ),
}


def test_base_tags_are_unchanged():
    assert {int(tag): kinds for tag, kinds in _BASE_TAGS.items()} == BASE_TAGS


def test_shot_tags_are_unchanged():
    assert {int(tag): kinds for tag, kinds in _SHOT_TAGS.items()} == SHOT_TAGS
