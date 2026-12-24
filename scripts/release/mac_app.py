"""Check the finished Mac app the way SoluxHub will. Stdlib and macOS's own tools only.

    python3 scripts/release/mac_app.py check <package.app.tar.gz> <file.dmg> <version> <plan>
    python3 scripts/release/mac_app.py previous <plan>

<plan> is notarized, developer-id or adhoc (scripts/release/plan.py).

`check` reads the package, unpacks it into a temporary folder and checks the
copy: one app at the top, only folders, files and links that stay inside it,
the sizes SoluxHub accepts, the app's identity and version, one architecture,
and the signature against the plan. The DMG must hold the same app, byte for
byte, and have the planned signature too.

`previous` downloads the Mac app of the newest published stable release and
stops if its signature is stronger than the plan: SoluxHub refuses an update
with a weaker one. It needs GITHUB_REPOSITORY and GH_TOKEN for gh.
"""

from __future__ import annotations

import os
import plistlib
import re
import subprocess
import sys
import tarfile
import tempfile
import unicodedata
from collections import Counter
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ready  # noqa: E402

APP = "Beypilot.app"
APP_ID = "com.devsolux.beypilot"
TEAM = "BJN7MCFNM8"
ARCH = "arm64"
# What SoluxHub accepts.
MAX_ENTRIES = 100_000
MAX_BYTES = 2_000 * 1000 * 1000
MAX_RATIO = 10
NEWEST_MINIMUM = (14, 4)
# Stronger signatures have higher numbers.
RANK = {"adhoc": 1, "developer-id": 2, "notarized": 3}
PACKAGE = re.compile(r"[\w.-]+-macos-(?:aarch64|arm64)\.app\.tar\.gz")
MACHO = {b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\xfe\xed\xfa\xcf"}


def archive_problems(package: Path, app: str = APP) -> list[str]:
    """What SoluxHub would refuse, read from the archive without unpacking it."""
    out = []
    with tarfile.open(package) as tar:
        members = tar.getmembers()
    if len(members) > MAX_ENTRIES:
        out.append(f"{len(members)} entries, at most {MAX_ENTRIES} are allowed")
    top = {PurePosixPath(m.name).parts[0] if m.name.strip("/") else "" for m in members}
    if top != {app}:
        out.append(f"the top level holds {', '.join(sorted(top)) or 'nothing'}, expected only {app}")
    for m in members:
        path = PurePosixPath(m.name)
        if path.is_absolute() or ".." in path.parts:
            out.append(f"a path that leaves the app: {m.name}")
        elif path.name.startswith("._"):
            out.append(f"a hidden macOS file (pack with COPYFILE_DISABLE=1): {m.name}")
        elif m.issym():
            target = os.path.normpath(path.parent / m.linkname)
            if m.linkname.startswith("/") or PurePosixPath(target).parts[:1] != (app,):
                out.append(f"a link that leaves the app: {m.name} -> {m.linkname}")
        elif not (m.isdir() or m.isreg()):
            out.append(f"not a folder, a file or a link: {m.name}")
    folded = Counter(unicodedata.normalize("NFD", m.name.rstrip("/")).casefold() for m in members)
    out += [f"names that differ only in case: {name}" for name, n in folded.items() if n > 1]
    size = sum(m.size for m in members if m.isreg())
    if size > MAX_BYTES or size > MAX_RATIO * package.stat().st_size:
        out.append(f"{size} bytes unpacked from {package.stat().st_size}: more than SoluxHub accepts")
    return out


def info_problems(app: Path, version: str) -> list[str]:
    info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    out = []
    for key, want in (("CFBundleIdentifier", APP_ID), ("CFBundleShortVersionString", version), ("LSUIElement", True)):
        if info.get(key) != want:
            out.append(f"Info.plist: {key} is {info.get(key)!r}, expected {want!r}")
    minimum = str(info.get("LSMinimumSystemVersion", ""))
    if not re.fullmatch(r"\d+(\.\d+){0,2}", minimum):
        out.append("Info.plist: LSMinimumSystemVersion is not set")
    elif tuple(map(int, minimum.split(".")))[:2] > NEWEST_MINIMUM:
        out.append(f"Info.plist: LSMinimumSystemVersion {minimum} is higher than 14.4")
    return out


def run(*command: str | Path) -> tuple[int, str]:
    done = subprocess.run([str(c) for c in command], capture_output=True, text=True, check=False)
    return done.returncode, done.stdout + done.stderr


def programs(app: Path) -> list[Path]:
    """Every Mach-O file of the app: programs and libraries."""
    found = []
    for path in sorted(app.rglob("*")):
        if path.is_file() and not path.is_symlink():
            with path.open("rb") as f:
                if f.read(4) in MACHO:
                    found.append(path)
    return found


def arch_problems(app: Path) -> list[str]:
    files = programs(app)
    out = [] if files else ["no program inside the app"]
    for path in files:
        code, archs = run("lipo", "-archs", path)
        if code != 0 or archs.split() != [ARCH]:
            out.append(f"{path.relative_to(app)} is {archs.strip()}, expected only {ARCH}")
    return out


def signature_of(app: Path) -> str:
    """How the app is signed: a RANK key. Only an intact signature counts."""
    code, text = run("codesign", "--verify", "--deep", "--strict", app)
    if code != 0:
        raise SystemExit(f"::error::the signature of {app.name} does not verify: {text.strip()}")
    _, shown = run("codesign", "--display", "--verbose=4", app)
    if not re.search(r"^Authority=Developer ID Application: ", shown, re.M):
        return "adhoc"
    return "notarized" if run("xcrun", "stapler", "validate", app)[0] == 0 else "developer-id"


def signature_problems(app: Path, plan: str) -> list[str]:
    out = []
    if (got := signature_of(app)) != plan:
        out.append(f"the app is signed as {got}, planned was {plan}")
    _, shown = run("codesign", "--display", "--verbose=4", app)

    def expect(pattern: str, what: str) -> None:
        if not re.search(pattern, shown, re.M):
            out.append(f"the signature shows no {what}")

    expect(rf"^Identifier={re.escape(APP_ID)}$", f"identifier {APP_ID}")
    if plan == "adhoc":
        expect(r"^Signature=adhoc$", "ad-hoc seal")
        if re.search(r"^CodeDirectory .*flags=\S*runtime", shown, re.M):
            out.append("an ad-hoc signature with the hardened runtime: the app's own libraries may not load")
    else:
        expect(rf"^TeamIdentifier={TEAM}$", f"team {TEAM}")
        expect(r"^CodeDirectory .*flags=\S*runtime", "hardened runtime")
        expect(r"^Timestamp=", "timestamp")
    if plan == "notarized":
        code, text = run("spctl", "--assess", "--type", "execute", "--verbose=2", app)
        if code != 0:
            out.append(f"Gatekeeper refuses the app: {text.strip()}")
    # A program with the app's own identifier could be taken for the app.
    main = app / "Contents/MacOS" / plistlib.loads((app / "Contents/Info.plist").read_bytes())["CFBundleExecutable"]
    for path in programs(app):
        if path != main and re.search(rf"^Identifier={re.escape(APP_ID)}$", run("codesign", "-dv", path)[1], re.M):
            out.append(f"{path.relative_to(app)} has the identifier of the app")
    return out


def dmg_problems(dmg: Path, app: Path, plan: str) -> list[str]:
    """The DMG holds the same finished app and is signed as planned."""
    out = []
    with tempfile.TemporaryDirectory() as folder:
        code, text = run(
            "hdiutil", "attach", "-quiet", "-nobrowse", "-readonly", "-noautoopen", "-mountpoint", folder, dmg
        )
        if code != 0:
            return [f"{dmg.name} cannot be opened: {text.strip()}"]
        try:
            code, text = run("diff", "-rq", app, Path(folder) / APP)
            if code != 0:
                out.append(f"{dmg.name} holds another app than the package: {text.strip()[:500]}")
        finally:
            run("hdiutil", "detach", "-force", folder)
    if plan == "adhoc":
        return out
    code, text = run("codesign", "--verify", "--strict", dmg)
    _, shown = run("codesign", "--display", "--verbose=4", dmg)
    if code != 0 or not re.search(rf"^TeamIdentifier={TEAM}$", shown, re.M) or "\nTimestamp=" not in shown:
        out.append(f"{dmg.name} has no valid Developer ID signature with a timestamp: {text.strip()}")
    if plan == "notarized":
        for command in (
            ("xcrun", "stapler", "validate", dmg),
            ("spctl", "--assess", "--type", "open", "--context", "context:primary-signature", dmg),
        ):
            code, text = run(*command)
            if code != 0:
                out.append(f"{dmg.name}: {command[0]} says {text.strip()}")
    return out


def unpack(package: Path, folder: Path) -> Path:
    subprocess.run(["tar", "-xzf", str(package), "-C", str(folder)], check=True)
    (app,) = folder.glob("*.app")
    return app


def check(package: Path, dmg: Path, version: str, plan: str) -> list[str]:
    if out := archive_problems(package):
        return out
    with tempfile.TemporaryDirectory() as folder:
        app = unpack(package, Path(folder))
        out = info_problems(app, version) + arch_problems(app) + signature_problems(app, plan)
        return out + dmg_problems(dmg, app, plan)


def previous(plan: str) -> list[str]:
    repo = os.environ["GITHUB_REPOSITORY"]
    for version in sorted(ready.published(), key=ready.number, reverse=True):
        names = ready.run("gh", "api", f"repos/{repo}/releases/tags/v{version}", "--jq", ".assets[].name").split()
        package = next((name for name in names if PACKAGE.fullmatch(name)), None)
        if package is None:
            continue
        with tempfile.TemporaryDirectory() as folder:
            ready.run("gh", "release", "download", f"v{version}", "--repo", repo, "--pattern", package, "--dir", folder)
            app = unpack(Path(folder) / package, Path(folder))
            old = signature_of(app)
        print(f"{version} is signed as {old}, this release will be {plan}")
        if RANK[plan] < RANK[old]:
            return [
                f"the Mac app of {version} is {old}; this release would only be {plan}, and SoluxHub would refuse it"
            ]
        return []
    print("no published release has a Mac app yet: nothing to compare")
    return []


def main(argv: list[str]) -> int:
    args = argv[1:]
    if len(args) != {"check": 5, "previous": 2}.get(args[0] if args else "", -1) or args[-1] not in RANK:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    found = check(Path(args[1]), Path(args[2]), *args[3:]) if args[0] == "check" else previous(args[1])
    for problem in found:
        print(f"::error::{problem}")
    if found:
        return 1
    if args[0] == "check":
        print(f"{Path(args[1]).name} and {Path(args[2]).name}: ok, signed as {args[4]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
