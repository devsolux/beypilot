""".github/workflows/release.yml: the shell steps that sign and publish run no
code from the repository, so their code is in the workflow. These tests take it
from there and run it against stand-ins for gh, cosign and Apple's tools.
Nothing is signed, uploaded or published."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
JOBS = ["prepare", "build-macos", "build-linux", "build-windows", "check-linux", "check-windows-arm64"]
JOBS += ["collect", "sign", "publish"]

shell = pytest.mark.skipif(
    sys.platform == "win32" or not shutil.which("sha256sum") or not shutil.which("jq"),
    reason="needs bash, sha256sum and jq",
)


def job(name: str) -> str:
    return re.search(rf"(?ms)^  {name}:\n(.*?)(?=^  \S|\Z)", WORKFLOW.split("\njobs:\n", 1)[1]).group(1)


def step(job_name: str, name: str) -> str:
    """One step of a job, as its YAML."""
    return next(
        s
        for s in re.split(r"(?m)^      - ", job(job_name).split("    steps:\n", 1)[1])
        if s.startswith(f"name: {name}\n")
    )


def script(job_name: str, name: str) -> str:
    text = step(job_name, name)
    block = re.search(r"(?ms)^        run: \|\n(.*?)(?=^ {0,8}\S|\Z)", text)
    if block:
        return textwrap.dedent(block.group(1))
    return re.search(r"(?m)^        run: (.+)$", text).group(1)


class Runner:
    """A folder like the runner's, with stand-ins for the tools in front of PATH."""

    def __init__(self, root: Path):
        self.root, self.bin, self.temp, self.dist = root, root / "bin", root / "temp", root / "dist"
        for folder in (self.bin, self.temp, self.dist):
            folder.mkdir()
        self.env = {
            "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
            "HOME": str(root),
            "RUNNER_TEMP": str(self.temp),
            "GITHUB_ENV": str(root / "github-env"),
            "GITHUB_STEP_SUMMARY": str(root / "summary"),
            "GITHUB_REPOSITORY": "devsolux/beypilot",
            "GITHUB_SERVER_URL": "https://github.com",
            "GITHUB_WORKFLOW_REF": "devsolux/beypilot/.github/workflows/release.yml@refs/tags/v1.2.3",
            "CALLS": str(root / "calls"),
        }
        self.tool("sleep", 'echo "sleep $1" >>"$CALLS"')
        if sys.platform == "darwin":  # the two options of the runner's GNU tools that macOS lacks
            self.tool("stat", 'wc -c <"$3" | tr -d " "')
            self.tool("find", "ls -A")

    def tool(self, name: str, body: str, shebang: str = "/bin/bash") -> None:
        (self.bin / name).write_text(f"#!{shebang}\n{body}\n", encoding="utf-8")
        (self.bin / name).chmod(0o755)

    def calls(self, tool: str) -> list[str]:
        path = Path(self.env["CALLS"])
        lines = path.read_text().splitlines() if path.exists() else []
        return [line for line in lines if line.split(" ", 1)[0] == tool]

    def run(self, job_name: str, name: str, cwd: Path | None = None, **env: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", script(job_name, name)],
            cwd=cwd or self.root,
            env=self.env | env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=60,
        )


@pytest.fixture
def runner(tmp_path):
    return Runner(tmp_path)


# ---------------------------------------------------------------- the order of the jobs
def test_nothing_is_built_before_the_commit_is_ready_and_nothing_published_before_all_checks():
    assert re.findall(r"(?m)^  ([\w-]+):$", WORKFLOW.split("\njobs:\n", 1)[1]) == JOBS
    needs = {name: re.findall(r"[\w-]+", (re.findall(r"(?m)^    needs: (.+)$", job(name)) or [""])[0]) for name in JOBS}

    def all_needs(name: str) -> set[str]:
        return set(needs[name]).union(*(all_needs(other) for other in needs[name]))

    assert needs["prepare"] == []
    assert all_needs("sign") == set(JOBS) - {"sign", "publish"}
    assert all_needs("publish") == set(JOBS) - {"publish"}
    assert "ready.py" in job("prepare") and job("prepare").index("ready.py") < job("prepare").index("plan.py")


