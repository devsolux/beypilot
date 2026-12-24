"""The one-line installer (install.sh served by the website).

Runs the real script against a fake release folder (file:// URL) with a good
hash, a bad hash and a missing entry. A bad or missing hash must fail and
install nothing. No network, no sudo, nothing outside tmp_path."""

import hashlib
import os
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
# Dev tree: the website source; exported tree: the website itself.
CANDIDATES = [ROOT / "scripts" / "public" / "site" / "install.sh", ROOT / "docs" / "install.sh"]
SCRIPT = next((p for p in CANDIDATES if p.exists()), None)
if SCRIPT is None:
    pytest.skip("install.sh not present", allow_module_level=True)

IS_MAC = sys.platform == "darwin" and shutil.which("hdiutil") is not None
DMG = "Beypilot-9.9.0-macos-aarch64.dmg"
APPIMAGE = "Beypilot-9.9.0-linux-x86_64.AppImage"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_sums(release: Path, entries: dict[str, str]) -> None:
    (release / "SHA256SUMS").write_text("".join(f"{h}  {n}\n" for n, h in entries.items()), encoding="utf-8")


def run(tmp_path: Path, release: Path, dest: Path, **extra: str) -> subprocess.CompletedProcess:
    tmpdir = tmp_path / "t"
    tmpdir.mkdir(exist_ok=True)
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin:/usr/sbin:/sbin"),
        "HOME": str(tmp_path / "home"),
        "TMPDIR": str(tmpdir),
        "BEYPILOT_RELEASE_URL": release.as_uri(),
        "BEYPILOT_INSTALL_DIR": str(dest),
        "BEYPILOT_NO_OPEN": "1",
        **extra,
    }
    return subprocess.run(["sh", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=120)


def leftovers(tmp_path: Path) -> list[Path]:
    return list((tmp_path / "t").iterdir())


def mounted(tmp_path: Path) -> bool:
    """Is anything still mounted under the script's temp folder? (Checks mount
    points, not `hdiutil info`: macOS may attach a new DMG on its own to scan it.)"""
    table = subprocess.run(["mount"], capture_output=True, text=True).stdout
    t = tmp_path / "t"
    return str(t) in table or str(t.resolve()) in table


@pytest.fixture
def mac_release(tmp_path):
    """A release folder with a real DMG holding a tiny Beypilot.app."""
    if not IS_MAC:
        pytest.skip("needs macOS hdiutil")
    src = tmp_path / "dmgroot"
    app = src / "Beypilot.app" / "Contents"
    (app / "MacOS").mkdir(parents=True)
    (app / "Info.plist").write_bytes(
        plistlib.dumps(
            {"CFBundleIdentifier": "test.beypilot.fake", "CFBundleExecutable": "Beypilot", "CFBundleVersion": "9.9"}
        )
    )
    exe = app / "MacOS" / "Beypilot"
    exe.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    exe.chmod(0o755)
    release = tmp_path / "release"
    release.mkdir()
    subprocess.run(
        [
            "hdiutil",
            "create",
            "-quiet",
            "-srcfolder",
            str(src),
            "-volname",
            "Beypilot",
            "-format",
            "UDZO",
            "-ov",
            str(release / DMG),
        ],
        check=True,
        timeout=120,
    )
    yield release
    detach_images_under(tmp_path)


def detach_images_under(root: Path) -> None:
    """macOS sometimes attaches a freshly made DMG by itself (no mount point)
    to scan it. Detach any image of ours so the test leaves nothing behind."""
    out = subprocess.run(["hdiutil", "info", "-plist"], capture_output=True, timeout=30).stdout
    try:
        images = plistlib.loads(out).get("images", [])
    except Exception:
        return
    prefixes = (str(root), str(root.resolve()))
    for image in images:
        if str(image.get("image-path", "")).startswith(prefixes):
            devs = [e["dev-entry"] for e in image.get("system-entities", []) if "dev-entry" in e]
            if devs:
                subprocess.run(
                    ["hdiutil", "detach", "-force", "-quiet", min(devs, key=len)], capture_output=True, timeout=30
                )


@pytest.fixture
def linux_release(tmp_path):
    release = tmp_path / "release"
    release.mkdir()
    (release / APPIMAGE).write_bytes(b"\x7fELF fake appimage\n")
    return release


def test_shellcheck_clean():
    sc = shutil.which("shellcheck")
    if not sc:
        pytest.skip("shellcheck not installed")
    r = subprocess.run([sc, "-s", "sh", str(SCRIPT)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_script_runs_only_from_its_last_line():
    """A download cut short must run nothing: all work happens in main, called last."""
    lines = [ln for ln in SCRIPT.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]
    assert lines[-1] == 'main "$@"'
    assert not [ln for ln in lines if "sudo" in ln.split("#")[0]]


def test_good_hash_installs_the_app(tmp_path, mac_release):
    write_sums(mac_release, {DMG: sha256(mac_release / DMG)})
    dest = tmp_path / "Apps"
    r = run(tmp_path, mac_release, dest)
    assert r.returncode == 0, r.stdout + r.stderr
    plist = dest / "Beypilot.app" / "Contents" / "Info.plist"
    assert plistlib.loads(plist.read_bytes())["CFBundleVersion"] == "9.9"
    assert os.access(dest / "Beypilot.app" / "Contents" / "MacOS" / "Beypilot", os.X_OK)
    assert "Checksum OK" in r.stdout
    assert not (dest / ".Beypilot.app.installing").exists()
    assert not mounted(tmp_path) and not leftovers(tmp_path)


def test_good_hash_replaces_an_older_install(tmp_path, mac_release):
    write_sums(mac_release, {DMG: sha256(mac_release / DMG).upper()})  # case of the hex does not matter
    dest = tmp_path / "Apps"
    (dest / "Beypilot.app" / "old").mkdir(parents=True)
    r = run(tmp_path, mac_release, dest)
    assert r.returncode == 0, r.stdout + r.stderr
    assert not (dest / "Beypilot.app" / "old").exists()
    assert (dest / "Beypilot.app" / "Contents" / "Info.plist").exists()


@pytest.mark.parametrize("sums", ["bad", "missing", "malformed"])
def test_bad_or_missing_hash_installs_nothing(tmp_path, mac_release, sums):
    good = sha256(mac_release / DMG)
    if sums == "bad":
        write_sums(mac_release, {DMG: good[:-1] + ("0" if good[-1] != "0" else "1")})
    elif sums == "missing":
        write_sums(mac_release, {"Beypilot-9.9.0-macos-x86_64.dmg": good})
    else:
        write_sums(mac_release, {DMG: good[:40]})
    dest = tmp_path / "Apps"
    r = run(tmp_path, mac_release, dest)
    assert r.returncode != 0
    assert "nothing was installed" in r.stderr
    assert not dest.exists() or not any(dest.iterdir())
    assert not mounted(tmp_path) and not leftovers(tmp_path)


def test_bad_hash_keeps_the_existing_install(tmp_path, mac_release):
    write_sums(mac_release, {DMG: "0" * 64})
    dest = tmp_path / "Apps"
    keep = dest / "Beypilot.app" / "keep"
    keep.mkdir(parents=True)
    r = run(tmp_path, mac_release, dest)
    assert r.returncode != 0 and "checksum mismatch" in r.stderr
    assert keep.exists() and sorted(p.name for p in dest.iterdir()) == ["Beypilot.app"]


def test_missing_release_fails(tmp_path):
    release = tmp_path / "empty"
    release.mkdir()
    dest = tmp_path / "Apps"
    r = run(tmp_path, release, dest, BEYPILOT_OS="Linux", BEYPILOT_ARCH="x86_64")
    assert r.returncode != 0 and "could not download" in r.stderr
    assert not dest.exists()


def test_linux_good_hash_installs_the_appimage(tmp_path, linux_release):
    write_sums(linux_release, {APPIMAGE: sha256(linux_release / APPIMAGE)})
    dest = tmp_path / "bin"
    r = run(tmp_path, linux_release, dest, BEYPILOT_OS="Linux", BEYPILOT_ARCH="x86_64")
    assert r.returncode == 0, r.stdout + r.stderr
    installed = dest / "beypilot"
    assert installed.read_bytes() == (linux_release / APPIMAGE).read_bytes()
    assert os.access(installed, os.X_OK)
    assert not leftovers(tmp_path)


def test_linux_bad_hash_installs_nothing(tmp_path, linux_release):
    write_sums(linux_release, {APPIMAGE: "f" * 64})
    dest = tmp_path / "bin"
    r = run(tmp_path, linux_release, dest, BEYPILOT_OS="Linux", BEYPILOT_ARCH="x86_64")
    assert r.returncode != 0 and "checksum mismatch" in r.stderr
    assert not (dest / "beypilot").exists() and not leftovers(tmp_path)


def test_linux_picks_the_file_for_this_processor(tmp_path, linux_release):
    arm = APPIMAGE.replace("x86_64", "aarch64")
    (linux_release / arm).write_bytes(b"\x7fELF for arm\n")
    write_sums(linux_release, {n: sha256(linux_release / n) for n in (APPIMAGE, arm)})
    r = run(tmp_path, linux_release, tmp_path / "bin", BEYPILOT_OS="Linux", BEYPILOT_ARCH="aarch64")
    assert r.returncode == 0, r.stdout + r.stderr
    assert (tmp_path / "bin" / "beypilot").read_bytes() == (linux_release / arm).read_bytes()
    r = run(tmp_path, linux_release, tmp_path / "bin", BEYPILOT_OS="Linux", BEYPILOT_ARCH="riscv64")
    assert r.returncode != 0 and "x86_64 and aarch64" in r.stderr


@pytest.mark.parametrize(
    "name",
    [
        "Beypilot-linux-x86_64.AppImage",
        "Beypilot-9.9.0-rc1-linux-x86_64.AppImage",
        "Beypilot-../9.9.0-linux-x86_64.AppImage",
        "Other-9.9.0-linux-x86_64.AppImage",
        APPIMAGE + ".sigstore.json",
    ],
)
def test_only_a_file_named_like_a_release_file_is_taken(tmp_path, linux_release, name):
    write_sums(linux_release, {name: "0" * 64})
    r = run(tmp_path, linux_release, tmp_path / "bin", BEYPILOT_OS="Linux", BEYPILOT_ARCH="x86_64")
    assert r.returncode != 0 and "lists no file for this computer" in r.stderr
    assert not (tmp_path / "bin").exists() and not leftovers(tmp_path)


def test_the_file_comes_from_the_release_that_names_it(tmp_path, linux_release):
    """Without a mirror: SHA256SUMS of the latest release, then the file of exactly that version."""
    write_sums(linux_release, {APPIMAGE: sha256(linux_release / APPIMAGE)})
    fakes = tmp_path / "fakes"
    fakes.mkdir()
    (fakes / "curl").write_text(
        '#!/bin/sh\nfor url in "$@"; do :; done\necho "$url" >>"$SEEN"\n'
        'while [ "$1" != -o ]; do shift; done\ncp "$FILES/${url##*/}" "$2"\n'
    )
    (fakes / "curl").chmod(0o755)
    seen = tmp_path / "seen"
    path = f"{fakes}{os.pathsep}{os.environ['PATH']}"
    env = {"PATH": path, "SEEN": str(seen), "FILES": str(linux_release), "BEYPILOT_RELEASE_URL": ""}
    r = run(tmp_path, linux_release, tmp_path / "bin", BEYPILOT_OS="Linux", BEYPILOT_ARCH="x86_64", **env)
    assert r.returncode == 0, r.stdout + r.stderr
    releases = "https://github.com/devsolux/beypilot/releases"
    assert seen.read_text().split() == [
        f"{releases}/latest/download/SHA256SUMS",
        f"{releases}/download/v9.9.0/{APPIMAGE}",
    ]


def test_windows_prints_the_release_page(tmp_path, linux_release):
    r = run(tmp_path, linux_release, tmp_path / "x", BEYPILOT_OS="MINGW64_NT-10.0")
    assert r.returncode == 0
    assert "https://github.com/devsolux/beypilot/releases/latest\n" in r.stdout
    assert "-windows-x64.exe" in r.stdout and "-windows-arm64.exe" in r.stdout
    assert not (tmp_path / "x").exists()


def test_unrendered_template_refuses_to_guess_a_repo(tmp_path):
    if "{{REPO_SLUG}}" not in SCRIPT.read_text(encoding="utf-8"):
        pytest.skip("rendered copy")
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(tmp_path), "BEYPILOT_OS": "Linux"}
    r = subprocess.run(["sh", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=30)
    assert r.returncode != 0 and "unrendered template" in r.stderr
