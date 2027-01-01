"""Write the bill of materials of a release as SPDX 2.3 JSON. Stdlib only.

    python3 scripts/release/sbom.py <version> <out.json>

It lists what this commit pins: the Rust crates of clients/Cargo.lock, the Python
packages of the three brain locks and the bundled Python. GitHub can export such a
list too, but only for the default branch instead of the released commit, and only
while the repository's dependency graph is switched on.

The Mac app has no packages of its own. System libraries that the AppImage brings
along are not in a lock file, so they are not in the list.
"""

from __future__ import annotations

import json
import re
import sys
import tomllib
import uuid
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPOSITORY = "https://github.com/devsolux/beypilot"
CRATES_IO = "registry+https://github.com/rust-lang/crates.io-index"
PYTHON_LOCKS = {"macOS": "brain-lock.txt", "Windows": "brain-lock-windows.txt", "Linux": "brain-lock-linux.txt"}
# Where each system's build pins the Python it packs.
PYTHON = {
    "macOS": ("scripts/dmg_brain.py", r'^    "python": "([\d.]+)",$'),
    "Windows": ("clients/windows/packaging/build.py", r'^PYTHON_VERSION = "([\d.]+)"$'),
    "Linux": ("clients/linux/packaging/build-appimage.sh", r'^ *PYTHON="cpython-([\d.]+)\+'),
}


def package(kind: str, name: str, version: str, purl: str, comment: str, **more: object) -> dict[str, object]:
    return {
        "SPDXID": "SPDXRef-" + re.sub(r"[^A-Za-z0-9.]+", "-", f"{kind}-{name}-{version}"),
        "name": name,
        "versionInfo": version,
        "downloadLocation": "NOASSERTION",
        "filesAnalyzed": False,
        "licenseConcluded": "NOASSERTION",
        "licenseDeclared": "NOASSERTION",
        "copyrightText": "NOASSERTION",
        "comment": comment,
        "externalRefs": [
            {"referenceCategory": "PACKAGE-MANAGER", "referenceType": "purl", "referenceLocator": purl},
        ],
        **more,
    }


def crates(root: Path) -> list[dict[str, object]]:
    out = []
    for crate in tomllib.loads((root / "clients/Cargo.lock").read_text(encoding="utf-8"))["package"]:
        name, version, source = crate["name"], crate["version"], crate.get("source")
        if source is None:
            continue  # a part of this repository
        if source != CRATES_IO:
            raise ValueError(f"{name} {version} in Cargo.lock comes from {source}, not from crates.io")
        out.append(
            package(
                "cargo",
                name,
                version,
                f"pkg:cargo/{name}@{version}",
                "clients/Cargo.lock: the Windows and Linux clients, their build or their tests",
                downloadLocation=f"https://static.crates.io/crates/{name}/{name}-{version}.crate",
                checksums=[{"algorithm": "SHA256", "checksumValue": crate["checksum"]}],
            )
        )
    return out


def python_packages(root: Path) -> list[dict[str, object]]:
    systems: dict[tuple[str, str], list[str]] = {}
    for system, lock in PYTHON_LOCKS.items():
        text = (root / "scripts" / lock).read_text(encoding="utf-8")
        pins = re.findall(r"^([A-Za-z0-9][\w.-]*)==([^\s;\\]+)", text, re.MULTILINE)
        if not pins or len(pins) != len(re.findall(r"^[A-Za-z0-9]", text, re.MULTILINE)):
            raise ValueError(f"scripts/{lock} has a line that is not <name>==<version>")
        for pin in pins:
            systems.setdefault(pin, []).append(system)
    return [
        package("pypi", name, version, f"pkg:pypi/{name}@{version}", f"the brain on {', '.join(where)}")
        for (name, version), where in sorted(systems.items())
    ]


def bundled_python(root: Path) -> list[dict[str, object]]:
    systems: dict[str, list[str]] = {}
    for system, (path, pattern) in PYTHON.items():
        found = set(re.findall(pattern, (root / path).read_text(encoding="utf-8"), re.MULTILINE))
        if len(found) != 1:
            raise ValueError(f"{path} names {len(found)} Python versions, expected one")
        systems.setdefault(found.pop(), []).append(system)
    return [
        package("generic", "cpython", version, f"pkg:generic/cpython@{version}", f"bundled on {', '.join(where)}")
        for version, where in sorted(systems.items())
    ]


def document(version: str, root: Path = ROOT) -> dict[str, object]:
    name = f"Beypilot-{version}"
    app = package(
        "app",
        "Beypilot",
        version,
        f"pkg:github/devsolux/beypilot@v{version}",
        "The Mac app, the Windows and Linux clients, and the brain",
        downloadLocation=f"{REPOSITORY}/releases/tag/v{version}",
    )
    parts = crates(root) + python_packages(root) + bundled_python(root)
    return {
        "spdxVersion": "SPDX-2.3",
        "dataLicense": "CC0-1.0",
        "SPDXID": "SPDXRef-DOCUMENT",
        "name": name,
        "documentNamespace": f"{REPOSITORY}/spdx/{name}-{uuid.uuid4()}",
        "creationInfo": {
            "created": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "creators": ["Organization: DevSolux", "Tool: beypilot-scripts-release-sbom"],
        },
        "packages": [app, *parts],
        "relationships": [
            {
                "spdxElementId": "SPDXRef-DOCUMENT",
                "relationshipType": "DESCRIBES",
                "relatedSpdxElement": app["SPDXID"],
            },
            *(
                {
                    "spdxElementId": app["SPDXID"],
                    "relationshipType": "DEPENDS_ON",
                    "relatedSpdxElement": part["SPDXID"],
                }
                for part in parts
            ),
        ],
    }


def main(argv: list[str]) -> int:
    if len(argv) != 3 or not re.fullmatch(r"\d+\.\d+\.\d+", argv[1]):
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    try:
        bill = document(argv[1])
    except (OSError, ValueError, KeyError) as e:
        print(f"::error::no bill of materials: {e}")
        return 1
    Path(argv[2]).write_text(json.dumps(bill, indent=2) + "\n", encoding="utf-8")
    print(f"{argv[2]}: Beypilot {argv[1]} and {len(bill['packages']) - 1} packages")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