def test_only_a_pushed_tag_publishes():
    condition = re.search(r"(?m)^    if: (.+)$", job("publish")).group(1)
    assert condition == "github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')"
    # Everything that writes to a release is in this job, and no other step may skip or fake it.
    for word in ("contents: write", "gh release", "--method"):
        assert WORKFLOW.count(word) == job("publish").count(word) > 0, word


def test_a_dry_run_gets_no_secret_of_the_release_environment():
    for name in JOBS:
        text = job(name)
        environments = re.findall(r"(?m)^    environment: (.+)$", text)
        if re.search(r"secrets\.(APPLE|AZURE)", text):
            assert environments == ["${{ github.event_name == 'push' && 'release' || '' }}"], name
        else:
            assert environments == [], name


def test_a_secret_reaches_only_the_step_that_needs_it():
    steps = re.split(r"(?m)^      - ", WORKFLOW)
    assert "{{ secrets." not in steps[0]
    using = {}
    for text in steps:
        names = set(re.findall(r"secrets\.(\w+)", text))
        if names and not re.search(r"(?m)^\s+HAS_", text):
            using[text.splitlines()[0]] = names
    assert set().union(*using.values()) == {
        "APPLE_CERTIFICATE",
        "APPLE_CERTIFICATE_PASSWORD",
        "APPLE_ID",
        "APPLE_PASSWORD",
        "APPLE_TEAM_ID",
        "APPLE_API_KEY",
        "APPLE_API_ISSUER",
        "APPLE_API_PRIVATE_KEY",
        "AZURE_TENANT_ID",
        "AZURE_CLIENT_ID",
        "AZURE_CLIENT_SECRET",
        "COSIGN_PRIVATE_KEY",
        "COSIGN_PASSWORD",
    }
    assert all("cache" not in name.lower() and "Build" not in name for name in using), using


def test_windows_signs_the_programs_then_the_uninstaller_then_the_installer():
    text = job("build-windows")
    order = [
        "build.py stage",
        "name: Tests that need Windows",
        "name: Sign the programs",
        "build.py uninstaller",
        "name: Sign the uninstaller",
        "build.py installer",
        "name: Sign the installer",
        "build.py signed",
        "check.py installer",
        "name: release-windows-",
    ]
    at = [text.index(part) for part in order]
    assert at == sorted(at)
    signing = [s for s in re.split(r"(?m)^      - ", text) if "Azure/artifact-signing-action@" in s]
    assert len(signing) == 3
    for one in signing:
        assert "if: needs.prepare.outputs.windows == 'azure'" in one
        assert "timestamp-rfc3161: http" in one and "file-digest: SHA256" in one


# ---------------------------------------------------------------- the Mac's keychain
IDENTITY = "Developer ID Application: Example (BJN7MCFNM8)"
NOT_SECRET = {
    "APPLE_CERTIFICATE": "bm90IGEgY2VydGlmaWNhdGU=",
    "APPLE_CERTIFICATE_PASSWORD": "placeholder one",
    "APPLE_ID": "placeholder two",
    "APPLE_PASSWORD": "placeholder three",
    "APPLE_TEAM_ID": "BJN7MCFNM8",
    "APPLE_API_KEY": "placeholder four",
    "APPLE_API_ISSUER": "placeholder five",
    "APPLE_API_PRIVATE_KEY": "placeholder six\nin two lines",
}


def apple(runner: Runner, *identities: str, fails: str = "") -> None:
    listed = "\n".join(f'  {i}) {"A" * 40} "{name}"' for i, name in enumerate(identities, 1))
    runner.tool(
        "security",
        f"""echo "security $1" >>"$CALLS"
if [ "$1" = "{fails}" ]; then echo "security: $1 failed" >&2; exit 1; fi
case "$1" in
  create-keychain) touch "${{@: -1}}" ;;
  delete-keychain) rm "$2" ;;
  find-identity) cat <<'END'
{listed}
     {len(identities)} valid identities found
END
  ;;
esac""",
    )
    runner.tool("uuidgen", "echo a-password-for-this-run")
    runner.tool("xcrun", 'echo "xcrun $*" >>"$CALLS"')


