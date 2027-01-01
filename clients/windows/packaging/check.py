"""Prove the finished installer and the launcher on Windows. Stdlib only.

    python clients/windows/packaging/check.py installer <Beypilot-<version>-windows-<arch>.exe> <version>
    python clients/windows/packaging/check.py launcher

`installer` does what SoluxHub does: install silently, check the exit code, the
folder and the registry, start the installed program and end it, install again as
an update, and uninstall silently. It also starts the installer while Beypilot
runs, which must fail and change nothing. It needs a throwaway computer, such as
GitHub's runners in the Release workflow, and stops when Beypilot is already
installed, so it never touches a copy that somebody uses.

`launcher` runs beypilot.cmd in cmd.exe with stand-ins for the client and the
brain. Nothing is installed, opened or started for real.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

if sys.platform == "win32":
    import winreg

APP_ID = "com.devsolux.beypilot"
HUB_KEY = rf"Software\SoluxHub\Apps\{APP_ID}"
UNINSTALL_KEY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}"
SILENT = ["/S", "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER"]
FILES = (
    "beypilot.cmd",
    "beypilot-brain.cmd",
    "bin/beypilot-windows.exe",
    "bin/beypilot-brain.cmd",
    "brain/python/python.exe",
    "brain/user_path.py",
    "LICENSE.txt",
    "uninstall.exe",
)
# The compiled parts of the brain. The arm64 build could not load them itself.
IMPORTS = (
    "import beypilot.cli, beypilot.server, PIL.Image, mss, cryptography.fernet, pydantic_core, "
    "pywintypes, win32api, win32con, win32job, mcp.os.win32.utilities"
)
# What `beypilot-windows --fake` ends with (clients/windows/README.md).
NO_BRAIN, OWNED_BRAIN = 1, 3


def fail(text: str) -> SystemExit:
    return SystemExit(f"::error::{text}")


def folder() -> Path:
    return Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Beypilot"


def shortcut() -> Path:
    return Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Beypilot.lnk"


def values(key: str) -> dict[str, tuple[object, int]] | None:
    """The values of a key of the current user, or None without the key."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as opened:
            count = winreg.QueryInfoKey(opened)[1]
            return {name: (data, kind) for name, data, kind in (winreg.EnumValue(opened, i) for i in range(count))}
    except FileNotFoundError:
        return None


def user_path() -> list[str]:
    return str((values("Environment") or {}).get("Path", ("", 0))[0]).split(";")


def output(*command: str | Path) -> str:
    done = subprocess.run([str(c) for c in command], capture_output=True, text=True, check=False, timeout=180)
    if done.returncode != 0:
        raise fail(f"{command[0]} ended with {done.returncode}: {done.stdout}{done.stderr}")
    return done.stdout.strip()


def client_code() -> int:
    """How the installed client ends when it only looks for a brain."""
    client = folder() / "bin" / "beypilot-windows.exe"
    return subprocess.run([client, "--fake"], capture_output=True, check=False, timeout=60).returncode


def wait(what: str, ready: Callable[[], bool], seconds: int = 120) -> None:
    end = time.monotonic() + seconds
    while not ready():
        if time.monotonic() > end:
            raise fail(f"after {seconds} s: not {what}")
        time.sleep(1)
    print(f"  {what}")


def install(installer: Path, *more: str) -> int:
    return subprocess.run([installer, *SILENT, *more], check=False, timeout=600).returncode


def check_installed(version: str) -> None:
    here = folder()
    if missing := [name for name in FILES if not (here / name).is_file()]:
        raise fail(f"missing after the installation: {', '.join(missing)}")
    if rest := [p.name for p in here.parent.glob("Beypilot.*")]:
        raise fail(f"the installation left {', '.join(rest)} behind")
    want = {"Version": (version, winreg.REG_SZ), "Program": (str(here / "beypilot.cmd"), winreg.REG_SZ)}
    if (got := values(HUB_KEY)) != want:
        raise fail(f"HKEY_CURRENT_USER\\{HUB_KEY} holds {got}, expected {want}")
    if (entry := values(UNINSTALL_KEY) or {}).get("DisplayVersion", ("",))[0] != version:
        raise fail(f"Installed apps shows {entry}")
    if not shortcut().is_file():
        raise fail(f"no Start menu entry at {shortcut()}")
    if (n := user_path().count(str(here / "bin"))) != 1:
        raise fail(f"{here / 'bin'} is {n} times in the user's PATH, expected once")
    if client_code() != NO_BRAIN:
        raise fail("a brain is running: the installer must not start Beypilot")
    python = here / "brain" / "python" / "python.exe"
    client = output(here / "bin" / "beypilot-windows.exe", "--version")
    brain = output(python, "-I", "-B", "-m", "beypilot.cli", "--version")
    if (client, brain) != (f"beypilot-windows {version}", f"beypilot {version}"):
        raise fail(f"the installed programs say {client!r} and {brain!r}, expected {version}")
    output(python, "-I", "-B", "-c", IMPORTS)
    print(f"  installed: {client}, {brain}, registry, Start menu, PATH")


