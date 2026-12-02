import re

import pytest

import run
from revivo import __version__
from tests.test_api import H, setup  # noqa: F401  (setup is a fixture)


def test_version_is_semver():
    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__)


def test_cli_version(capsys):
    with pytest.raises(SystemExit) as e:
        run.cli(["--version"])
    assert e.value.code == 0
    assert capsys.readouterr().out.strip() == f"Revivo engine {__version__}"


def test_version_endpoint_needs_token(setup):
    client, _, _ = setup
    assert client.get("/version").status_code == 401
    assert client.get("/version", headers=H).json() == {"engine": __version__}
