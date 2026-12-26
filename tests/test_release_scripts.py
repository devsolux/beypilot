"""The release scripts (scripts/release): readiness, signing plan, notes, the
Mac app's checks, notarization and the tag. gh and Apple's tools are stand-ins;
git runs in throwaway repositories."""

from __future__ import annotations

import io
import itertools
import os
import plistlib
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/release"))

import mac_app  # noqa: E402
import notes  # noqa: E402
import plan  # noqa: E402
import ready  # noqa: E402

posix = pytest.mark.skipif(sys.platform == "win32", reason="needs a POSIX shell")


def fake(folder: Path, name: str, body: str) -> None:
    folder.mkdir(exist_ok=True)
    (folder / name).write_text(f"#!/bin/bash\n{body}\n")
    (folder / name).chmod(0o755)


# ---------------------------------------------------------------- plan
def has(*names: str) -> dict[str, bool]:
    return {name: name in names for name in plan.NAMES}


@pytest.mark.parametrize(
    "names, macos, notary, warnings",
    [
        ((*plan.CERTIFICATE, *plan.APPLE_ID), "notarized", "apple-id", 0),
        ((*plan.CERTIFICATE, *plan.APPLE_ID, *plan.API_KEY), "notarized", "apple-id", 0),
        ((*plan.CERTIFICATE, *plan.API_KEY), "notarized", "api-key", 0),
        (plan.CERTIFICATE, "developer-id", "none", 1),
        ((), "adhoc", "none", 1),
        (plan.APPLE_ID, "adhoc", "none", 2),  # Apple notarizes nothing without the certificate
        (plan.API_KEY, "adhoc", "none", 2),
    ],
)
def test_the_first_matching_apple_case_counts(names, macos, notary, warnings):
    found = plan.decide(has(*names))
    assert (found.macos, found.notary, len(found.warnings), found.errors) == (macos, notary, warnings, [])


@pytest.mark.parametrize("group", [plan.APPLE_ID, plan.API_KEY, plan.CERTIFICATE])
def test_a_partial_apple_set_stops_and_names_what_is_missing(group):
    for n in range(1, len(group)):
        for some in itertools.combinations(group, n):
            found = plan.decide(has(*some))
            assert len(found.errors) == 1
            named = found.errors[0].split("Missing: ")[1].split(". ")[0].split(", ")
            assert named == [name for name in group if name not in some]


def test_azure_signs_only_with_all_six_values():
    assert plan.decide(has(*plan.AZURE)).windows == "azure"
    for n in range(len(plan.AZURE)):
        for some in itertools.combinations(plan.AZURE, n):
            found = plan.decide(has(*some))
            assert found.windows == "none" and found.errors == [] and len(found.notices) == 1
            assert all(name in found.notices[0] for name in plan.AZURE if name not in some)


def test_the_plan_reaches_the_workflow_and_never_shows_a_value(tmp_path, monkeypatch, capsys):
    for name in plan.NAMES:
        monkeypatch.setenv(f"HAS_{name}", "1")
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "out"))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary"))
    assert plan.main() == 0
    assert (tmp_path / "out").read_text() == "macos=notarized\nnotary=apple-id\nwindows=azure\n"
    assert "| macOS | signed with Developer ID, notarized by Apple" in (tmp_path / "summary").read_text()
    monkeypatch.setenv("HAS_APPLE_PASSWORD", "0")
    assert plan.main() == 1
    monkeypatch.setenv("HAS_APPLE_PASSWORD", "a value by mistake")
    assert plan.main() == 2
    assert "a value by mistake" not in capsys.readouterr().out
    assert (tmp_path / "out").read_text().count("macos=") == 1, "a refused plan hands nothing over"


