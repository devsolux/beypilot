"""Build the Windows installer: the client, the bundled brain and an NSIS installer. Stdlib only.

    python clients/windows/packaging/build.py stage --arch x64|arm64        the finished files, out/<arch>/stage
    python clients/windows/packaging/build.py uninstaller --arch x64|arm64  the uninstaller alone, to sign it
    python clients/windows/packaging/build.py installer --arch x64|arm64    out/Beypilot-<version>-windows-<arch>.exe
    python clients/windows/packaging/build.py signed <file or folder>...    every program has a valid signature and a timestamp

Runs on Windows x64 for both architectures: arm64 is cross-compiled. Without
signing, `stage` and `installer` are enough. With signing (the Release
workflow): `stage`, sign the files in out/<arch>/unsigned.txt, `uninstaller`,
sign out/<arch>/uninstall.exe, `installer`, sign the installer.

What `stage` does:
  1. The client, with the C runtime linked in: a clean Windows has no Visual C++
     runtime. No path of this computer stays in it.
  2. The python.org embeddable Python, pinned by version and SHA-256. The Python
     Software Foundation signs its programs, so Windows Smart App Control lets
     the brain start (public #810). Every file must have its expected signer.
  3. The brain's dependencies from scripts/brain-lock-windows.txt (hashes, wheels
     only, PyPI only), then the brain itself, built offline from this checkout.
     The host Python must have the same MAJOR.MINOR version; it compiles the
     byte-code for both architectures.
  4. The launchers, the license and the leak check.

It needs cargo with the pinned toolchain and the two Windows targets, and pwsh
for the signatures. It uploads and publishes nothing.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = HERE / "out"
CACHE = OUT / "cache"

# python.org stopped Windows binaries for 3.13 after 3.13.17 (later security
# releases are source only). Change the version and both SHA-256 together; the
# signers below can change with it, and the build then names every file.
PYTHON_VERSION = "3.13.17"
NSIS_VERSION = "3.13"
NSIS = (
    # The build Tauri mirrors on GitHub; byte for byte the zip of nsis.sourceforge.io.
    f"https://github.com/tauri-apps/binary-releases/releases/download/nsis-{NSIS_VERSION}/nsis-{NSIS_VERSION}.zip",
    "ba63dffc4410ee89193e1cb5a41989991bd77c61068da17e3156d136b7b0b3d8",
)


class Target:
    def __init__(self, triple: str, embed: str, sha256: str, wheels: str, machine: int):
        self.triple = triple
        self.python = (
            f"https://www.python.org/ftp/python/{PYTHON_VERSION}/python-{PYTHON_VERSION}-embed-{embed}.zip",
            sha256,
        )
        self.wheels = wheels  # pip's platform
        self.machine = machine  # in the header of every program


TARGETS = {
    "x64": Target(
        "x86_64-pc-windows-msvc",
        "amd64",
        "9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38",
        "win_amd64",
        0x8664,
    ),
    "arm64": Target(
        "aarch64-pc-windows-msvc",
        "arm64",
        "7b58787a047b400edbfcb539aa3cdb4e2ed77bf0f22cae42b7c01cedd7dd6614",
        "win_arm64",
        0xAA64,
    ),
}
# python.org's arm64 zip carries this one as an x64 file. Nothing in it needs it.
OTHER_MACHINE = ("brain/python/vcruntime140_1.dll",)

# Who signs the files of the embeddable Python: the certificate's SHA-1, as
# Windows reports it, and its exact name.
PSF = "Python Software Foundation"
PSF_SIGNERS = {
    "BC3C0F36FC89EE2CAB2F6A91C724C8C0DB625032": PSF,  # python.exe, the core DLLs and the .pyd files
    "D168B1A7474EF0190D23B7CABEB4482986ED73F6": PSF,  # libcrypto, libssl
    "36168EE17C1A240517388540C903BB6717DD2563": PSF,  # libffi-8.dll
}
# Windows ships the same two runtime DLLs, and may name its own catalog's
# signature instead of the one in the file.
MS_SIGNERS = {
    "2650247AC56048BC7928663C02733D25898A1D6E": "Microsoft Windows Software Compatibility Publisher",
    "AD714D3C4B2B794A95441375C954130E9109EF4C": "Microsoft Windows",
    "21CA9DD6DA7C57C3A599880D17317D7BDA31899C": "Microsoft Corporation",
}
MS_FILES = ("vcruntime140.dll", "vcruntime140_1.dll")

PROGRAMS = (".exe", ".dll", ".pyd")
VC_RUNTIME = re.compile(r"(vcruntime\d+(_\d+)?|msvcp\d+(_\w+)?|vccorlib\d+|concrt\d+)\.dll", re.IGNORECASE)

# What the brain never runs. setuptools only builds the brain: its launchers
# are unsigned, and distutils-precedence.pth would run at every start. Of
# pywin32 it uses what mcp imports (mcp/os/win32/utilities.py), so Pythonwin,
# COM, ISAPI, the service host, demos, tests and the other modules go.
PRUNE = (
    "setuptools",
    "setuptools-*.dist-info",
    "_distutils_hack",
    "distutils-precedence.pth",
    "adodbapi",
    "isapi",
    "pythonwin",
    "win32com",
    "win32comext",
    "pythoncom.py",
    "PyWin32.chm",
    "win32/Demos",
    "win32/test",
    "win32/scripts",
    "win32/include",
    "win32/libs",
    "pywin32_system32/pythoncom*.dll",
)
WIN32_KEEP = ("win32api.pyd", "win32job.pyd", "_win32sysloader.pyd")
LAUNCHERS = ("beypilot.cmd", "beypilot-brain.cmd", "bin/beypilot-brain.cmd")


def fail(text: str) -> SystemExit:
    return SystemExit(f"error: {text}")


def step(text: str) -> None:
    print(f"==> {text}", flush=True)


def run(command: list[str | Path], what: str, **options) -> None:
    if subprocess.run([str(c) for c in command], check=False, **options).returncode != 0:
        raise fail(f"{what} failed")


def programs(folder: Path) -> list[Path]:
    return sorted(p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in PROGRAMS)


def fetch(url: str, sha256: str) -> Path:
    """A pinned download, kept in out/cache and checked on every use."""
    CACHE.mkdir(parents=True, exist_ok=True)
    file = CACHE / url.rsplit("/", 1)[1]
    if not file.is_file():
        for attempt in range(1, 4):
            try:
                with urllib.request.urlopen(url, timeout=60) as answer:
                    file.write_bytes(answer.read())
                break
            except OSError as error:
                print(f"    {url}: {error} (attempt {attempt} of 3)")
        else:
            raise fail(f"could not download {url}")
    got = hashlib.sha256(file.read_bytes()).hexdigest()
    if got != sha256:
        file.unlink()
        raise fail(f"{file.name} has SHA-256 {got}, expected {sha256}; deleted it")
    return file


# ---------------------------------------------------------------- program files
def machine(data: bytes) -> int:
    """The processor a program was built for."""
    header = struct.unpack_from("<I", data, 0x3C)[0] if data[:2] == b"MZ" else -1
    if header < 0 or data[header : header + 4] != b"PE\0\0":
        raise ValueError("not a Windows program")
    return struct.unpack_from("<H", data, header + 4)[0]


def imports(data: bytes) -> list[str]:
    """The DLL names in a program's import and delay-load import tables."""
    machine(data)  # a real program
    header = struct.unpack_from("<I", data, 0x3C)[0]
    count, optional_size = struct.unpack_from("<H", data, header + 6)[0], struct.unpack_from("<H", data, header + 20)[0]
    optional = header + 24
    directories = optional + {0x10B: 96, 0x20B: 112}[struct.unpack_from("<H", data, optional)[0]]
    sections = []
    for i in range(count):
        size, address, raw_size, raw = struct.unpack_from("<IIII", data, optional + optional_size + 40 * i + 8)
        sections.append((address, max(size, raw_size), raw))

    def offset(address: int) -> int:
        for start, size, raw in sections:
            if start <= address < start + size:
                return address - start + raw
        raise ValueError(f"address {address:#x} is in no section")

    names = []
    # (directory, size of one entry, where the entry holds the name's address)
    for index, size, name_at in ((1, 20, 12), (13, 32, 4)):
        address, length = struct.unpack_from("<II", data, directories + 8 * index)
        if not address or not length:
            continue
        at = offset(address)
        while any(entry := data[at : at + size]) and len(entry) == size:
            name = offset(struct.unpack_from("<I", entry, name_at)[0])
            names.append(data[name : data.index(b"\0", name)].decode("ascii"))
            at += size
    return names


