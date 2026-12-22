"""--exclude-app hides an app from every frame, or capture does not start.

Only ScreenCaptureKit can leave an app out. The mss backend reads the whole
display, and on a Mac it used to take over without a word: the app the user
had hidden (SECURITY.md names a password manager) was then sent to the model.
ScreenCaptureKit is a fake module here; no screen is read.
"""

import sys
import types

import pytest

from beypilot.capture import backends
from beypilot.types import DisplayGeometry

HIDDEN = "com.example.passwords"


@pytest.fixture(autouse=True)
def _on_a_mac(monkeypatch):
    monkeypatch.setattr(backends, "sys", types.SimpleNamespace(platform="darwin"))


@pytest.mark.parametrize("prefer", ["mss", "auto"])
def test_a_backend_that_cannot_hide_the_app_is_refused(monkeypatch, prefer):
    monkeypatch.setitem(sys.modules, "ScreenCaptureKit", None)  # not installed, or macOS 13
    monkeypatch.setattr(backends, "MSSBackend", lambda: pytest.fail("captures the whole display"))
    with pytest.raises(backends.CaptureError, match="exclude-app.*ScreenCaptureKit"):
        backends.make_backend(prefer, [HIDDEN])


def test_mss_still_works_without_exclusions(monkeypatch):
    monkeypatch.setitem(sys.modules, "ScreenCaptureKit", None)
    monkeypatch.setattr(backends, "MSSBackend", lambda: "mss")
    assert backends.make_backend("auto", []) == "mss"


class _App:
    def __init__(self, bundle):
        self.bundle = bundle

    def bundleIdentifier(self):
        return self.bundle


class _Filter:
    @classmethod
    def alloc(cls):
        return cls()

    def initWithDisplay_excludingApplications_exceptingWindows_(self, display, apps, windows):
        self.hidden = [a.bundle for a in apps]
        return self


@pytest.mark.parametrize(("exclude", "asked"), [([HIDDEN], 2), ([], 1)])
def test_an_excluded_app_opened_later_is_hidden_from_the_next_frame(monkeypatch, exclude, asked):
    fake = types.ModuleType("ScreenCaptureKit")
    fake.SCContentFilter = _Filter
    monkeypatch.setitem(sys.modules, "ScreenCaptureKit", fake)
    running, reads = [_App("com.example.browser")], []
    content = types.SimpleNamespace(
        displays=lambda: [types.SimpleNamespace(displayID=lambda: 1)],
        applications=lambda: reads.append(1) or list(running),
    )
    backend = backends.SCKBackend(exclude)
    backend._content = lambda: content
    display = DisplayGeometry(display_id=1, x=0, y=0, width_pt=100, height_pt=100, scale=1.0, is_main=True)
    assert backend._get_filter(display).hidden == []
    running.append(_App(HIDDEN))
    assert backend._get_filter(display).hidden == exclude
    assert len(reads) == asked  # without exclusions the filter is still reused