def check_running(installer: Path, version: str) -> None:
    """Start the program that SoluxHub would start, and end it."""
    program = str((values(HUB_KEY) or {})["Program"][0])
    window = subprocess.Popen(["cmd.exe", "/d", "/c", program], creationflags=subprocess.CREATE_NEW_CONSOLE)
    try:
        wait("the started program runs its own brain", lambda: client_code() == OWNED_BRAIN)
        if (code := install(installer, "/UPDATE")) == 0:
            raise fail("the installer said 0 although Beypilot was running")
        print(f"  while Beypilot runs, the installer ends with {code}")
        if client_code() != OWNED_BRAIN:
            raise fail("the refused installation stopped the running Beypilot")
    finally:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(window.pid)], capture_output=True, check=False)
    wait("ended", lambda: client_code() == NO_BRAIN)
    check_installed(version)


# ---------------------------------------------------------------- launcher
# Ends with the codes in code1.txt, code2.txt, ..., then the one in default.txt.
FAKE_CLIENT = r"""@echo off
setlocal
set /a n=0
if exist "%~dp0count.txt" set /p n=<"%~dp0count.txt"
set /a n+=1
>"%~dp0count.txt" echo %n%
set "c="
if exist "%~dp0code%n%.txt" set /p c=<"%~dp0code%n%.txt"
if not defined c set /p c=<"%~dp0default.txt"
exit /b %c%
"""
# Records the owner token it was started with.
FAKE_BRAIN = '@echo off\n>"%~dp0started.txt" echo %BEYPILOT_OWNER_TOKEN% %BEYPILOT_OWNER_BRAIN%\n'
TOKEN = "0" * 64


def launcher_script() -> str:
    """beypilot.cmd with stand-ins, so nothing waits, opens or listens: the
    client is a .cmd file (started with call), the token a fixed one, and the
    question for a task only says that it was reached."""
    script = (Path(__file__).resolve().parent / "beypilot.cmd").read_text(encoding="ascii")
    for real, stand_in, times in (
        (r"bin\beypilot-windows.exe", r"bin\beypilot-windows.cmd", 1),
        ('"%CLIENT%" --fake', 'call "%CLIENT%" --fake', 2),
        ('start "Beypilot brain" /min "%HERE%', 'call "%HERE%', 1),
        ('set /p "TASK=What should Beypilot do? "', "echo TASK-PROMPT& exit /b 0", 1),
        ('call "%MISSING%" -I -B -c "import secrets; print(secrets.token_hex(32))"', f"echo {TOKEN}", 1),
    ):
        if script.count(real) != times:
            raise fail(f"beypilot.cmd has {script.count(real)} times {real!r}, expected {times}: correct this check")
        script = script.replace(real, stand_in)
    return script


