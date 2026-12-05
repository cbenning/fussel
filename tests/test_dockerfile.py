"""
Static checks on docker/Dockerfile for mistakes that only show up when the image is run.
"""

from pathlib import Path

DOCKERFILE = Path(__file__).parent.parent / "docker" / "Dockerfile"


def test_every_uv_sync_installs_the_docker_extra():
    # docker/generate_config.sh runs the jinja2 command, which only the "docker" extra installs.
    # A later `uv sync` without the extra removes it again, so every one needs it.
    syncs = [line for line in DOCKERFILE.read_text().splitlines() if line.startswith("RUN uv sync")]

    assert syncs
    for line in syncs:
        assert "--extra docker" in line, line
