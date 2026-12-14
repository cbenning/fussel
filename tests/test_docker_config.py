"""
Tests for the Docker config generation (docker/generate_config.sh + docker/template_config.yml).
"""

import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from jinja2 import Environment, meta

DOCKER_DIR = Path(__file__).parent.parent / "docker"
VENV_BIN = Path(sys.executable).parent

# Environment variable -> where it ends up in config.yml
STRING_VARS = {
    "INPUT_PATH": ("gallery", "input_path"),
    "OUTPUT_PATH": ("gallery", "output_path"),
    "RECURSIVE_NAME_PATTERN": ("gallery", "albums", "recursive_name_pattern"),
    "WATERMARK_PATH": ("gallery", "watermark", "path"),
    "SITE_ROOT": ("site", "http_root"),
    "SITE_TITLE": ("site", "title"),
}

DEFAULTS = {
    "OUTPUT_PATH": "site/",
    "RECURSIVE_NAME_PATTERN": "{parent_album} > {album}",
    "WATERMARK_PATH": "web/src/images/fussel-watermark.png",
    "SITE_ROOT": "/",
    "SITE_TITLE": "Fussel Gallery",
}

AWKWARD_STRINGS = [
    "{parent_album} > {album}",
    '"{parent_album} > {album}"',  # what docker compose passes for a quoted default
    'Dad\'s "best" photos',
    "back\\slash",
    "key: value # not a comment",
    "null",
    "Ünïcödé 日本 🎉",
]