# ---------------------------------------------------------------- readiness
def git(root: Path, *args: str) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env |= {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    for who in ("AUTHOR", "COMMITTER"):
        env |= {f"GIT_{who}_NAME": "Test", f"GIT_{who}_EMAIL": "test" + "@" + "example.com"}
    done = subprocess.run(["git", *args], cwd=root, env=env, capture_output=True, text=True, check=True)
    return done.stdout.strip()


PUBLISHED = ready.published


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A small project at version 1.2.3 on main, with an origin that has the commit."""
    root = tmp_path / "repo"
    root.mkdir()
    (root / "pyproject.toml").write_text('[project]\nversion = "1.2.3"\n')
    (root / "CHANGELOG.md").write_text(
        "# Changelog\n\n## [1.2.3] - 2026-12-24\n\n- One change.\n\n## [1.2.2]\n\n- Old.\n"
    )
    git(tmp_path, "init", "--quiet", "--bare", "origin.git")
    git(root, "init", "--quiet", "--initial-branch", "main")
    git(root, "remote", "add", "origin", str(tmp_path / "origin.git"))
    git(root, "add", ".")
    git(root, "commit", "--quiet", "-m", "Release 1.2.3")
    git(root, "push", "--quiet", "origin", "main")
    for module in (ready, ready.versions):
        monkeypatch.setattr(module, "ROOT", root)
    monkeypatch.setattr(ready.versions, "COPIES", ())
    monkeypatch.setattr(ready, "published", lambda: ["1.2.2", "1.0.10"])
    monkeypatch.setenv("DEFAULT_BRANCH", "main")
    monkeypatch.setenv("GITHUB_REF_NAME", "v1.2.3")
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "output"))
    return root


def both(capsys) -> tuple[tuple[int, str], tuple[int, str]]:
    """(exit code, output) for a tag and for a dry run."""
    results = []
    for mode in ("tag", "dry-run"):
        code = ready.main(["ready.py", mode])
        results.append((code, capsys.readouterr().out))
    return results[0], results[1]


def test_a_ready_commit_passes_and_hands_over_the_version(repo, tmp_path, capsys):
    tag, dry = both(capsys)
    assert tag == (0, "1.2.3: ready\n") and dry == (0, "1.2.3: ready\n")
    assert (tmp_path / "output").read_text() == "version=1.2.3\n" * 2


@pytest.mark.parametrize("name", ["v1.2.4", "1.2.3", "v1.2.3-rc1", "v01.2.3", "v1.2", "desktop-v1.2.3", "v1.2.3.0"])
def test_only_the_tag_of_this_version_releases(repo, monkeypatch, capsys, name):
    monkeypatch.setenv("GITHUB_REF_NAME", name)
    tag, dry = both(capsys)
    assert tag[0] == 1 and "::error::the tag " in tag[1] and name in tag[1]
    assert dry[0] == 0


@pytest.mark.parametrize("out", [["1.2.3"], ["1.3.0", "1.2.2"], ["1.10.0"]])
def test_the_version_must_be_higher_than_every_published_one(repo, monkeypatch, capsys, out):
    monkeypatch.setattr(ready, "published", lambda: out)
    tag, dry = both(capsys)
    assert tag[0] == 1 and "::error::1.2.3 is not higher than" in tag[1]
    assert dry[0] == 0 and "::notice::A release would stop here: 1.2.3 is not higher than" in dry[1]


def test_versions_are_compared_as_numbers(repo, monkeypatch, capsys):
    monkeypatch.setattr(ready, "published", lambda: ["1.2.2", "1.1.10", "0.99.99"])
    assert both(capsys)[0][0] == 0


def test_the_commit_must_be_on_the_default_branch(repo, capsys):
    git(repo, "commit", "--quiet", "--allow-empty", "-m", "Not pushed")
    tag, dry = both(capsys)
    assert tag[0] == 1 and "::error::this commit is not on the default branch main" in tag[1]
    assert dry[0] == 0 and "::notice::" in dry[1]


def test_the_changelog_needs_a_section_with_changes(repo, capsys):
    for text in ("# Changelog\n\n## [1.2.2]\n\n- Old.\n", "# Changelog\n\n## [1.2.3]\n\n## [1.2.2]\n\n- Old.\n"):
        (repo / "CHANGELOG.md").write_text(text)
        tag, dry = both(capsys)
        assert tag[0] == 1 and "::error::CHANGELOG.md has no changes under ## [1.2.3]" in tag[1]
        assert dry[0] == 0


def test_a_copy_with_another_version_stops_a_dry_run_too(repo, monkeypatch, capsys):
    copy = ready.versions.Copy("other.txt", r"(?m)^version (.*)$", "other")
    (repo / "other.txt").write_text("version 1.2.2\n")
    monkeypatch.setattr(ready.versions, "COPIES", (copy,))
    tag, dry = both(capsys)
    assert tag[0] == dry[0] == 1 and "::error::other.txt" in dry[1]


@posix
def test_published_reads_stable_releases_only(tmp_path, monkeypatch):
    fake(tmp_path / "bin", "gh", 'echo "$@" >"$SEEN"; printf "v1.2.3\\nv1.10.0\\nnightly\\nv2.0.0-rc1\\nv01.0.0\\n"')
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("SEEN", str(tmp_path / "seen"))
    monkeypatch.setenv("GITHUB_REPOSITORY", "devsolux/beypilot")
    assert ready.published() == ["1.2.3", "1.10.0"]
    asked = (tmp_path / "seen").read_text()
    assert "--paginate repos/devsolux/beypilot/releases?per_page=100" in asked
    assert "select((.draft or .prerelease) | not)" in asked
    fake(tmp_path / "bin", "gh", "echo 'HTTP 502' >&2; exit 1")
    with pytest.raises(SystemExit, match="HTTP 502"):
        ready.published()


@posix
@pytest.mark.parametrize("gh", ["echo 'HTTP 502' >&2; exit 1", None])
def test_without_an_answer_from_github_only_a_dry_run_goes_on(repo, tmp_path, monkeypatch, capsys, gh):
    monkeypatch.setattr(ready, "published", PUBLISHED)
    monkeypatch.setenv("GITHUB_REPOSITORY", "devsolux/beypilot")
    if gh:
        fake(tmp_path / "bin", "gh", gh)
        monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}")
    else:  # act's image has no gh
        real = subprocess.run

        def missing(command, **rest):
            return real(["/no/gh" if command[0] == "gh" else command[0], *command[1:]], **rest)

        monkeypatch.setattr(ready.subprocess, "run", missing)
    tag, dry = both(capsys)
    reason = "HTTP 502" if gh else "gh is not installed"
    assert tag[0] == 1 and "::error::the published releases are unknown" in tag[1] and reason in tag[1]
    assert dry[0] == 0 and "::notice::A release would stop here: the published releases are unknown" in dry[1]


# ---------------------------------------------------------------- make release-check and release-tag
@pytest.fixture
def project(repo, tmp_path):
    """The repository of `repo`, with the scripts that make release-tag runs."""
    for name in ("scripts/version.py", "scripts/release/tag.py"):
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        text = (ROOT / name).read_text(encoding="utf-8")
        if name.endswith("version.py"):
            text = text.replace("COPIES: tuple[Copy, ...] = (", "COPIES: tuple[Copy, ...] = () and (")
        (repo / name).write_text(text, encoding="utf-8")
    (repo / ".gitignore").write_text("__pycache__/\n")
    git(repo, "add", ".")
    git(repo, "commit", "--quiet", "-m", "Scripts")

    def tag(command: str) -> tuple[int, str]:
        env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_COMMITTER_NAME": "Test"}
        env |= {"GIT_COMMITTER_EMAIL": "test" + "@" + "example.com"}
        done = subprocess.run(
            [sys.executable, "scripts/release/tag.py", command], cwd=repo, env=env, capture_output=True, text=True
        )
        return done.returncode, done.stdout + done.stderr

    return repo, tag


def test_a_passed_check_allows_exactly_one_tag_on_its_commit(project):
    repo, tag = project
    assert tag("begin")[0] == 0 and tag("pass")[0] == 0
    code, out = tag("create")
    assert code == 0 and "git push origin main" in out and "git push origin v1.2.3" in out and "--tags" not in out
    assert git(repo, "rev-parse", "v1.2.3^{commit}") == git(repo, "rev-parse", "HEAD")
    assert git(repo, "status", "--porcelain") == "", "the result is kept inside the Git folder"
    code, out = tag("create")
    assert code == 1 and "never moved or used again" in out


def test_no_tag_without_a_passed_check(project):
    repo, tag = project
    assert tag("create")[0] == 1
    tag("begin")
    assert tag("create")[0] == 1  # it started, and did not pass
    assert tag("pass")[0] == 0
    tag("begin")  # a new start forgets the old pass
    code, out = tag("create")
    assert code == 1 and "has not passed for this commit" in out
    assert git(repo, "tag") == ""


def test_no_tag_with_uncommitted_files(project):
    repo, tag = project
    (repo / "new.txt").write_text("x")
    assert tag("begin")[0] == 1
    (repo / "new.txt").unlink()
    tag("begin")
    (repo / "CHANGELOG.md").write_text("changed while the checks ran")
    assert tag("pass")[0] == 1
    git(repo, "checkout", "--quiet", "CHANGELOG.md")
    assert tag("pass")[0] == 0
    (repo / "new.txt").write_text("x")
    code, out = tag("create")
    assert code == 1 and "uncommitted files" in out


def test_no_tag_on_a_later_commit(project):
    repo, tag = project
    tag("begin")
    tag("pass")
    git(repo, "commit", "--quiet", "--allow-empty", "-m", "Later")
    code, out = tag("create")
    assert code == 1 and "it passed for" in out
    tag("begin")
    git(repo, "commit", "--quiet", "--allow-empty", "-m", "While the checks ran")
    assert tag("pass")[0] == 1


@pytest.mark.parametrize("mark", ["[skip ci]", "[ci skip]", "[no ci]", "[skip actions]", "[actions skip]"])
def test_a_commit_that_github_would_skip_is_refused(repo, monkeypatch, mark, capsys):
    git(repo, "commit", "--quiet", "--allow-empty", "-m", f"Release 1.2.3 {mark}")
    assert ready.main(["ready.py", "local"]) == 1
    assert "GitHub would ignore the tag" in capsys.readouterr().out


def test_a_used_tag_is_refused_before_the_release(repo, capsys):
    assert ready.main(["ready.py", "local"]) == 0
    git(repo, "push", "--quiet", "origin", "HEAD:refs/tags/v1.2.3")  # only on the server
    assert ready.main(["ready.py", "local"]) == 1
    assert "1.2.3 is not higher than 1.2.3, the highest tag" in capsys.readouterr().out


# ---------------------------------------------------------------- notes
@pytest.mark.parametrize("macos", plan.MACOS_TEXT)
@pytest.mark.parametrize("windows", plan.WINDOWS_TEXT)
def test_the_notes_say_how_to_check_open_and_update(macos, windows):
    text = notes.notes("1.2.3", "devsolux/beypilot", macos, windows, "- One change.")
    assert text.startswith("- One change.\n")
    assert plan.MACOS_TEXT[macos] in text and plan.WINDOWS_TEXT[windows] in text
    assert ("Open Anyway" in text) == (macos != "notarized")
    assert ("SmartScreen" in text) == (windows != "azure")
    assert "cosign verify-blob" in text
    # People cannot get SoluxHub yet, and its repository is private: the download comes first, without a link.
    assert text.index("Download the file for your computer") < text.index("SoluxHub")
    assert "github.com/devsolux/soluxhub" not in text.lower()
    assert "https://github.com/devsolux/beypilot/.github/workflows/release.yml@refs/tags/v1.2.3" in text
    for name in mac_app.ready.stable([]) + ["linux-aarch64.AppImage", "windows-arm64.exe", "macos-aarch64.dmg"]:
        assert f"`Beypilot-1.2.3-{name}`" in text


# ---------------------------------------------------------------- the Mac app
def package(path: Path, *entries: tuple[str, str, object]) -> Path:
    """An archive of (kind, name, content or link target)."""
    with tarfile.open(path, "w:gz") as tar:
        for kind, name, what in entries:
            info = tarfile.TarInfo(name)
            data = None
            if kind == "dir":
                info.type = tarfile.DIRTYPE
            elif kind == "file":
                info.size, data = len(what), io.BytesIO(what)
            elif kind == "pipe":
                info.type = tarfile.FIFOTYPE
            else:
                info.type = tarfile.SYMTYPE if kind == "link" else tarfile.LNKTYPE
                info.linkname = what
            tar.addfile(info, data)
    return path


APP = [("dir", "Beypilot.app", None), ("file", "Beypilot.app/a", b"x"), ("link", "Beypilot.app/b/c", "../a")]


@pytest.mark.parametrize(
    "entry, problem",
    [
        (None, None),
        (("file", "README.md", b"x"), "the top level holds"),
        (("file", "../x", b"x"), "leaves the app"),
        (("file", "/x", b"x"), "leaves the app"),
        (("file", "Beypilot.app/._a", b"x"), "hidden macOS file"),
        (("link", "Beypilot.app/d", "/etc/passwd"), "a link that leaves the app"),
        (("link", "Beypilot.app/d", "../../x"), "a link that leaves the app"),
        (("hard", "Beypilot.app/d", "Beypilot.app/a"), "not a folder, a file or a link"),
        (("pipe", "Beypilot.app/d", None), "not a folder, a file or a link"),
        (("file", "Beypilot.app/A", b"x"), "differ only in case"),
        (("file", "Beypilot.app/big", b"\0" * 1_000_000), "more than SoluxHub accepts"),
    ],
)
def test_the_package_holds_only_what_soluxhub_accepts(tmp_path, entry, problem):
    found = mac_app.archive_problems(package(tmp_path / "p.tar.gz", *APP, *([entry] if entry else [])))
    assert found == [] if problem is None else any(problem in p for p in found), found


def make_app(folder: Path, **info) -> Path:
    app = folder / "Beypilot.app"
    (app / "Contents/MacOS").mkdir(parents=True)
    plist = {
        "CFBundleIdentifier": mac_app.APP_ID,
        "CFBundleShortVersionString": "1.2.3",
        "CFBundleExecutable": "Beypilot",
        "LSUIElement": True,
        "LSMinimumSystemVersion": "14.0",
    } | info
    (app / "Contents/Info.plist").write_bytes(plistlib.dumps(plist))
    (app / "Contents/MacOS/Beypilot").write_bytes(b"\xcf\xfa\xed\xfe" + b"\0" * 60)
    return app


@pytest.mark.parametrize(
    "info, problem",
    [
        ({}, None),
        ({"CFBundleIdentifier": "com.example.other"}, "CFBundleIdentifier"),
        ({"CFBundleShortVersionString": "v1.2.3"}, "CFBundleShortVersionString"),
        ({"LSUIElement": False}, "LSUIElement"),
        ({"LSMinimumSystemVersion": ""}, "is not set"),
        ({"LSMinimumSystemVersion": "14.4"}, None),
        ({"LSMinimumSystemVersion": "14.5"}, "higher than 14.4"),
        ({"LSMinimumSystemVersion": "26.0"}, "higher than 14.4"),
    ],
)
def test_the_app_names_itself_and_its_version(tmp_path, info, problem):
    found = mac_app.info_problems(make_app(tmp_path, **info), "1.2.3")
    assert found == [] if problem is None else any(problem in p for p in found), found


GOOD_SIGNATURE = """Identifier=com.devsolux.beypilot
CodeDirectory v=20500 size=1 flags=0x10000(runtime) hashes=1
Authority=Developer ID Application: Example (BJN7MCFNM8)
Timestamp=24. Dec 2026 at 12:00:00
TeamIdentifier=BJN7MCFNM8
"""
ADHOC_SIGNATURE = """Identifier=com.devsolux.beypilot
CodeDirectory v=20400 size=1 flags=0x2(adhoc) hashes=1
Signature=adhoc
TeamIdentifier=not set
"""


@pytest.fixture
def apple(monkeypatch):
    """Stand-ins for codesign, stapler, spctl and lipo."""
    state = {"signature": GOOD_SIGNATURE, "stapled": True, "gatekeeper": True, "valid": True, "archs": "arm64"}

    def run(*command):
        words = [str(c) for c in command]
        if words[:2] == ["codesign", "--verify"]:
            return (0, "") if state["valid"] else (1, "a sealed resource is missing or invalid")
        if words[0] == "codesign":
            return 0, state["signature"]
        if "stapler" in words:
            return (0, "") if state["stapled"] else (65, "does not have a ticket stapled to it")
        if words[0] == "spctl":
            return (0, "") if state["gatekeeper"] else (3, "rejected")
        assert words[0] == "lipo", words
        return 0, state["archs"]

    monkeypatch.setattr(mac_app, "run", run)
    return state


@pytest.mark.parametrize(
    "change, plan_, problem",
    [
        ({}, "notarized", None),
        ({"stapled": False}, "developer-id", None),
        ({"signature": ADHOC_SIGNATURE}, "adhoc", None),
        # Weaker or stronger than planned: never published silently.
        ({"stapled": False}, "notarized", "signed as developer-id, planned was notarized"),
        ({"signature": ADHOC_SIGNATURE}, "notarized", "signed as adhoc, planned was notarized"),
        ({}, "adhoc", "signed as notarized, planned was adhoc"),
        ({"gatekeeper": False}, "notarized", "Gatekeeper refuses the app"),
        ({"signature": GOOD_SIGNATURE.replace("BJN7MCFNM8", "ABCDE12345")}, "notarized", "no team BJN7MCFNM8"),
        ({"signature": GOOD_SIGNATURE.replace("(runtime)", "(none)")}, "notarized", "no hardened runtime"),
        ({"signature": GOOD_SIGNATURE.replace("Timestamp=", "Signed Time=")}, "notarized", "no timestamp"),
        ({"signature": ADHOC_SIGNATURE.replace("(adhoc)", "(adhoc,runtime)")}, "adhoc", "hardened runtime"),
        ({"signature": GOOD_SIGNATURE.replace("beypilot", "other")}, "notarized", "no identifier"),
    ],
)
def test_the_signature_is_the_planned_one(tmp_path, apple, change, plan_, problem):
    apple.update(change)
    found = mac_app.signature_problems(make_app(tmp_path), plan_)
    assert found == [] if problem is None else any(problem in p for p in found), found


def test_a_broken_signature_stops(tmp_path, apple):
    apple["valid"] = False
    with pytest.raises(SystemExit, match="does not verify"):
        mac_app.signature_problems(make_app(tmp_path), "notarized")


def test_no_program_inside_uses_the_apps_identifier(tmp_path, apple):
    app = make_app(tmp_path)
    (app / "Contents/helper").write_bytes(b"\xcf\xfa\xed\xfe" + b"\0" * 60)
    assert "Contents/helper has the identifier of the app" in mac_app.signature_problems(app, "notarized")


def test_every_program_is_for_apple_silicon_only(tmp_path, apple):
    app = make_app(tmp_path)
    assert mac_app.arch_problems(app) == []
    for archs in ("x86_64 arm64", "x86_64", "arm64e"):
        apple["archs"] = archs
        assert mac_app.arch_problems(app) == [f"Contents/MacOS/Beypilot is {archs}, expected only arm64"]


@pytest.mark.parametrize("old", mac_app.RANK)
@pytest.mark.parametrize("new", mac_app.RANK)
@pytest.mark.parametrize("name", ["Beypilot-1.2.2-macos-aarch64.app.tar.gz", "Beypilot-1.2.2-macos-arm64.app.tar.gz"])
def test_a_signature_never_gets_weaker(monkeypatch, old, new, name):
    monkeypatch.setenv("GITHUB_REPOSITORY", "devsolux/beypilot")
    monkeypatch.setattr(ready, "published", lambda: ["1.2.1", "1.2.2"])
    asked = []

    def run(*command):
        asked.append(command)
        return f"{name}\nSHA256SUMS\n"

    monkeypatch.setattr(ready, "run", run)
    monkeypatch.setattr(mac_app, "unpack", lambda package, folder: folder)
    monkeypatch.setattr(mac_app, "signature_of", lambda app: old)
    found = mac_app.previous(new)
    assert bool(found) == (mac_app.RANK[new] < mac_app.RANK[old]), found
    assert "tags/v1.2.2" in asked[0][2], "the newest release is compared"


def test_without_a_published_mac_app_there_is_nothing_to_compare(monkeypatch):
    monkeypatch.setenv("GITHUB_REPOSITORY", "devsolux/beypilot")
    monkeypatch.setattr(ready, "published", lambda: [])
    assert mac_app.previous("adhoc") == []


@pytest.mark.skipif(not shutil.which("plutil"), reason="needs macOS's plutil")
@pytest.mark.parametrize(
    "answer, code, accepted",
    [
        ('{"status": "Accepted", "id": "abc"}', 0, True),
        ('{"status": "Invalid", "id": "abc"}', 0, False),  # notarytool itself ends with 0 here
        ('{"status": "In Progress", "id": "abc"}', 1, False),  # the time limit
        ("no network", 1, False),
    ],
)
def test_only_an_accepted_answer_counts_as_notarized(tmp_path, answer, code, accepted):
    fake(
        tmp_path / "bin",
        "xcrun",
        f"""if [ "$2" = log ]; then echo "APPLE LOG for $3 with ${{*:4}}"; exit 0; fi
[[ " $* " == *" --wait --timeout 30m "* ]] || exit 9
echo '{answer}'; exit {code}""",
    )
    (tmp_path / "a.zip").touch()
    done = subprocess.run(
        ["sh", ROOT / "scripts/release/notarize.sh", tmp_path / "a.zip", "--keychain-profile", "a name"],
        env={**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}"},
        capture_output=True,
        text=True,
    )
    assert (done.returncode == 0) == accepted, done.stderr
    has_log = "APPLE LOG for abc with --keychain-profile a name" in done.stderr
    assert has_log == (not accepted and "abc" in answer)


def test_the_app_is_packed_from_the_finished_app():
    script = (ROOT / "scripts/build_dmg.sh").read_text(encoding="utf-8")
    order = [
        '"$HELPER" sign',
        'notarize "$ZIP"',
        'stapler staple "$APP"',
        "COPYFILE_DISABLE=1 tar -czf",
        "hdiutil create",
        'codesign --force --timestamp --sign "$IDENTITY" "$DMG"',
        'notarize "$DMG"',
        'stapler staple "$DMG"',
    ]
    at = [script.index(part) for part in order]
    assert at == sorted(at)
    assert "--deep" not in script and "lipo -create" not in script


def test_the_build_signs_with_what_it_is_given():
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import dmg_brain
    finally:
        sys.path.remove(str(ROOT / "scripts"))
    login = {"BEYPILOT_NOTARY_PROFILE": "release", "BEYPILOT_NOTARY_KEYCHAIN": "/a folder/signing.keychain-db"}
    identity = {"BEYPILOT_SIGN_ID": "Developer ID Application: Example (TEAM123456)"}
    assert dmg_brain.plan({})["mode"] == dmg_brain.plan(login)["mode"] == "adhoc"
    assert dmg_brain.plan(identity)["mode"] == "signed"
    full = dmg_brain.plan(identity | login)
    assert full["mode"] == "notarize"
    assert full["notary"] == ["--keychain-profile", "release", "--keychain", "/a folder/signing.keychain-db"]
    real = dmg_brain.codesign_args("Developer ID Application: Example (TEAM123456)")
    assert real[-3:] == ["--options", "runtime", "--timestamp"]
    adhoc = dmg_brain.codesign_args(None)
    assert adhoc == ["codesign", "--force", "--sign", "-"], "no hardened runtime and no timestamp"
