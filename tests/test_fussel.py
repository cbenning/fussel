"""
Tests for fussel.fussel module (YamlConfig and main).
"""

import os
import pickle
from unittest.mock import patch

import pytest
import yaml

from fussel.fussel import YamlConfig, main, parse_args
from fussel.generator import SiteGenerator


class TestYamlConfig:
    """Tests for YamlConfig class."""

    def test_yaml_config_loading(self, sample_config_file, sample_config_dict):
        """Test loading YAML config file."""
        config = YamlConfig(config_file=sample_config_file)

        assert config.cfg == sample_config_dict
        assert config.getKey("gallery.input_path") == sample_config_dict["gallery"]["input_path"]
        assert config.getKey("gallery.output_path") == sample_config_dict["gallery"]["output_path"]

    def test_yaml_config_default_path(self, temp_dir, sample_config_dict):
        """Test YamlConfig uses default config.yml path when None provided."""
        # This test would require mocking the file path resolution
        # For now, we'll test with explicit path
        config_path = os.path.join(temp_dir, "config.yml")
        with open(config_path, "w") as f:
            yaml.dump(sample_config_dict, f)

        # Create input/output directories
        os.makedirs(sample_config_dict["gallery"]["input_path"], exist_ok=True)
        os.makedirs(sample_config_dict["gallery"]["output_path"], exist_ok=True)

        config = YamlConfig(config_file=config_path)
        assert config.cfg == sample_config_dict

    def test_getkey_simple_key(self, sample_config_file, sample_config_dict):
        """Test getKey with simple top-level key."""
        config = YamlConfig(config_file=sample_config_file)
        # Note: sample_config_dict doesn't have top-level keys, so test nested
        result = config.getKey("gallery.input_path")
        assert result == sample_config_dict["gallery"]["input_path"]

    def test_getkey_nested_key(self, sample_config_file):
        """Test getKey with nested key using dot notation."""
        config = YamlConfig(config_file=sample_config_file)

        result = config.getKey("gallery.people.enable")
        assert result is True

        result = config.getKey("site.title")
        assert result == "Test Gallery"

    def test_getkey_with_default(self, sample_config_file):
        """Test getKey with default value for missing key."""
        config = YamlConfig(config_file=sample_config_file)

        result = config.getKey("nonexistent.key", default="default_value")
        assert result == "default_value"

    def test_getkey_missing_key_no_default(self, sample_config_file):
        """Test getKey with missing key and no default."""
        config = YamlConfig(config_file=sample_config_file)

        result = config.getKey("nonexistent.key")
        assert result is None

    def test_getkey_direct_key(self, temp_dir):
        """Test getKey with direct key (not nested)."""
        test_input = os.path.join(temp_dir, "test_input")
        test_output = os.path.join(temp_dir, "test_output")
        config_dict = {"simple_key": "simple_value", "gallery": {"input_path": test_input, "output_path": test_output}}
        config_path = os.path.join(temp_dir, "config.yml")
        with open(config_path, "w") as f:
            yaml.dump(config_dict, f)

        os.makedirs(test_input, exist_ok=True)
        os.makedirs(test_output, exist_ok=True)

        config = YamlConfig(config_file=config_path)
        result = config.getKey("simple_key")
        assert result == "simple_value"

    def test_pickle_serialization(self, sample_config_file):
        """Test that YamlConfig can be pickled and unpickled."""
        config = YamlConfig(config_file=sample_config_file)

        # Pickle
        pickled = pickle.dumps(config)

        # Unpickle
        unpickled = pickle.loads(pickled)

        assert unpickled.cfg == config.cfg
        assert unpickled.getKey("gallery.input_path") == config.getKey("gallery.input_path")

    def test_invalid_input_path(self, temp_dir):
        """Test that invalid input path causes exit."""
        test_output = os.path.join(temp_dir, "test_output")
        config_dict = {"gallery": {"input_path": "/nonexistent/path", "output_path": test_output}}
        config_path = os.path.join(temp_dir, "config.yml")
        with open(config_path, "w") as f:
            yaml.dump(config_dict, f)

        os.makedirs(test_output, exist_ok=True)

        with pytest.raises(SystemExit):
            YamlConfig(config_file=config_path)

    def test_invalid_output_path_file(self, temp_dir):
        """Test that output path being a file (not dir) causes exit."""
        test_input = os.path.join(temp_dir, "test_input")
        test_output = os.path.join(temp_dir, "test_output")
        config_dict = {"gallery": {"input_path": test_input, "output_path": test_output}}
        config_path = os.path.join(temp_dir, "config.yml")
        with open(config_path, "w") as f:
            yaml.dump(config_dict, f)

        os.makedirs(test_input, exist_ok=True)
        # Create a file at output path instead of directory
        with open(test_output, "w") as f:
            f.write("not a directory")

        with pytest.raises(SystemExit):
            YamlConfig(config_file=config_path)


