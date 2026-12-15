"""
Helpers shared by the tests that run the generator on a real config.yml.
"""

import yaml

from fussel.fussel import YamlConfig
from fussel.generator.albums import Albums
from fussel.generator.generate import Config, Photos, Site, SiteGenerator
from fussel.generator.people import People

SINGLETONS = (Config, Albums, People, Site, Photos)


def reset_singletons():
    """Forget the Config, Albums, People, Site and Photos of an earlier run, as a new fussel process would."""
    for cls in SINGLETONS:
        cls._instance = None


def write_config(tmp_path, input_dir=None, output_dir=None, site=None, **gallery):
    """Write <tmp_path>/config.yml and read it back as a YamlConfig.

    The photos are read from <tmp_path>/in and the site is written to <tmp_path>/out, unless told otherwise.
    Watermarking is off and one worker is used, unless `gallery` says otherwise. It is a real YamlConfig, not a
    Mock, because with the forkserver start method the config is pickled to the worker processes.
    """
    settings = {
        "input_path": str(input_dir or tmp_path / "in"),
        "output_path": str(output_dir or tmp_path / "out"),
        "watermark": {"enable": False},
        "parallel_tasks": 1,
        **gallery,
    }
    config = {"gallery": settings}
    if site is not None:
        config["site"] = site
    path = tmp_path / "config.yml"
    path.write_text(yaml.safe_dump(config))
    return YamlConfig(str(path))


def generate_gallery(tmp_path, input_dir=None, output_dir=None, site=None, **gallery):
    """Run a real generate(), as a new fussel process would, and return the output folder."""
    reset_singletons()
    SiteGenerator(write_config(tmp_path, input_dir, output_dir, site, **gallery)).generate()
    return output_dir or tmp_path / "out"
