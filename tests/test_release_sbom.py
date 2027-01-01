"""scripts/release/sbom.py: the bill of materials names everything that the lock
files pin, and a lock file it cannot read stops the release."""

from __future__ import annotations

import json
import re
import shutil
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/release"))

import files  # noqa: E402
import sbom  # noqa: E402

READ = ["clients/Cargo.lock", *(f"scripts/{lock}" for lock in sbom.PYTHON_LOCKS.values())]
READ += [path for path, _ in sbom.PYTHON.values()]


@pytest.fixture
def root(tmp_path):
    """A copy of the files it reads, to break."""
    for name in READ:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, tmp_path / name)
    return tmp_path


def purls(bill) -> set[str]:
    return {p["externalRefs"][0]["referenceLocator"] for p in bill["packages"]}


def test_it_lists_every_pinned_package():
    lock = tomllib.loads((ROOT / "clients/Cargo.lock").read_text(encoding="utf-8"))["package"]
    want = {f"pkg:cargo/{c['name']}@{c['version']}" for c in lock if "source" in c}
    for name in sbom.PYTHON_LOCKS.values():
        text = (ROOT / "scripts" / name).read_text(encoding="utf-8")
        want |= {f"pkg:pypi/{pin.replace('==', '@')}" for pin in re.findall(r"^[\w.-]+==[\w.+-]+", text, re.MULTILINE)}
    found = purls(sbom.document("1.2.3"))
    assert len(want) > 100 and want <= found
    rest = {purl.rpartition("@")[0] for purl in found - want}
    assert rest == {"pkg:github/devsolux/beypilot", "pkg:generic/cpython"}


def test_it_is_a_valid_spdx_document():
    bill = sbom.document("1.2.3")
    ids = [p["SPDXID"] for p in bill["packages"]]
    assert bill["spdxVersion"] == "SPDX-2.3" and bill["dataLicense"] == "CC0-1.0"
    assert len(set(ids)) == len(ids) and all(re.fullmatch(r"SPDXRef-[A-Za-z0-9.-]+", i) for i in ids)
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", bill["creationInfo"]["created"])
    describes, *depends = bill["relationships"]
    assert describes["relatedSpdxElement"] == ids[0] and bill["packages"][0]["versionInfo"] == "1.2.3"
    assert [d["relatedSpdxElement"] for d in depends] == ids[1:]
    assert bill["documentNamespace"] != sbom.document("1.2.3")["documentNamespace"]


def test_it_says_which_system_gets_a_package():
    comments = {p["name"]: p["comment"] for p in sbom.document("1.2.3")["packages"]}
    assert comments["pywin32"] == "the brain on Windows"
    assert comments["httpx"] == "the brain on macOS, Windows, Linux"


@pytest.mark.parametrize(
    "path, old, new",
    [
        ("clients/Cargo.lock", sbom.CRATES_IO, "git+https://example.com/fork"),
        ("scripts/brain-lock-linux.txt", "anyio==", "anyio>="),
        ("clients/windows/packaging/build.py", "PYTHON_VERSION = ", "PYTHON = "),
    ],
)
def test_what_it_cannot_read_stops_the_release(root, monkeypatch, capsys, path, old, new):
    monkeypatch.setattr(sbom, "document", lambda version, build=sbom.document: build(version, root))
    out = root / "out.json"
    assert sbom.main(["sbom.py", "1.2.3", str(out)]) == 0
    out.unlink()
    text = (root / path).read_text(encoding="utf-8")
    assert old in text
    (root / path).write_text(text.replace(old, new, 1), encoding="utf-8")
    assert sbom.main(["sbom.py", "1.2.3", str(out)]) == 1
    assert "::error::no bill of materials" in capsys.readouterr().out and not out.exists()


def test_the_workflow_writes_it_under_the_name_of_the_release_file(tmp_path, capsys):
    workflow = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
    assert 'python3 scripts/release/sbom.py "$VERSION" "dist/Beypilot-$VERSION-sbom.spdx.json"' in workflow
    assert "Beypilot-1.2.3-sbom.spdx.json" in files.expected("1.2.3")
    out = tmp_path / "Beypilot-1.2.3-sbom.spdx.json"
    assert sbom.main(["sbom.py", "1.2.3", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["name"] == "Beypilot-1.2.3"
    assert sbom.main(["sbom.py", "1.2", str(out)]) == 2 and "sbom.py <version>" in capsys.readouterr().err
