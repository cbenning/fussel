#!/usr/bin/env python3

import argparse
import json
import os
import shutil
import stat
import sys
from importlib import resources

import yaml

from .generator import Config, SiteGenerator
from .generator.config import DEFAULT_OUTPUT_PATH

THEME_PLACEHOLDER = "'__FUSSEL_THEME__'"


def inject_theme_config(index_html_path, config):
    """Embed site.theme into the copied index.html so the right theme applies before JSON loads."""
    if not os.path.isfile(index_html_path):
        return
    with open(index_html_path, "r", encoding="utf-8") as f:
        html = f.read()
    if THEME_PLACEHOLDER not in html:
        return
    theme_json = json.dumps(
        {
            "light": config.theme_light,
            "dark": config.theme_dark,
            "default": config.theme_default,
            "allowToggle": config.theme_allow_toggle,
        }
    )
    # shutil.copytree preserves mode bits from web_dist (which may be read-only in packaged installs)
    mode = os.stat(index_html_path).st_mode
    if not (mode & stat.S_IWUSR):
        os.chmod(index_html_path, mode | stat.S_IWUSR)
    with open(index_html_path, "w", encoding="utf-8") as f:
        f.write(html.replace(THEME_PLACEHOLDER, theme_json, 1))


class YamlConfig:
    def __init__(self, config_file=None):
        if config_file is None:
            config_file = "config.yml"
        if not os.path.isfile(config_file):
            print(f"Config file not found: {config_file}")
            sys.exit(1)

        self.cfg = {}
        with open(config_file, "r") as stream:
            self.cfg = yaml.safe_load(stream)
        if not isinstance(self.cfg, dict):
            print(f"Config file is empty or not a set of settings: {config_file}")
            sys.exit(1)

        input_path = self.getKey("gallery.input_path")
        if input_path is None:
            print(f"Missing required setting gallery.input_path in {config_file}")
            sys.exit(1)
        if not os.path.isdir(input_path):
            print(f"Invalid input path: {input_path}")
            sys.exit(1)

        output_path = self.getKey("gallery.output_path", DEFAULT_OUTPUT_PATH)
        if os.path.exists(output_path) and not os.path.isdir(output_path):
            print(f"Invalid output path: {output_path}")
            sys.exit(1)

    def __getstate__(self):
        # Make YamlConfig pickleable
        return {"cfg": self.cfg}

    def __setstate__(self, state):
        # Restore YamlConfig from pickled state
        self.cfg = state["cfg"]

    def getKey(self, path: str, default=None):
        """Look up a dotted key. A missing or empty (null) value at any level gives the default.

        A section written as a value (such as "people: false") is an error: ignoring it would leave
        on a feature the user tried to switch off.
        """
        if path in self.cfg:
            value = self.cfg.get(path)
            return default if value is None else value
        keys = path.split(".")
        cursor = self.cfg
        for i, k in enumerate(keys):
            if not isinstance(cursor, dict):
                section = ".".join(keys[:i])
                print(f"Invalid config: {section} must be a section of settings, got {cursor!r}.")
                sys.exit(1)
            cursor = cursor.get(k)
            if cursor is None:
                return default
        return cursor


def parse_args(argv=None):
    parser = argparse.ArgumentParser(prog="fussel", description="A static photo gallery generator")
    parser.add_argument(
        "-c",
        "--config",
        default="config.yml",
        help="path to the config file (default: ./config.yml)",
    )
    return parser.parse_args(argv)


def web_dist_dir():
    """The prebuilt web app bundled with the package."""
    return str(resources.files("fussel").joinpath("web_dist"))


def main(argv=None):
    args = parse_args(argv)

    # Check for the prebuilt web app first, so a broken install fails before a long generation run
    site_location = web_dist_dir()
    if not os.path.isfile(os.path.join(site_location, "index.html")):
        print(f"Error: prebuilt web app not found at {site_location}.")
        print("Run 'make build-web' to build it.")
        sys.exit(1)

    cfg = YamlConfig(args.config)

    generator = SiteGenerator(cfg)
    generator.generate()

    new_site_location = Config.instance().output_path
    print("Copying site to output location...")
    print(f"  {site_location}  --->  {new_site_location}")
    shutil.copytree(
        site_location,
        new_site_location,
        symlinks=False,
        ignore=None,
        ignore_dangling_symlinks=False,
        dirs_exist_ok=True,
    )
    inject_theme_config(os.path.join(new_site_location, "index.html"), Config.instance())

    # Prevent GitHub Pages Jekyll processing from ignoring _gallery
    with open(os.path.join(new_site_location, ".nojekyll"), "w"):
        pass

    print(f"site generated at: {new_site_location}")
    print(f"\n\n to preview your site, run: \n   python -m http.server --directory {new_site_location}")


if __name__ == "__main__":
    main()