def launcher(work: Path) -> None:
    """The launcher starts the brain only when none answers, and says "ready"
    only when its own brain does. It runs from a folder with spaces,
    parentheses and &."""
    script = launcher_script()
    cases = 0

    def expect(
        what: str,
        codes: list[int],
        *texts: str,
        ready: bool = False,
        started: bool = False,
        probes: int | None = None,
        default: int = 0,
        without: tuple[str, ...] = (),
        env: dict[str, str] | None = None,
    ) -> None:
        nonlocal cases
        cases += 1
        here = work / f"case {cases}" / "Free fall (x86) & co"
        python = here / "brain" / "python"
        (here / "bin").mkdir(parents=True)
        python.mkdir(parents=True)
        (here / "beypilot.cmd").write_text(script, encoding="ascii", newline="\r\n")
        (here / "bin/beypilot-windows.cmd").write_text(FAKE_CLIENT, encoding="ascii", newline="\r\n")
        (here / "beypilot-brain.cmd").write_text(FAKE_BRAIN, encoding="ascii", newline="\r\n")
        (python / "python.exe").write_bytes(b"MZ")
        for i, code in enumerate(codes, 1):
            (here / f"bin/code{i}.txt").write_text(f"{code}\n", encoding="ascii")
        (here / "bin/default.txt").write_text(f"{default}\n", encoding="ascii")
        for name in without:
            (here / name).unlink()
        done = subprocess.run(
            ["cmd.exe", "/d", "/c", "call", str(here / "beypilot.cmd")],
            stdin=subprocess.DEVNULL,  # timeout and pause return at once
            capture_output=True,
            text=True,
            timeout=120,
            env={**os.environ, **(env or {})},
            check=False,
        )
        out = done.stdout
        said_ready = "Beypilot is ready" in out and "TASK-PROMPT" in out
        token = here / "started.txt"
        count = here / "bin/count.txt"
        wrong = [f"it does not say {text!r}" for text in texts if text not in out]
        if (done.returncode, said_ready, token.exists()) != (0 if ready else 1, ready, started):
            wrong.append(f"exit code {done.returncode}, ready: {said_ready}, brain started: {token.exists()}")
        if started and token.exists() and token.read_text().split() != [TOKEN, "ws://127.0.0.1:8765/v1/session"]:
            wrong.append("the brain got another owner token")
        if probes is not None and (n := int(count.read_text())) != probes:
            wrong.append(f"{n} probes, expected {probes}")
        if wrong:
            raise fail(f"launcher, {what}: {'; '.join(wrong)}\n{out}")
        print(f"  {what}")

    client = "Free fall (x86) & co\\bin\\beypilot-windows.cmd"
    expect("a missing client stops", [], "client is missing", client, without=("bin/beypilot-windows.cmd",))
    expect("a failing client stops", [2], "code 2:", client)
    expect("a client Windows cannot load stops", [-1073741515], "code -1073741515:", client)
    expect("another Beypilot's brain stops", [3], "Beypilot is already running", '"Beypilot brain" window')
    expect("ERRORLEVEL in the environment changes nothing", [2], "code 2:", client, env={"ERRORLEVEL": "0"})
    expect("a missing brain launcher stops", [1], "co\\beypilot-brain.cmd", without=("beypilot-brain.cmd",))
    expect("a missing Python stops", [1], "co\\brain\\python\\python.exe", without=("brain/python/python.exe",))
    expect("a brain started by somebody else is not used", [0], "did not start is already running", "sent it nothing")
    stale = {"BEYPILOT_OWNER_TOKEN": "stale" * 8}
    expect("a stale token is replaced", [1, 0], ready=True, started=True, env=stale)
    expect("a crash on the way is waited out", [1, -1073741819], ready=True, started=True, probes=3)
    expect("a silent brain ends the wait", [], "within a minute", default=1, started=True, probes=61)


def main(argv: list[str]) -> int:
    if argv[1:] not in (["launcher"], ["installer", *argv[2:4]]) or len(argv) not in (2, 4) or sys.platform != "win32":
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    if argv[1] == "launcher":
        with tempfile.TemporaryDirectory() as work:
            launcher(Path(work))
        print("launcher: PASS")
        return 0
    installer, version = Path(argv[2]).resolve(), argv[3]
    if folder().exists() or values(HUB_KEY) is not None:
        raise fail("Beypilot is already installed here; this check needs a clean computer")
    before = user_path()
    print("install")
    if code := install(installer):
        raise fail(f"the installer ended with {code}")
    check_installed(version)
    print("start and end")
    check_running(installer, version)
    print("update")
    if code := install(installer, "/UPDATE"):
        raise fail(f"the update ended with {code}")
    check_installed(version)
    print("uninstall")
    # The uninstaller goes on in a copy of itself and returns at once.
    output(folder() / "uninstall.exe", "/S")
    wait("the folder and the keys are gone", lambda: not folder().exists() and values(HUB_KEY) is None)
    wait("nothing is left behind", lambda: not list(folder().parent.glob("Beypilot*")))
    if (entry := values(UNINSTALL_KEY)) is not None:
        raise fail(f"the uninstaller left its entry in Installed apps: {entry}")
    if shortcut().exists():
        raise fail(f"the uninstaller left the Start menu entry {shortcut()}")
    if (after := user_path()) != before:
        raise fail(f"the user's PATH was {before} before the installation and is {after} now")
    print(f"{installer.name}: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
