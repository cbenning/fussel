"""
Tests for scripts/release_version.sh, which turns a release tag into the package version in publish.yml.
"""

import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "scripts" / "release_version.sh"


def release_version(tag):
    return subprocess.run([str(SCRIPT), tag], capture_output=True, text=True)


@pytest.mark.parametrize(
    "tag, version",
    [
        ("3.3.1", "3.3.1"),
        ("v3.3.1", "3.3.1"),
        ("v10.20.30", "10.20.30"),
        # PEP 440 pre-releases
        ("v3.4.0rc1", "3.4.0rc1"),
        ("v3.4.0a1", "3.4.0a1"),
        ("v3.4.0b2", "3.4.0b2"),
        # SemVer pre-releases, which the Docker workflow also accepts, normalised to PEP 440
        ("v3.4.0-rc.1", "3.4.0rc1"),
        ("v3.4.0-rc1", "3.4.0rc1"),
        ("v3.4.0-alpha.1", "3.4.0a1"),
        ("v3.4.0-beta.2", "3.4.0b2"),
    ],
)
def test_valid_tags(tag, version):
    result = release_version(tag)

    assert result.returncode == 0, result.stderr
    assert result.stdout == f"{version}\n"


@pytest.mark.parametrize(
    "tag",
    ["", "v3.3", "3.3.1.4", "latest", "v3.4.0-rc", "v3.4.0-foo.1", "v3.4.0rc1\n", "3.3.1; rm -rf /"],
)
def test_invalid_tags(tag):
    result = release_version(tag)

    assert result.returncode != 0
    assert result.stdout == ""
    assert "is not a version" in result.stderr