class TestMain:
    """Tests for main function."""

    @patch("fussel.fussel.SiteGenerator")
    @patch("fussel.fussel.Config")
    @patch("fussel.fussel.YamlConfig")
    def test_main_success(self, mock_yaml_config_class, mock_config_class, mock_site_generator_class, tmp_path):
        """The generated data and the prebuilt web app both end up in the output dir."""
        web_dist = tmp_path / "web_dist"
        (web_dist / "assets").mkdir(parents=True)
        (web_dist / "index.html").write_text("<html></html>")
        (web_dist / "assets" / "app.js").write_text("//")
        output = tmp_path / "site"
        mock_config_class.instance.return_value.output_path = str(output)

        with patch("fussel.fussel.web_dist_dir", return_value=str(web_dist)):
            main(["--config", "my.yml"])

        mock_yaml_config_class.assert_called_once_with("my.yml")
        mock_site_generator_class.return_value.generate.assert_called_once()
        assert (output / "index.html").read_text() == "<html></html>"
        assert (output / "assets" / "app.js").exists()
        assert (output / ".nojekyll").exists()

    @patch("fussel.fussel.SiteGenerator")
    @patch("fussel.fussel.Config")
    @patch("fussel.fussel.YamlConfig")
    def test_main_injects_theme_config_into_index_html(
        self, mock_yaml_config_class, mock_config_class, mock_site_generator_class, tmp_path
    ):
        """The theme settings are written into the copied index.html so the first paint uses them."""
        web_dist = tmp_path / "web_dist"
        web_dist.mkdir()
        (web_dist / "index.html").write_text("<script>var siteCfg = '__FUSSEL_THEME__';</script>")
        output = tmp_path / "site"
        cfg = mock_config_class.instance.return_value
        cfg.output_path = str(output)
        cfg.theme_light = "nord"
        cfg.theme_dark = "dracula"
        cfg.theme_default = "dark"
        cfg.theme_allow_toggle = False

        with patch("fussel.fussel.web_dist_dir", return_value=str(web_dist)):
            main(["--config", "my.yml"])

        rendered = (output / "index.html").read_text()
        assert "__FUSSEL_THEME__" not in rendered
        assert '{"light": "nord", "dark": "dracula", "default": "dark", "allowToggle": false}' in rendered

    @patch("fussel.fussel.SiteGenerator")
    @patch("fussel.fussel.Config")
    @patch("fussel.fussel.YamlConfig")
    def test_main_injects_theme_config_when_web_dist_index_is_readonly(
        self, mock_yaml_config_class, mock_config_class, mock_site_generator_class, tmp_path
    ):
        """A read-only web_dist/index.html (e.g. Nix store / 0444 install) still gets theme config injected."""
        web_dist = tmp_path / "web_dist"
        web_dist.mkdir()
        index_src = web_dist / "index.html"
        index_src.write_text("<script>var siteCfg = '__FUSSEL_THEME__';</script>")
        os.chmod(index_src, 0o444)
        output = tmp_path / "site"
        cfg = mock_config_class.instance.return_value
        cfg.output_path = str(output)
        cfg.theme_light = "silk"
        cfg.theme_dark = "coffee"
        cfg.theme_default = "auto"
        cfg.theme_allow_toggle = True

        try:
            with patch("fussel.fussel.web_dist_dir", return_value=str(web_dist)):
                main(["--config", "my.yml"])

            rendered = (output / "index.html").read_text()
            assert '{"light": "silk", "dark": "coffee", "default": "auto", "allowToggle": true}' in rendered
        finally:
            os.chmod(index_src, 0o644)

    @patch("fussel.fussel.SiteGenerator")
    @patch("fussel.fussel.Config")
    @patch("fussel.fussel.YamlConfig")
    def test_main_web_app_not_built(
        self, mock_yaml_config_class, mock_config_class, mock_site_generator_class, tmp_path
    ):
        """A missing prebuilt web app is a clear error, not a crash."""
        with patch("fussel.fussel.web_dist_dir", return_value=str(tmp_path / "missing")):
            with pytest.raises(SystemExit):
                main([])

        # Fail before spending time on generation, not after it
        mock_site_generator_class.return_value.generate.assert_not_called()

    def test_main_refuses_to_finish_without_the_prebuilt_web_app(self, tmp_path, capsys):
        """The web_dist check with a real config and generator, not mocks."""
        (tmp_path / "in" / "album").mkdir(parents=True)
        output = tmp_path / "out"
        config_file = tmp_path / "config.yml"
        config_file.write_text(
            yaml.safe_dump(
                {
                    "gallery": {
                        "input_path": str(tmp_path / "in"),
                        "output_path": str(output),
                        "watermark": {"enable": False},
                        "people": {"enable": False},
                    }
                }
            )
        )

        with patch("fussel.fussel.web_dist_dir", return_value=str(tmp_path / "missing")):
            with pytest.raises(SystemExit) as exc:
                main(["--config", str(config_file)])

        assert exc.value.code != 0
        assert "prebuilt web app not found" in capsys.readouterr().out
        # The check runs before generation, so nothing reaches the output folder
        assert not (output / "index.html").exists()
        assert not (output / ".nojekyll").exists()

    def test_main_defaults_to_config_yml_in_cwd(self):
        assert parse_args([]).config == "config.yml"
        assert parse_args(["-c", "x.yml"]).config == "x.yml"

    def test_missing_config_file_exits(self, temp_dir):
        with pytest.raises(SystemExit):
            YamlConfig(os.path.join(temp_dir, "nope.yml"))