CERTIFICATE_STEP = "Signing certificate into a temporary keychain"
CLEANUP = "Remove the keychain and the key files"


@shell
def test_the_certificate_gives_one_identity_and_leaves_no_file(runner):
    apple(runner, IDENTITY)
    done = runner.run("build-macos", CERTIFICATE_STEP, **NOT_SECRET)
    assert done.returncode == 0, done.stdout
    assert Path(runner.env["GITHUB_ENV"]).read_text() == f"BEYPILOT_SIGN_ID={IDENTITY}\n"
    assert sorted(p.name for p in runner.temp.iterdir()) == ["signing.keychain-db"]
    assert not any(value in done.stdout for name, value in NOT_SECRET.items() if name != "APPLE_TEAM_ID")
    assert runner.run("build-macos", CLEANUP).returncode == 0
    assert list(runner.temp.iterdir()) == []


@shell
@pytest.mark.parametrize(
    "identities",
    [(), ("Apple Development: Example (BJN7MCFNM8)",), (IDENTITY, IDENTITY.replace("Example", "Other"))],
    ids=["expired or missing", "another kind", "two"],
)
def test_without_exactly_one_valid_identity_the_release_stops(runner, identities):
    apple(runner, *identities)
    done = runner.run("build-macos", CERTIFICATE_STEP, **NOT_SECRET)
    assert done.returncode == 1 and "::error::APPLE_CERTIFICATE must hold exactly one valid" in done.stdout
    assert not Path(runner.env["GITHUB_ENV"]).exists()


@shell
def test_a_wrong_password_stops_and_the_cleanup_removes_everything(runner):
    apple(runner, IDENTITY, fails="import")
    assert runner.run("build-macos", CERTIFICATE_STEP, **NOT_SECRET).returncode == 1
    assert (runner.temp / "certificate.p12").exists()
    assert "if: always()" in step("build-macos", CLEANUP)
    assert runner.run("build-macos", CLEANUP).returncode == 0
    assert list(runner.temp.iterdir()) == []


@shell
@pytest.mark.parametrize(
    "name, needed",
    [
        ("Notary login with the Apple ID", ["--apple-id placeholder two", "--password placeholder three"]),
        ("Notary login with the App Store Connect key", ["--key-id placeholder four", "--issuer placeholder five"]),
    ],
)
def test_the_notary_login_stays_in_the_temporary_keychain(runner, name, needed):
    apple(runner)
    done = runner.run("build-macos", name, **NOT_SECRET)
    assert done.returncode == 0, done.stdout
    keychain = f"{runner.temp}/signing.keychain-db"
    (call,) = runner.calls("xcrun")
    assert f"notarytool store-credentials beypilot-release --keychain {keychain}" in call
    assert all(part in call for part in needed)
    assert Path(runner.env["GITHUB_ENV"]).read_text() == (
        f"BEYPILOT_NOTARY_PROFILE=beypilot-release\nBEYPILOT_NOTARY_KEYCHAIN={keychain}\n"
    )
    assert list(runner.temp.iterdir()) == [] and "placeholder" not in done.stdout


# ---------------------------------------------------------------- sign
NAMES = ["Beypilot-1.2.3-linux-x86_64.AppImage", "Beypilot-1.2.3-macos-aarch64.dmg"]


def fill(runner: Runner, names: list[str] = NAMES) -> None:
    for name in names:
        (runner.dist / name).write_bytes(name.encode())
    sums = "".join(f"{hashlib.sha256(name.encode()).hexdigest()}  {name}\n" for name in names)
    (runner.dist / "SHA256SUMS").write_text(sums)