def machine_problems(stage: Path, target: Target) -> list[str]:
    out = []
    for path in programs(stage):
        name = path.relative_to(stage).as_posix()
        got = machine(path.read_bytes())
        if got != target.machine and name not in OTHER_MACHINE:
            out.append(f"{name} is built for {got:#x}, expected {target.machine:#x}")
    return out


# ---------------------------------------------------------------- signatures
SIGNATURES = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$name = [System.Security.Cryptography.X509Certificates.X509NameType]::SimpleName
$found = foreach ($line in [IO.File]::ReadAllLines($env:BEYPILOT_FILES)) {
  $s = Get-AuthenticodeSignature -LiteralPath $line
  $c = $s.SignerCertificate
  [pscustomobject]@{
    path = $line
    status = "$($s.Status)"
    signer = $(if ($c) { $c.GetNameInfo($name, $false) } else { '' })
    thumbprint = $(if ($c) { $c.Thumbprint.ToUpperInvariant() } else { '' })
    timestamp = $null -ne $s.TimeStamperCertificate
  }
}
ConvertTo-Json -Compress -InputObject @($found)
"""


def signatures(files: list[Path]) -> list[dict]:
    """What Windows says about each file's Authenticode signature."""
    OUT.mkdir(parents=True, exist_ok=True)
    listing = OUT / "signatures.txt"
    listing.write_text("".join(f"{f}\n" for f in files), encoding="utf-8")
    done = subprocess.run(
        ["pwsh", "-NoProfile", "-NonInteractive", "-Command", SIGNATURES],
        env={**os.environ, "BEYPILOT_FILES": str(listing)},
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    listing.unlink()
    if done.returncode != 0:
        raise fail(f"could not read the signatures: {done.stderr.strip()}")
    found = json.loads(done.stdout)
    if len(found) != len(files):
        raise fail(f"Windows answered for {len(found)} of {len(files)} files")
    return found


def signer_problems(found: list[dict]) -> list[str]:
    """Every file of the embeddable Python that its expected signer did not sign."""
    out = []
    for one in found:
        name = re.split(r"[\\/]", one["path"])[-1]
        signers = MS_SIGNERS if name in MS_FILES else PSF_SIGNERS
        if one["status"] != "Valid" or signers.get(one["thumbprint"]) != one["signer"]:
            out.append(f"{name}: {one['status']}, signer {one['signer']!r}, thumbprint {one['thumbprint'] or 'none'}")
    return out


def signed(paths: list[Path]) -> None:
    files = [f for p in paths for f in (programs(p) if p.is_dir() else [p])]
    bad = [one for one in signatures(files) if one["status"] != "Valid" or not one["timestamp"]]
    for one in bad:
        print(f"::error::{one['path']}: signature {one['status']}, timestamp: {'yes' if one['timestamp'] else 'no'}")
    if bad:
        raise fail(f"{len(bad)} of {len(files)} programs have no valid signature with a timestamp")
    print(f"{len(files)} programs: every signature is valid and has a timestamp")


# ---------------------------------------------------------------- stage
def cargo_home() -> Path:
    return Path(os.environ.get("CARGO_HOME") or Path.home() / ".cargo")


def client(target: Target, stage: Path) -> None:
    # 0x1F between the flags: Cargo splits RUSTFLAGS at every space, and a
    # Windows account can be called "First Last".
    flags = (
        "-C",
        "target-feature=+crt-static",
        f"--remap-path-prefix={ROOT}=beypilot",
        f"--remap-path-prefix={cargo_home()}=cargo",
    )
    env = {k: v for k, v in os.environ.items() if k != "RUSTFLAGS"} | {"CARGO_ENCODED_RUSTFLAGS": "\x1f".join(flags)}
    manifest = ROOT / "clients" / "Cargo.toml"
    build = ["cargo", "build", "--locked", "--release", "--manifest-path", manifest, "--target", target.triple]
    run([*build, "-p", "beypilot-windows", "--bin", "beypilot-windows"], "cargo build", env=env)
    folder = Path(os.environ.get("CARGO_TARGET_DIR") or ROOT / "clients" / "target")
    (stage / "bin").mkdir(parents=True)
    exe = Path(shutil.copy2(folder / target.triple / "release" / "beypilot-windows.exe", stage / "bin"))
    if needs := [name for name in imports(exe.read_bytes()) if VC_RUNTIME.fullmatch(name)]:
        raise fail(f"the client needs {', '.join(needs)}, which a clean Windows does not have")


def embedded_python(target: Target, python: Path) -> Path:
    """Unpack the pinned Python and open its sys.path to site-packages, which this returns."""
    with zipfile.ZipFile(fetch(*target.python)) as archive:
        archive.extractall(python)
    (pth,) = python.glob("python*._pth")  # the whole sys.path of an embeddable Python
    site = python / "Lib" / "site-packages"
    site.mkdir(parents=True)
    pth.write_text(f"{pth.stem}.zip\n.\nLib\\site-packages\nimport site\n", encoding="ascii", newline="\r\n")
    return site


def check_python_signers(python: Path) -> None:
    files = programs(python)
    if len(files) < 10:
        raise fail(f"only {len(files)} programs in the embeddable Python")
    if problems := signer_problems(signatures(files)):
        raise fail("unexpected signatures in the embeddable Python:\n  " + "\n  ".join(problems))


def brain(target: Target, site: Path, work: Path) -> None:
    """The locked wheels for the target, then the brain. No pip setting of this computer counts."""
    minor = PYTHON_VERSION.rsplit(".", 1)[0]
    if sys.version_info[:2] != tuple(int(part) for part in minor.split(".")):
        raise fail(f"this script runs on Python {sys.version.split()[0]}; it needs {minor}, like the bundled one")
    lock, tool = ROOT / "scripts" / "brain-lock-windows.txt", ROOT / "scripts" / "dmg_brain.py"
    run([sys.executable, "-I", tool, "check-lock", "--target", "windows"], "the check of the lock file")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PIP_")}
    env |= {"PIP_CONFIG_FILE": os.devnull, "PIP_NO_INPUT": "1"}
    cache = os.environ.get("BEYPILOT_PIP_CACHE")
    install = [
        "install",
        "--quiet",
        "--disable-pip-version-check",
        "--no-compile",
        "--no-warn-script-location",
        "--no-deps",
    ]
    install += ["--cache-dir", cache] if cache else ["--no-cache-dir"]
    locked = ["--require-hashes", "--only-binary", ":all:", "--index-url", "https://pypi.org/simple", "-r", str(lock)]
    # A throwaway venv with the same locked set: it has the setuptools that
    # builds the brain, and `pip check` proves that the set is complete.
    venv = work / "build-venv"
    shutil.rmtree(venv, ignore_errors=True)
    run([sys.executable, "-I", "-m", "venv", venv], "the build venv")
    pip = [next(p for p in (venv / "Scripts" / "python.exe", venv / "bin" / "python") if p.exists()), "-I", "-m", "pip"]
    run([*pip, *install, *locked], "pip install of the build venv", env=env)
    if sys.platform == "win32":
        run([*pip, "check"], "pip check", env=env)
    report = work / "pip-report.json"
    platform = ["--platform", target.wheels, "--python-version", minor, "--implementation", "cp"]
    run([*pip, *install, *locked, *platform, "--target", site, "--report", report], "pip install", env=env)
    run([sys.executable, "-I", tool, "check-report", "--target", "windows", "--report", report], "the pip report")
    shutil.rmtree(site / "bin")  # console scripts, with the path of this Python inside
    # From a clean copy: a stale build/ in the checkout must not get in.
    project = work / "project"
    shutil.rmtree(project, ignore_errors=True)
    shutil.copytree(ROOT / "src", project / "src", ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    for name in ("pyproject.toml", "README.md", "LICENSE"):
        shutil.copy2(ROOT / name, project / name)
    run(
        [*pip, *install, "--no-build-isolation", "--no-index", "--target", site, project],
        "pip install of the brain",
        env=env,
    )
    shutil.rmtree(venv)
    shutil.rmtree(project)


def prune(site: Path) -> None:
    for pattern in PRUNE:
        found = list(site.glob(pattern))
        if not found:
            raise fail(f"nothing matches {pattern} in site-packages: its layout changed, correct PRUNE")
        for path in found:
            shutil.rmtree(path) if path.is_dir() else path.unlink()
    if missing := [name for name in WIN32_KEEP if not (site / "win32" / name).is_file()]:
        raise fail(f"pywin32 has no win32/{missing[0]}: its layout changed, correct WIN32_KEEP")
    for path in programs(site / "win32"):
        if path.name not in WIN32_KEEP:
            path.unlink()
    # The brain's own console scripts, and direct_url.json with the path of this checkout.
    shutil.rmtree(site / "bin")
    for path in site.glob("*.dist-info/direct_url.json"):
        path.unlink()


def compile_python(python: Path) -> None:
    # unchecked-hash: valid wherever the files land. -s and -p: no path of this
    # computer. -B and -f: what the compiler imports itself is compiled like the rest.
    for cache in python.rglob("__pycache__"):
        shutil.rmtree(cache)
    options = ["-f", "-q", "-j", "0", "--invalidation-mode", "unchecked-hash", "-s", python, "-p", "brain/python"]
    run([sys.executable, "-I", "-B", "-m", "compileall", *options, python / "Lib"], "compileall")


def texts(stage: Path) -> None:
    """The launchers and the license, with CRLF line ends: cmd can miss a label in a file with LF only."""
    for name, source in [(n, HERE / n) for n in LAUNCHERS] + [("LICENSE.txt", ROOT / "LICENSE")]:
        text = source.read_text(encoding="ascii")
        (stage / name).write_text(text, encoding="ascii", newline="\r\n")
    shutil.copy2(HERE / "user_path.py", stage / "brain" / "user_path.py")


def leaks(stage: Path) -> list[str]:
    """Files that name this checkout, or, among the files we build, the cargo home.

    The wheels are left out of the second check: their makers built them on
    GitHub's runners too, with the same home folder."""

    def needles(*paths: Path) -> list[bytes]:
        return [form.encode() for p in paths for form in {str(p), p.as_posix(), str(p).replace("\\", "\\\\")}]

    site = stage / "brain" / "python" / "Lib" / "site-packages"
    own = [stage / "bin", site / "beypilot", *site.glob("beypilot-*.dist-info")]
    if len(own) != 3 or not all(folder.is_dir() for folder in own):
        raise fail("the files to check for build paths were not found")
    everywhere, ours = needles(ROOT), needles(cargo_home())
    out = []
    for path in sorted(p for p in stage.rglob("*") if p.is_file()):
        data = path.read_bytes()
        mine = any(folder in path.parents for folder in own)
        if any(n in data for n in everywhere) or (mine and any(n in data for n in ours)):
            out.append(path.relative_to(stage).as_posix())
    return out


def stage(arch: str) -> None:
    target, work = TARGETS[arch], OUT / arch
    folder = work / "stage"
    shutil.rmtree(work, ignore_errors=True)
    folder.mkdir(parents=True)
    step(f"client for {target.triple}")
    client(target, folder)
    step(f"python.org embeddable Python {PYTHON_VERSION}")
    python = folder / "brain" / "python"
    site = embedded_python(target, python)
    check_python_signers(python)
    step("brain and its hash-locked dependencies")
    brain(target, site, work)
    finish(arch, folder)
    unsigned = [Path(one["path"]) for one in signatures(programs(folder)) if one["status"] != "Valid"]
    # The signing action reads paths relative to this list.
    (work / "unsigned.txt").write_text("".join(f"{p.relative_to(work)}\n" for p in unsigned), encoding="utf-8")
    print(f"{len(unsigned)} programs have no signature yet: {work / 'unsigned.txt'}")


def finish(arch: str, folder: Path) -> None:
    python = folder / "brain" / "python"
    site = python / "Lib" / "site-packages"
    prune(site)
    compile_python(python)
    texts(folder)
    if problems := machine_problems(folder, TARGETS[arch]):
        raise fail("programs for another processor:\n  " + "\n  ".join(problems))
    if found := leaks(folder):
        raise fail("paths of this computer in:\n  " + "\n  ".join(found[:20]))


# ---------------------------------------------------------------- installer
def makensis() -> str:
    """The pinned NSIS on Windows; elsewhere the one on PATH, to try the script."""
    if sys.platform != "win32":
        return shutil.which("makensis") or "makensis"
    folder = CACHE / f"nsis-{NSIS_VERSION}"
    if not (folder / "makensis.exe").is_file():
        with zipfile.ZipFile(fetch(*NSIS)) as archive:
            archive.extractall(CACHE)
    return str(folder / "makensis.exe")


def project_version() -> str:
    sys.path.insert(0, str(ROOT / "scripts"))
    import version

    return version.read()


def nsis(arch: str, outfile: Path, **defines: Path) -> None:
    values = {
        "VERSION": project_version(),
        "ARCH": arch,
        "STAGE": OUT / arch / "stage",
        "OUTFILE": outfile,
        "ICON": HERE / "beypilot.ico",
        "PYTHON": sys.executable,
        "BUILD": Path(__file__).resolve(),
        **defines,
    }
    # -WX: a warning stops the build. -V2: warnings and errors only.
    command = [makensis(), "-V2", "-WX", "-INPUTCHARSET", "UTF8", *(f"-D{k}={v}" for k, v in values.items())]
    run([*command, HERE / "Beypilot.nsi"], "makensis")


def uninstaller(arch: str) -> None:
    probe = OUT / arch / "unsigned-installer.exe"
    nsis(arch, probe, EXPORT_UNINSTALLER=OUT / arch / "uninstall.exe")
    probe.unlink()
    print(f"built {OUT / arch / 'uninstall.exe'}")


def installer(arch: str) -> None:
    ready = OUT / arch / "uninstall.exe"
    outfile = OUT / f"Beypilot-{project_version()}-windows-{arch}.exe"
    nsis(arch, outfile, **({"SIGNED_UNINSTALLER": ready} if ready.is_file() else {}))
    print(f"built {outfile}\nsha256 {hashlib.sha256(outfile.read_bytes()).hexdigest()}")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("stage", "uninstaller", "installer"):
        commands.add_parser(name).add_argument("--arch", choices=sorted(TARGETS), required=True)
    commands.add_parser("signed").add_argument("paths", nargs="+", type=Path)
    copy = commands.add_parser("copy")  # called by Beypilot.nsi
    copy.add_argument("source", type=Path)
    copy.add_argument("destination", type=Path)
    args = parser.parse_args(argv[1:])
    if args.command == "signed":
        signed(args.paths)
    elif args.command == "copy":
        shutil.copyfile(args.source, args.destination)
    else:
        {"stage": stage, "uninstaller": uninstaller, "installer": installer}[args.command](args.arch)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
