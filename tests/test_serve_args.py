"""A listening address the user typed wrong is reported, not a traceback.

`serve --port -1` and `--port 99999` reached bind() as an OverflowError, and a
host that cannot be resolved reached it as socket.gaierror: both ended the
command in a Python stack instead of naming the value that was wrong.
"""

import pytest

from beypilot.cli import main


@pytest.mark.parametrize("port", ["-1", "99999", "65536"])
def test_a_port_outside_the_range_is_refused(port, capsys, tmp_path, monkeypatch):
    monkeypatch.setenv("BEYPILOT_DATA_DIR", str(tmp_path / "data"))
    rc = main(["serve", "--port", port])
    err = capsys.readouterr().err
    assert rc == 2
    assert f"port must be 0-65535, got {port}" in err
    assert "Traceback" not in err


@pytest.mark.parametrize("host", ["not a host", "0.0.0.0", "::", "192.0.2.7", "example.com"])
def test_a_host_beyond_this_computer_is_refused(host, capsys, tmp_path, monkeypatch):
    """The session carries the screen in clear text: it never listens beyond
    this computer, whatever --host says."""
    monkeypatch.setenv("BEYPILOT_DATA_DIR", str(tmp_path / "data"))
    rc = main(["serve", "--host", host, "--port", "8765"])
    err = capsys.readouterr().err
    assert rc == 2
    assert f"listens only on this computer (127.0.0.1, ::1 or localhost), not {host}" in err
    assert "Traceback" not in err


def test_a_short_owner_token_stops_the_brain_before_it_listens(capsys, tmp_path, monkeypatch):
    monkeypatch.setenv("BEYPILOT_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("BEYPILOT_OWNER_TOKEN", "short")
    rc = main(["serve", "--port", "8765"])
    err = capsys.readouterr().err
    assert rc == 2
    assert "BEYPILOT_OWNER_TOKEN is set but too short" in err
    assert "brain listening" not in capsys.readouterr().out
