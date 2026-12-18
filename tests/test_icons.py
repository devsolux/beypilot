"""Every icon comes from the two masters in packaging/icons/ (scripts/make_icons.py,
make icons). A written icon that no longer matches them, or a master that
changed without make icons, fails here."""

from __future__ import annotations

import base64
import importlib.util
import io
import re
import shutil
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[1]


def load_make_icons():
    spec = importlib.util.spec_from_file_location("make_icons", ROOT / "scripts" / "make_icons.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = load_make_icons()
STATUS_ART = "app/Sources/BeypilotApp/StatusIconArt.swift"
PNGS = [
    "clients/linux/packaging/beypilot.png",
    "docs/assets/beypilot-icon-light.png",
    "docs/assets/beypilot-icon-dark.png",
    "docs/favicon.png",
    "docs/favicon-dark.png",
    "docs/apple-touch-icon.png",
    "docs/og.png",
]
ICO = "clients/windows/packaging/beypilot.ico"


def close(a: Image.Image, b: Image.Image, what: str) -> None:
    """Same size and the same pixels, give or take rounding."""
    assert a.size == b.size, f"{what}: {a.size} != {b.size}"
    a, b = a.convert("RGBA"), b.convert("RGBA")
    worst = max(hi for _, hi in ImageChops.difference(a, b).getextrema())
    assert worst <= 2, f"{what} no longer matches packaging/icons/: run make icons"


def status_pngs(text: str) -> dict[str, list[Image.Image]]:
    blocks = dict(re.findall(r"static let (\w+) = \[(.*?)\]", text, re.S))
    return {
        name: [Image.open(io.BytesIO(base64.b64decode(b))) for b in re.findall(r'"([A-Za-z0-9+/=]+)"', body)]
        for name, body in blocks.items()
    }


@pytest.mark.parametrize("name", ["light", "dark"])
def test_the_masters_are_1024_square(name):
    im = Image.open(ROOT / "packaging" / "icons" / f"beypilot-{name}.png")
    assert im.size == (1024, 1024)


@pytest.fixture(scope="module")
def regenerated(tmp_path_factory):
    root = tmp_path_factory.mktemp("icons")
    shutil.copytree(ROOT / "packaging" / "icons", root / "packaging" / "icons")
    real = M.ROOT
    M.ROOT = root
    try:
        assert M.main(["--no-icns"]) == 0
    finally:
        M.ROOT = real
    return root


@pytest.mark.parametrize("rel", PNGS)
def test_each_written_icon_matches_the_masters(regenerated, rel):
    close(Image.open(ROOT / rel), Image.open(regenerated / rel), rel)


def test_the_windows_icon_matches_the_masters(regenerated):
    ours, fresh = Image.open(ROOT / ICO), Image.open(regenerated / ICO)
    sizes = sorted(ours.info["sizes"])
    assert sizes == sorted(fresh.info["sizes"])
    assert (16, 16) in sizes and (256, 256) in sizes
    for size in ((16, 16), (32, 32), (256, 256)):
        ours.size = fresh.size = size
        close(ours.copy(), fresh.copy(), f"{ICO} at {size[0]}")


def test_the_menu_bar_art_matches_the_masters(regenerated):
    ours = status_pngs((ROOT / STATUS_ART).read_text(encoding="utf-8"))
    fresh = status_pngs((regenerated / STATUS_ART).read_text(encoding="utf-8"))
    assert set(ours) == {"light", "dark"}
    for name in ours:
        assert [im.size for im in ours[name]] == [(18, 18), (36, 36)]
        for a, b in zip(ours[name], fresh[name], strict=True):
            close(a, b, f"{STATUS_ART} {name}")


def test_the_light_and_dark_art_differ():
    art = status_pngs((ROOT / STATUS_ART).read_text(encoding="utf-8"))
    assert ImageChops.difference(art["light"][1].convert("RGB"), art["dark"][1].convert("RGB")).getbbox()


def test_the_mac_app_icon_is_an_icns_with_every_size():
    data = (ROOT / "app" / "Resources" / "AppIcon.icns").read_bytes()
    assert data[:4] == b"icns" and int.from_bytes(data[4:8], "big") == len(data)
    kinds, at = set(), 8
    while at < len(data):
        kinds.add(data[at : at + 4].decode("latin-1"))
        at += int.from_bytes(data[at + 4 : at + 8], "big")
    # 16, 32, 128, 256 and 512 points at 1x and 2x (the kinds iconutil writes).
    assert {"ic04", "ic05", "ic07", "ic08", "ic09", "ic10", "ic11", "ic12", "ic13", "ic14"} <= kinds, kinds


def test_the_old_icons_are_gone():
    for old in ("app/scripts/make_icon.swift", "clients/linux/packaging/beypilot.svg", "docs/favicon.svg"):
        assert not (ROOT / old).exists(), old
    assert not list((ROOT / "docs" / "assets").glob("beypilot-logo-*")), "the old wordmark"
    assert not (ROOT / "assets").exists(), "images live in docs/assets/ (the website and the README)"