@shell
def test_the_signing_job_gets_exactly_the_collected_files(runner):
    name = "The files are the ones that were collected"
    fill(runner)
    assert runner.run("sign", name, runner.dist).returncode == 0
    (runner.dist / "extra.txt").write_text("x")
    done = runner.run("sign", name, runner.dist)
    assert done.returncode == 1 and "do not name the same files" in done.stdout
    (runner.dist / "extra.txt").unlink()
    (runner.dist / NAMES[0]).write_bytes(b"changed")
    assert runner.run("sign", name, runner.dist).returncode == 1
    (runner.dist / NAMES[0]).unlink()
    assert runner.run("sign", name, runner.dist).returncode == 1


def cosign(runner: Runner, *, sign_fails: int = 0, verify_fails: int = 0) -> None:
    """Signs into the bundle; the first calls of each kind fail."""
    runner.tool(
        "cosign",
        f"""echo "cosign $*" >>"$CALLS"
turn() {{ local n; n=$(cat "$HOME/$1" 2>/dev/null || echo 0); echo $((n + 1)) >"$HOME/$1"; [ "$n" -ge "$2" ]; }}
case "$1" in
  sign-blob)
    if [[ " $* " == *" --key "* ]]; then echo '{{"key": true}}' >"$6"; exit 0; fi
    turn signs {sign_fails} || {{ echo "error: no connection to Fulcio" >&2; exit 1; }}
    echo '{{}}' >"$4" ;;
  verify-blob) turn verifies {verify_fails} ;;
esac""",
    )


SIGN = "Sign with Sigstore"
NO_KEY = {"ORIGINAL": "devsolux/beypilot", "COSIGN_PRIVATE_KEY": "", "COSIGN_PASSWORD": ""}


def bundles(runner: Runner) -> list[str]:
    return sorted(p.name for p in runner.dist.iterdir() if p.suffix in (".json", ".bundle"))


@shell
def test_every_file_is_signed_and_read_back_as_soluxhub_does(runner):
    fill(runner)
    cosign(runner)
    done = runner.run("sign", SIGN, runner.dist, **NO_KEY)
    assert done.returncode == 0, done.stdout
    assert bundles(runner) == sorted(f"{name}.sigstore.json" for name in [*NAMES, "SHA256SUMS"])
    verified = [c for c in runner.calls("cosign") if c.startswith("cosign verify-blob")]
    assert len(verified) == 3
    identity = "https://github.com/devsolux/beypilot/.github/workflows/release.yml@refs/tags/v1.2.3"
    for call in verified:
        assert f"--certificate-identity {identity} " in call
        assert "--certificate-oidc-issuer https://token.actions.githubusercontent.com " in call


@shell
@pytest.mark.parametrize("fails", [{"sign_fails": 3}, {"verify_fails": 3}])
def test_sigstore_gets_four_attempts_with_longer_pauses(runner, fails):
    fill(runner)
    cosign(runner, **fails)
    assert runner.run("sign", SIGN, runner.dist, **NO_KEY).returncode == 0
    assert runner.calls("sleep") == ["sleep 15", "sleep 60", "sleep 135"]
    assert len(bundles(runner)) == 3


@shell
@pytest.mark.parametrize("key", ["", "a key of its own"])
def test_without_sigstore_the_original_repository_releases_nothing(runner, key):
    fill(runner)
    cosign(runner, sign_fails=99)
    done = runner.run("sign", SIGN, runner.dist, **NO_KEY | {"COSIGN_PRIVATE_KEY": key})
    assert done.returncode == 1 and "::error::Sigstore did not sign every file" in done.stdout
    assert not any("--key" in call for call in runner.calls("cosign"))