def render(**env):
    """Run generate_config.sh with only the given environment variables and return the parsed config."""
    if not (VENV_BIN / "jinja2").exists():
        pytest.skip("jinja2-cli is not installed")

    result = subprocess.run(
        [str(DOCKER_DIR / "generate_config.sh"), str(DOCKER_DIR / "template_config.yml")],
        env={"PATH": f"{VENV_BIN}:/usr/bin:/bin", "INPUT_PATH": "/input", **env},
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    return yaml.safe_load(result.stdout)


def lookup(config, path):
    for key in path:
        config = config[key]
    return config


def test_defaults_when_nothing_is_set():
    config = render()

    assert config["gallery"]["input_path"] == "/input"
    for var, expected in DEFAULTS.items():
        assert lookup(config, STRING_VARS[var]) == expected, var
    assert config["gallery"]["overwrite"] is False
    assert config["gallery"]["exif_transpose"] is False
    assert config["gallery"]["exif"]["gps"] is False
    assert config["gallery"]["parallel_tasks"] == 1
    assert config["gallery"]["albums"]["recursive"] is True
    assert config["gallery"]["people"]["enable"] is True
    assert config["gallery"]["watermark"]["enable"] is True
    assert config["gallery"]["watermark"]["size_ratio"] == 0.3


def test_non_string_values_keep_their_type():
    config = render(
        OVERWRITE="True",
        EXIF_TRANSPOSE="True",
        ALLOW_DOWNLOAD="False",
        EXIF_GPS="True",
        RECURSIVE="False",
        FACE_TAG_ENABLE="False",
        WATERMARK_ENABLE="False",
        WATERMARK_SIZE_RATIO="0.5",
        PARALLEL_TASKS="4",
    )

    assert config["gallery"]["overwrite"] is True
    assert config["gallery"]["exif_transpose"] is True
    assert config["gallery"]["allow_download"] is False
    assert config["gallery"]["exif"]["gps"] is True
    assert config["gallery"]["albums"]["recursive"] is False
    assert config["gallery"]["people"]["enable"] is False
    assert config["gallery"]["watermark"]["enable"] is False
    assert config["gallery"]["watermark"]["size_ratio"] == 0.5
    assert config["gallery"]["parallel_tasks"] == 4


@pytest.mark.parametrize("value", AWKWARD_STRINGS)
def test_string_values_round_trip_unchanged(value):
    config = render(SITE_TITLE=value)

    assert config["site"]["title"] == value


@pytest.mark.parametrize("var", sorted(STRING_VARS))
def test_every_string_variable_is_escaped(var):
    value = 'Dad\'s "best" \\ {photos}'

    assert lookup(render(**{var: value}), STRING_VARS[var]) == value


@pytest.mark.parametrize("var", sorted(DEFAULTS))
def test_empty_string_values_fall_back_to_the_default(var):
    config = render(**{var: ""})

    assert lookup(config, STRING_VARS[var]) == DEFAULTS[var]


def test_every_template_variable_is_wired_through_script_and_compose():
    template = (DOCKER_DIR / "template_config.yml").read_text()
    script = (DOCKER_DIR / "generate_config.sh").read_text()
    compose = (DOCKER_DIR.parent / "docker-compose.yml").read_text()

    used = meta.find_undeclared_variables(Environment().parse(template))

    assert [var for var in sorted(used) if f"-D {var}=" not in script] == []
    assert [var for var in sorted(used) if f"- {var}=" not in compose] == []


def test_rendered_booleans_parse_in_config():
    """The template writes unquoted True/False; the strict boolean parser must accept them (#232)."""
    from unittest.mock import Mock

    from fussel.generator.config import Config

    config = render(OVERWRITE="True", ALLOW_DOWNLOAD="False")
    yaml_config = Mock()
    yaml_config.getKey = lambda key, default=None: _get(config, key, default)
    Config.init(yaml_config)

    assert Config.instance().overwrite is True
    assert Config.instance().allow_download is False
    assert Config.instance().people_enabled is True


def _get(config, key, default):
    for part in key.split("."):
        if not isinstance(config, dict) or config.get(part) is None:
            return default
        config = config[part]
    return config


def render_error(**env):
    """Run generate_config.sh expecting it to fail, and return its stderr."""
    if not (VENV_BIN / "jinja2").exists():
        pytest.skip("jinja2-cli is not installed")

    result = subprocess.run(
        [str(DOCKER_DIR / "generate_config.sh"), str(DOCKER_DIR / "template_config.yml")],
        env={"PATH": f"{VENV_BIN}:/usr/bin:/bin", "INPUT_PATH": "/input", **env},
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0, result.stdout
    assert result.stdout == ""
    return result.stderr


BOOL_VARS = {
    "OVERWRITE": ("gallery", "overwrite"),
    "EXIF_TRANSPOSE": ("gallery", "exif_transpose"),
    "ALLOW_DOWNLOAD": ("gallery", "allow_download"),
    "RECURSIVE": ("gallery", "albums", "recursive"),
    "FACE_TAG_ENABLE": ("gallery", "people", "enable"),
    "WATERMARK_ENABLE": ("gallery", "watermark", "enable"),
}


@pytest.mark.parametrize("var", sorted(BOOL_VARS))
@pytest.mark.parametrize(
    "value, expected",
    [("True", True), ("False", False), ("true", True), ("false", False), ("TRUE", True), ("FALSE", False)]
    + [("yes", True), ("No", False), ("on", True), ("OFF", False)],
)
def test_boolean_values_are_accepted(var, value, expected):
    assert lookup(render(**{var: value}), BOOL_VARS[var]) is expected


def test_yaml_injection_through_a_number_is_rejected():
    # From the issue: this used to produce a config with input_path: /etc
    stderr = render_error(PARALLEL_TASKS="4\n  input_path: /etc")

    assert "PARALLEL_TASKS" in stderr


@pytest.mark.parametrize("var", sorted(BOOL_VARS))
@pytest.mark.parametrize("value", ["maybe", "1", "Truee", "True\n  input_path: /etc", "{}"])
def test_invalid_booleans_are_rejected(var, value):
    stderr = render_error(**{var: value})

    assert var in stderr
    assert "True or False" in stderr


@pytest.mark.parametrize("value", ["0", "-1", "four", "4.5", "010", "4 ", "4\n"])
def test_invalid_parallel_tasks_are_rejected(value):
    stderr = render_error(PARALLEL_TASKS=value)

    assert "PARALLEL_TASKS" in stderr
    assert "whole number" in stderr


@pytest.mark.parametrize("value, expected", [("0.5", 0.5), ("1", 1), (".25", 0.25), ("1.0", 1.0)])
def test_valid_watermark_size_ratios(value, expected):
    assert render(WATERMARK_SIZE_RATIO=value)["gallery"]["watermark"]["size_ratio"] == expected


@pytest.mark.parametrize("value", ["big", "-0.5", "0.5.1", "1e3", "010", "00.5", "0.3\n  input_path: /etc", "."])
def test_invalid_watermark_size_ratios_are_rejected(value):
    stderr = render_error(WATERMARK_SIZE_RATIO=value)

    assert "WATERMARK_SIZE_RATIO" in stderr
    assert "number" in stderr


def test_every_template_variable_rejects_injected_keys():
    template = (DOCKER_DIR / "template_config.yml").read_text()

    for var in sorted(meta.find_undeclared_variables(Environment().parse(template))):
        assert var in render_error(**{var: "1\n  input_path: /etc"})


# EXIF_GPS (#284) and JPEG_QUALITY (#295) are inserted unquoted too, so they are checked here already.
@pytest.mark.parametrize("value", ["maybe", "1", "False\n  input_path: /etc"])
def test_invalid_exif_gps_is_rejected(value):
    stderr = render_error(EXIF_GPS=value)

    assert "EXIF_GPS" in stderr
    assert "True or False" in stderr


@pytest.mark.parametrize("value", ["0", "96", "100", "-1", "75.5", "075", "high", "75\n", "75\n  input_path: /etc"])
def test_invalid_jpeg_quality_is_rejected(value):
    stderr = render_error(JPEG_QUALITY=value)

    assert "JPEG_QUALITY" in stderr
    assert "from 1 to 95" in stderr


@pytest.mark.parametrize(
    "var, value",
    [("EXIF_GPS", v) for v in ("", "True", "False", "true", "false")]
    + [("JPEG_QUALITY", v) for v in ("", "1", "9", "75", "90", "95")],
)
def test_valid_exif_gps_and_jpeg_quality_are_accepted(var, value):
    render(**{var: value})


@pytest.mark.parametrize("var", sorted(STRING_VARS))
@pytest.mark.parametrize("newline", ["\n", "\r"])
def test_newlines_in_strings_are_rejected(var, newline):
    stderr = render_error(**{var: f"first{newline}second"})

    assert var in stderr
    assert "line break" in stderr
