#!/usr/bin/env bash
# Container entry point: render the config from the environment, then generate the gallery.
#
# Started as root (the default) with PUID and/or PGID set, it hands the output folder to that
# user and group and runs the generator as them, so even a failed run leaves no root-owned files.
# Started with `docker run --user UID:GID`, it runs as that user; the output folder must then
# already be writable by them. Without either, it runs as root, as before.
set -euo pipefail

export PATH="/fussel/.venv/bin:${PATH}"

# /fussel belongs to root, so write the config where any user can
CONFIG="${TMPDIR:-/tmp}/fussel-config.yml"

cd /fussel

echo "Generating yaml config..."
/generate_config.sh /template_config.yml > "${CONFIG}"
cat "${CONFIG}"

if [[ "$(id -u)" == 0 && ( -n "${PUID:-}" || -n "${PGID:-}" ) ]]; then
    uid="${PUID:-0}"
    gid="${PGID:-0}"
    output="${OUTPUT_PATH:-site/}"

    mkdir -p -- "${output}"
    # Only re-own what is not theirs yet, such as files left by older images that generated as root
    echo "Fixing output directory permissions..."
    find "${output}" \( ! -user "${uid}" -o ! -group "${gid}" \) -exec chown -h "${uid}:${gid}" {} +

    echo "Generating as ${uid}:${gid}..."
    exec su-exec "${uid}:${gid}" python -m fussel.fussel --config "${CONFIG}"
fi

# exec, so the generator receives signals such as the SIGTERM from `docker stop`
exec python -m fussel.fussel --config "${CONFIG}"