@shell
def test_a_fork_may_sign_with_its_own_key_or_not_at_all(runner):
    fill(runner)
    cosign(runner, sign_fails=99)
    fork = NO_KEY | {"GITHUB_REPOSITORY": "someone/beypilot"}
    done = runner.run("sign", SIGN, runner.dist, **fork)
    assert done.returncode == 0 and "have no Sigstore signature" in done.stdout and bundles(runner) == []
    done = runner.run("sign", SIGN, runner.dist, **fork | {"COSIGN_PRIVATE_KEY": "a key of its own"})
    assert done.returncode == 0 and "SoluxHub does not accept it" in done.stdout
    assert bundles(runner) == sorted(f"{name}.cosign.bundle" for name in [*NAMES, "SHA256SUMS"])
    assert "a key of its own" not in done.stdout


# ---------------------------------------------------------------- publish
GH = r"""
import hashlib, json, os, subprocess, sys
from pathlib import Path

path = Path(os.environ["GH_STATE"])
state = json.loads(path.read_text())
args = sys.argv[1:]
with open(os.environ["CALLS"], "a") as calls:
    calls.write("gh " + " ".join(args) + "\n")


def end(answer, code=0):
    path.write_text(json.dumps(state))
    if code:
        print(answer, file=sys.stderr)
        sys.exit(code)
    if "--jq" in args and answer is not None:
        expression = args[args.index("--jq") + 1]
        sys.exit(subprocess.run(["jq", "-r", expression], input=json.dumps(answer), text=True).returncode)
    sys.exit(0)


if args[:2] == ["release", "upload"]:
    state["uploads"] += 1
    if state["uploads"] <= state["upload_fails"]:
        end("HTTP 502", 1)
    release = next(r for r in state["releases"] if r["tag_name"] == args[2])
    for name in args[3 : args.index("--repo")]:
        data = Path(name).read_bytes()
        digest = "0" * 64 if Path(name).name == state["damaged"] else hashlib.sha256(data).hexdigest()
        release["assets"].append(
            {"name": Path(name).name, "size": len(data), "digest": "sha256:" + digest, "state": "uploaded"}
        )
    end(None)
assert args[0] == "api"
method = args[args.index("--method") + 1] if "--method" in args else "GET"
url = next(a for a in args if a.startswith("repos/")).split("?")[0].removeprefix("repos/devsolux/beypilot/")
fields = {}
for flag, value in zip(args, args[1:]):
    if flag in ("-f", "-F"):
        key, value = value.split("=", 1)
        if flag == "-F":
            value = Path(value[1:]).read_text() if value[0] == "@" else json.loads(value)
        fields[key] = value
if url.startswith("git/ref/tags/"):
    end({"object": {"sha": "abc"}}) if state["tag"] else end("HTTP 404", 1)
if url == "releases" and method == "GET":
    if state["lists"] == state["late_after"]:
        state["releases"].append({"id": 99, "tag_name": "v1.3.0", "draft": False, "prerelease": False, "assets": []})
    state["lists"] += 1
    end(state["releases"])
if url == "releases" and method == "POST":
    state["releases"].append({"id": 7, "assets": [], "html_url": "https://example.com/release"} | fields)
    end(state["releases"][-1])
release = next(r for r in state["releases"] if str(r["id"]) == url.split("/")[1])
if url.endswith("/assets"):
    end(release["assets"])
if method == "DELETE":
    assert release["draft"], "deleted a published release"
    state["releases"].remove(release)
    end(None)
assert method == "PATCH"
release.update(fields)
end(release)
"""


def github(runner: Runner, releases: list[tuple[str, str]] = (), **more) -> None:
    """GitHub with these (tag, kind) releases. A kind is published, draft or prerelease."""
    listed = [
        {"id": i, "tag_name": tag, "draft": kind == "draft", "prerelease": kind == "prerelease", "assets": []}
        for i, (tag, kind) in enumerate(releases, 20)
    ]
    state = {"releases": listed, "tag": True, "uploads": 0, "upload_fails": 0, "damaged": "", "lists": 0}
    (runner.root / "state.json").write_text(json.dumps(state | {"late_after": -1} | more))
    runner.env["GH_STATE"] = str(runner.root / "state.json")
    runner.tool("gh", GH, sys.executable)
    (runner.root / "notes").mkdir()
    (runner.root / "notes/notes.md").write_text("- One change.\n")
    fill(runner)


