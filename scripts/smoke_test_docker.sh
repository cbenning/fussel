#!/usr/bin/env bash
# Run a built Docker image on a tiny album and check that it produced a gallery.
#
# Usage: scripts/smoke_test_docker.sh IMAGE
# Set DOCKER to use another client (e.g. DOCKER=podman), and DOCKER_RUN_ARGS to pass extra
# `run` options (e.g. DOCKER_RUN_ARGS="--security-opt label=disable" on SELinux hosts).
set -euo pipefail

IMAGE="${1:?usage: $0 IMAGE}"
read -ra DOCKER <<< "${DOCKER:-docker}"
read -ra RUN_ARGS <<< "${DOCKER_RUN_ARGS:-}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK" 2>/dev/null || true' EXIT

mkdir -p "$WORK/photos/Trip" "$WORK/site"

# Make the sample photos with the image's own Pillow. They go to stdout, so no file permissions are involved.
for spec in "one 1600 1000 teal" "two 800 1200 orange"; do
  read -r name width height colour <<< "$spec"
  "${DOCKER[@]}" run --rm "${RUN_ARGS[@]}" --entrypoint /fussel/.venv/bin/python "$IMAGE" -c \
    "import sys; from PIL import Image; Image.new('RGB', ($width, $height), '$colour').save(sys.stdout.buffer, 'JPEG')" \
    > "$WORK/photos/Trip/$name.jpg"
done

"${DOCKER[@]}" run --rm "${RUN_ARGS[@]}" \
  -e INPUT_PATH=/input \
  -e OUTPUT_PATH=/output \
  -e PARALLEL_TASKS=2 \
  -e SITE_TITLE="Smoke Test" \
  -e PUID="$(id -u)" \
  -e PGID="$(id -g)" \
  -v "$WORK/photos:/input:ro" \
  -v "$WORK/site:/output" \
  "$IMAGE"

for f in index.html static/_gallery/data/site.json static/_gallery/data/albums.json \
         static/_gallery/data/people.json static/_gallery/data/photos.json; do
  [ -s "$WORK/site/$f" ] || { echo "smoke test failed: missing $f" >&2; exit 1; }
done
ls "$WORK/site/assets"/*.js > /dev/null || { echo "smoke test failed: no web app bundle" >&2; exit 1; }
grep -q '"Trip"' "$WORK/site/static/_gallery/data/albums.json" \
  || { echo "smoke test failed: album missing from albums.json" >&2; exit 1; }
# A resized copy is named <width>x<height>_<photo>; the copied original ("original_one-jpg.jpg") does not count
for photo in one two; do
  ls "$WORK/site/static/_gallery/albums/trip/"[0-9]*x[0-9]*_"$photo"-jpg.jpg > /dev/null 2>&1 \
    || { echo "smoke test failed: no resized copy of $photo.jpg" >&2; exit 1; }
done

echo "smoke test passed: $IMAGE"
