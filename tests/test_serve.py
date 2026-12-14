import importlib.util
import pathlib
import sys
from unittest.mock import patch

SERVE_PY = pathlib.Path(__file__).resolve().parent.parent / "serve.py"


def load_serve():
    spec = importlib.util.spec_from_file_location("serve", SERVE_PY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_serve_binds_to_localhost_with_current_interpreter(tmp_path, monkeypatch):
    site = tmp_path / "site"
    site.mkdir()
    (tmp_path / "config.yml").write_text("gallery:\n  output_path: site/\n")
    monkeypatch.chdir(tmp_path)

    serve = load_serve()
    with patch.object(serve.subprocess, "run") as run:
        serve.main()

    run.assert_called_once()
    args = run.call_args.args[0]
    assert args[0] == sys.executable
    assert args[1:4] == ["-m", "http.server", "--bind"]
    assert args[4] == "127.0.0.1"
    assert args[args.index("--directory") + 1] == "site"