def publish(runner: Runner, tag: str = "v1.2.3") -> tuple[int, str, dict[str, dict]]:
    done = runner.run("publish", "Draft, upload, compare, publish", TAG=tag)
    releases = json.loads((runner.root / "state.json").read_text())["releases"]
    return done.returncode, done.stdout, {r["tag_name"]: r for r in releases}


@shell
def test_a_release_is_a_draft_until_every_file_is_compared(runner):
    github(
        runner, [("v1.2.2", "published"), ("v1.10.0-rc1", "prerelease"), ("v9.0.0", "draft"), ("nightly", "published")]
    )
    code, out, releases = publish(runner)
    assert code == 0, out
    ours = releases["v1.2.3"]
    assert (ours["draft"], ours["prerelease"], ours["make_latest"]) == (False, False, "true")
    assert (ours["name"], ours["body"]) == ("Beypilot 1.2.3", "- One change.\n")
    assert sorted(a["name"] for a in ours["assets"]) == sorted([*NAMES, "SHA256SUMS"])
    calls = runner.calls("gh")
    assert "draft=true" in next(c for c in calls if "--method POST" in c)
    assert "--method PATCH" in calls[-1] and "releases?per_page=100" in calls[-2], "asked again right before"
    assert releases["v9.0.0"]["draft"], "another version's draft stays"


@shell
def test_the_draft_of_a_failed_run_is_replaced(runner):
    github(runner, [("v1.2.3", "draft")])
    code, out, releases = publish(runner)
    assert code == 0 and "removing the draft 20" in out and releases["v1.2.3"]["id"] == 7


@shell
@pytest.mark.parametrize("tag", ["v1.2.3", "v1.2.4", "v1.10.0", "v2.0.0"])
def test_a_published_version_is_never_changed_or_overtaken(runner, tag):
    github(runner, [(tag, "published")])
    code, out, releases = publish(runner)
    assert code == 1 and f"::error::{tag} is already published" in out
    assert list(releases) == [tag] and not any("POST" in c or "DELETE" in c for c in runner.calls("gh"))


@shell
def test_a_release_with_this_tag_that_is_a_prerelease_stays_too(runner):
    github(runner, [("v1.2.3", "prerelease")])
    code, out, releases = publish(runner)
    assert code == 1 and "is already published" in out and releases["v1.2.3"]["id"] == 20


@shell
def test_a_higher_release_during_the_upload_stops_the_publication(runner):
    github(runner, late_after=2)
    code, out, releases = publish(runner)
    assert code == 1 and "::error::v1.3.0 is already published" in out
    assert releases["v1.2.3"]["draft"]


@shell
def test_the_upload_gets_three_attempts(runner):
    github(runner, upload_fails=2)
    code, out, releases = publish(runner)
    assert code == 0 and out.count("::warning::The upload failed") == 2 and not releases["v1.2.3"]["draft"]


@shell
def test_after_three_failed_uploads_the_draft_stays(runner):
    github(runner, upload_fails=3)
    code, out, releases = publish(runner)
    assert code == 1 and "::error::The upload failed three times" in out and releases["v1.2.3"]["draft"]


@shell
def test_a_damaged_upload_is_never_published(runner):
    github(runner, damaged=NAMES[0])
    code, out, releases = publish(runner)
    assert code == 1 and "::error::The uploaded files differ" in out and releases["v1.2.3"]["draft"]


@shell
@pytest.mark.parametrize("tag", ["v1.2", "v1.2.3-rc1", "1.2.3", "v01.2.3"])
def test_another_kind_of_tag_publishes_nothing(runner, tag):
    github(runner)
    code, out, releases = publish(runner, tag)
    assert code == 1 and "is not v<MAJOR>" in out and releases == {}


@shell
def test_a_tag_that_is_gone_publishes_nothing(runner):
    github(runner, tag=False)
    code, _, releases = publish(runner)
    assert code == 1 and releases == {}
