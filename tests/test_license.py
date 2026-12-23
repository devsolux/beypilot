"""The MIT License asks for its notice and text in every copy of Beypilot:
the repository, the Python package and each installer. The DevSolux notice
has no year on purpose."""

import hashlib
import plistlib
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LICENSE = (ROOT / "LICENSE").read_text(encoding="utf-8")
NOTICE = "Copyright (c) DevSolux (www.devsolux.com)"
# SHA-256 of the MIT text after the copyright lines (SPDX license-list-data,
# text/MIT.txt; the same words as opensource.org/license/mit), with every run
# of white space as one space.
MIT_BODY = "fe2a9817987f862eaced948f0468c7f51d2fedfc48c5c505b246a49a3870e9a5"


def test_the_license_is_the_standard_mit_text_with_our_notice():
    head, body = LICENSE.split("\n\nPermission is hereby granted", 1)
    assert head == f"MIT License\n\n{NOTICE}"
    words = " ".join(("Permission is hereby granted" + body).split())
    assert hashlib.sha256(words.encode()).hexdigest() == MIT_BODY
    assert LICENSE.isascii()  # the Windows installer's license page needs it (build-msi.ps1)


def test_package_metadata_says_mit():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["license"] == "MIT" and project["license-files"] == ["LICENSE"]
    # setuptools refuses a license classifier next to an SPDX license.
    assert not [c for c in project["classifiers"] if c.startswith("License ::")]
    cargo = tomllib.loads((ROOT / "clients/Cargo.toml").read_text(encoding="utf-8"))["workspace"]
    assert cargo["package"]["license"] == "MIT"
    for member in cargo["members"]:
        package = tomllib.loads((ROOT / "clients" / member / "Cargo.toml").read_text(encoding="utf-8"))["package"]
        assert package["license"] == {"workspace": True}, member


def test_every_installer_carries_the_license():
    for script, line in {
        "app/scripts/bundle.sh": 'cp ../LICENSE "$app/Contents/Resources/LICENSE"',
        "clients/linux/packaging/build-appimage.sh": '"$ROOT/LICENSE" "$APPDIR/usr/share/doc/beypilot/LICENSE"',
        "clients/windows/packaging/build-msi.ps1": '(Join-Path $Root "LICENSE") -Destination (Join-Path $Stage "LICENSE.txt")',
    }.items():
        assert line in (ROOT / script).read_text(encoding="utf-8"), script


def test_people_see_the_same_notice_everywhere():
    plist = plistlib.loads((ROOT / "app/Resources/Beypilot-Info.plist").read_bytes())
    assert plist["NSHumanReadableCopyright"] == f"{NOTICE}. MIT License."
    for path in (
        "README.md",
        "docs/index.html",
        "docs/llms.txt",
        "app/Sources/BeypilotApp/SettingsView.swift",
    ):
        assert NOTICE in (ROOT / path).read_text(encoding="utf-8"), path