class TestYamlConfigMissingValues:
    """Missing, empty or null settings give defaults or a clear error, never a traceback (#232)."""

    def write(self, tmp_path, text):
        path = tmp_path / "config.yml"
        path.write_text(text)
        return str(path)

    def test_missing_output_path_defaults_to_site(self, tmp_path, monkeypatch):
        (tmp_path / "in").mkdir()
        monkeypatch.chdir(tmp_path)
        config = YamlConfig(self.write(tmp_path, f"gallery:\n  input_path: {tmp_path / 'in'}\n"))

        assert config.getKey("gallery.output_path", "site/") == "site/"

    def test_null_output_path_is_treated_as_missing(self, tmp_path, monkeypatch):
        (tmp_path / "in").mkdir()
        monkeypatch.chdir(tmp_path)
        config = YamlConfig(self.write(tmp_path, f"gallery:\n  input_path: {tmp_path / 'in'}\n  output_path:\n"))

        assert config.getKey("gallery.output_path", "site/") == "site/"

    def test_empty_section_returns_default(self, tmp_path):
        (tmp_path / "in").mkdir()
        config = YamlConfig(
            self.write(tmp_path, f"gallery:\n  input_path: {tmp_path / 'in'}\n  output_path: {tmp_path}\n  people:\n")
        )

        assert config.getKey("gallery.people.enable", True) is True
        assert config.getKey("gallery.people.enable") is None

    def test_null_top_level_key_returns_default(self, tmp_path):
        (tmp_path / "in").mkdir()
        config = YamlConfig(
            self.write(tmp_path, f"site:\ngallery:\n  input_path: {tmp_path / 'in'}\n  output_path: {tmp_path}\n")
        )

        assert config.getKey("site", "x") == "x"
        assert config.getKey("site.title", "Fussel Gallery") == "Fussel Gallery"

    def test_missing_input_path_exits_with_message(self, tmp_path, capsys):
        with pytest.raises(SystemExit) as exc:
            YamlConfig(self.write(tmp_path, f"gallery:\n  output_path: {tmp_path}\n"))

        assert exc.value.code == 1
        assert "gallery.input_path" in capsys.readouterr().out

    def test_empty_config_file_exits_with_message(self, tmp_path, capsys):
        with pytest.raises(SystemExit) as exc:
            YamlConfig(self.write(tmp_path, ""))

        assert exc.value.code == 1
        assert "empty" in capsys.readouterr().out

    def test_missing_config_file_exits_with_code_1(self, tmp_path):
        with pytest.raises(SystemExit) as exc:
            YamlConfig(str(tmp_path / "nope.yml"))

        assert exc.value.code == 1

    def test_invalid_input_path_exits_with_code_1(self, tmp_path):
        with pytest.raises(SystemExit) as exc:
            YamlConfig(self.write(tmp_path, f"gallery:\n  input_path: {tmp_path / 'missing'}\n"))

        assert exc.value.code == 1


class TestSectionWrittenAsValue:
    """A section that is not a set of settings is an error, not silently the default (#232).

    Ignoring it would leave a feature on that the user tried to switch off.
    """

    @pytest.mark.parametrize(
        "gallery, section",
        [
            ("  people: false\n", "gallery.people"),
            ("  people:\n    enable False\n", "gallery.people"),  # missing colon
            ("  people:\n    - enable: false\n", "gallery.people"),
            ("  watermark: off\n", "gallery.watermark"),
            ("  albums: no\n", "gallery.albums"),
            ("  photos: []\n", "gallery.photos"),
            ("site: false\n", "site"),
        ],
    )
    def test_exits_naming_the_section(self, tmp_path, capsys, gallery, section):
        (tmp_path / "in").mkdir()
        path = tmp_path / "config.yml"
        path.write_text(f"gallery:\n  input_path: {tmp_path / 'in'}\n  output_path: {tmp_path / 'out'}\n{gallery}")

        with pytest.raises(SystemExit) as exc:
            SiteGenerator(YamlConfig(str(path)))

        assert exc.value.code == 1
        assert f"{section} must be a section of settings" in capsys.readouterr().out
        assert not (tmp_path / "out").exists()

    def test_gallery_written_as_a_value_exits_naming_it(self, tmp_path, capsys):
        path = tmp_path / "config.yml"
        path.write_text("gallery: photos\n")

        with pytest.raises(SystemExit) as exc:
            YamlConfig(str(path))

        assert exc.value.code == 1
        assert "gallery must be a section of settings, got 'photos'" in capsys.readouterr().out
