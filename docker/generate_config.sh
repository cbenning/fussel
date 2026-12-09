#!/usr/bin/env bash
# Render a config.yml from the environment variables, using the given template.
# Usage: generate_config.sh <template> > config.yml
#
# The template quotes and escapes string values itself (the q macro), and leaves booleans and numbers
# unquoted so they keep their YAML type. Because those are inserted raw, every value is checked here
# first: anything that is not a plain boolean or number, or a string with a line break, could change
# the structure of the YAML, so the script refuses it. Empty values are allowed and use the default.
set -e

fail() {
    echo "Error: $1" >&2
    exit 1
}

for var in OVERWRITE EXIF_TRANSPOSE EXIF_GPS ALLOW_DOWNLOAD RECURSIVE FACE_TAG_ENABLE WATERMARK_ENABLE; do
    # The words YAML reads as a boolean, in any case, as before this check existed
    case "${!var,,}" in
        "" | true | false | yes | no | on | off) ;;
        *) fail "${var} must be True or False, got '${!var}'" ;;
    esac
done

if [[ -n "${PARALLEL_TASKS}" && ! "${PARALLEL_TASKS}" =~ ^[1-9][0-9]*$ ]]; then
    fail "PARALLEL_TASKS must be a whole number of 1 or more, got '${PARALLEL_TASKS}'"
fi

if [[ -n "${JPEG_QUALITY}" && ! "${JPEG_QUALITY}" =~ ^([1-9]|[1-8][0-9]|9[0-5])$ ]]; then
    fail "JPEG_QUALITY must be a whole number from 1 to 95, got '${JPEG_QUALITY}'"
fi

if [[ -n "${WATERMARK_SIZE_RATIO}" && ! "${WATERMARK_SIZE_RATIO}" =~ ^((0|[1-9][0-9]*)(\.[0-9]*)?|\.[0-9]+)$ ]]; then
    fail "WATERMARK_SIZE_RATIO must be a number such as 0.3, got '${WATERMARK_SIZE_RATIO}'"
fi

for var in INPUT_PATH OUTPUT_PATH RECURSIVE_NAME_PATTERN WATERMARK_PATH SITE_ROOT SITE_TITLE; do
    if [[ "${!var}" == *$'\n'* || "${!var}" == *$'\r'* ]]; then
        fail "${var} must not contain a line break"
    fi
done

jinja2 \
    -D INPUT_PATH="${INPUT_PATH}" \
    -D OUTPUT_PATH="${OUTPUT_PATH}" \
    -D OVERWRITE="${OVERWRITE}" \
    -D EXIF_TRANSPOSE="${EXIF_TRANSPOSE}" \
    -D ALLOW_DOWNLOAD="${ALLOW_DOWNLOAD}" \
    -D EXIF_GPS="${EXIF_GPS}" \
    -D RECURSIVE="${RECURSIVE}" \
    -D RECURSIVE_NAME_PATTERN="${RECURSIVE_NAME_PATTERN}" \
    -D FACE_TAG_ENABLE="${FACE_TAG_ENABLE}" \
    -D WATERMARK_ENABLE="${WATERMARK_ENABLE}" \
    -D WATERMARK_PATH="${WATERMARK_PATH}" \
    -D WATERMARK_SIZE_RATIO="${WATERMARK_SIZE_RATIO}" \
    -D SITE_ROOT="${SITE_ROOT}" \
    -D SITE_TITLE="${SITE_TITLE}" \
    -D PARALLEL_TASKS="${PARALLEL_TASKS}" \
    "$1" < /dev/null
