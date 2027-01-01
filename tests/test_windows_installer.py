"""The Windows installer: clients/windows/packaging (Beypilot.nsi, build.py, check.py, user_path.py).

It is built and proven on Windows by the Release workflow (check.py installs,
starts, updates and removes it there). These tests run anywhere: they call the
build's own functions with small stand-in files, and read the NSIS script and
the launchers.
"""

from __future__ import annotations

import importlib.util
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "clients/windows/packaging"
NSI = (PKG / "Beypilot.nsi").read_text(encoding="utf-8")
START = (PKG / "beypilot.cmd").read_text(encoding="utf-8")


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build = load("windows_build", PKG / "build.py")
check = load("windows_check", PKG / "check.py")
user_path = load("windows_user_path", PKG / "user_path.py")
dmg = load("windows_dmg_brain", ROOT / "scripts/dmg_brain.py")
workflow = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")


def pe(imports: list[str], delay: list[str] = (), *, pe32: bool = False, machine: int = 0x8664) -> bytes:
    """A minimal PE file: one section holding import and delay-import descriptors and their names."""
    va, raw, opt_size = 0x1000, 0x200, 224 if pe32 else 240
    sec = bytearray(0x200)
    names_at = 0x100
    name_rva = {}
    for n in [*imports, *delay]:
        name_rva[n] = va + names_at
        sec[names_at : names_at + len(n) + 1] = n.encode() + b"\0"
        names_at += len(n) + 1
    for i, n in enumerate(imports):
        struct.pack_into("<IIIII", sec, 20 * i, 0, 0, 0, name_rva[n], 0)
    for i, n in enumerate(delay):
        struct.pack_into("<II", sec, 0x80 + 32 * i, 1, name_rva[n])
    head = bytearray(raw)
    head[:2] = b"MZ"
    struct.pack_into("<I", head, 0x3C, 0x40)
    head[0x40:0x44] = b"PE\0\0"
    struct.pack_into("<HH", head, 0x44, machine, 1)
    struct.pack_into("<H", head, 0x44 + 16, opt_size)
    opt = 0x58
    struct.pack_into("<H", head, opt, 0x10B if pe32 else 0x20B)
    dd = opt + (96 if pe32 else 112)
    struct.pack_into("<II", head, dd + 8, va, 20 * (len(imports) + 1))
    if delay:
        struct.pack_into("<II", head, dd + 8 * 13, va + 0x80, 32 * (len(delay) + 1))
    struct.pack_into("<8sIIII", head, opt + opt_size, b".idata", len(sec), va, len(sec), raw)
    return bytes(head + sec)


# ---------------------------------------------------------------- the installer script
def test_it_installs_for_the_current_user_without_administrator_rights():
    assert re.findall(r"(?m)^RequestExecutionLevel (\w+)$", NSI) == ["user"]
    assert '!define FOLDER "$LOCALAPPDATA\\Programs\\Beypilot"' in NSI
    # /D=... on the command line cannot move it.
    assert NSI.count('StrCpy $INSTDIR "${FOLDER}"') == 2, "the installer and the uninstaller"
    code = "\n".join(line for line in NSI.splitlines() if not line.lstrip().startswith(";"))
    assert "HKLM" not in code and "SetShellVarContext all" not in code


def test_a_silent_run_never_waits_for_a_person():
    boxes = re.findall(r"(?m)^\s*MessageBox .*$", NSI)
    assert boxes and all("/SD " in box for box in boxes), boxes
    # Nothing starts Beypilot: no run checkbox on the last page, no Exec.
    assert "MUI_FINISHPAGE_RUN" not in NSI and not re.search(r"(?m)^\s*(Exec|ExecWait|ExecShell)\b", NSI)
    assert not re.search(r"(?m)^\s*Reboot\b", NSI)


def test_every_failure_ends_with_an_exit_code_other_than_zero():
    quits = [m.start() for m in re.finditer(r"(?m)^\s*Quit$", NSI)]
    assert len(quits) == 2
    for at in quits:
        assert re.search(r"SetErrorLevel 1\s*$", NSI[:at]), NSI[at - 80 : at]
    assert not re.search(r"(?m)^\s*Abort\b", NSI)


def test_soluxhub_finds_the_app_only_after_everything_is_in_place():
    assert '!define HUB_KEY "Software\\SoluxHub\\Apps\\${APP_ID}"' in NSI
    assert f'!define APP_ID "{check.APP_ID}"' in NSI
    program = NSI.index('WriteRegStr HKCU "${HUB_KEY}" "Program" "$INSTDIR\\beypilot.cmd"')
    version = NSI.index('WriteRegStr HKCU "${HUB_KEY}" "Version" "${VERSION}"')
    for earlier in ('Rename "$INSTDIR.new" "$INSTDIR"', "user_path.py", "CreateShortcut", '"DisplayVersion"'):
        assert NSI.index(earlier) < program < version, earlier
    assert version == max(m.start() for m in re.finditer("WriteReg", NSI))
    uninstall = NSI[NSI.index('Section "Uninstall"') :]
    assert 'DeleteRegKey HKCU "${HUB_KEY}"' in uninstall and 'DeleteRegKey HKCU "${UNINSTALL_KEY}"' in uninstall
    assert 'Delete "${SHORTCUT}"' in uninstall and 'user_path.py" remove "$INSTDIR\\bin"' in uninstall


def test_the_old_version_stays_until_the_new_one_is_unpacked_and_nothing_runs():
    section = NSI[NSI.index('Section "Beypilot"') : NSI.index("SectionEnd")]
    assert (
        section.index("File /r")
        < section.index("Call MoveAway")
        < section.index('Rename "$INSTDIR.new" "$INSTDIR"')
        < section.rindex('RMDir /r "$INSTDIR.old"')
    )
    # Both programs that can run are asked for.
    for program in ("bin\\beypilot-windows.exe", "brain\\python\\python.exe"):
        assert f'!insertmacro CheckClosed "$INSTDIR\\{program}"' in NSI


def test_a_running_program_is_not_forgotten_on_the_way_to_the_answer():
    """Asking for NSIS's error flag clears it, so the check hands its answer over in a register."""
    check_closed = NSI[NSI.index("!macro CheckClosed") : NSI.index("!macro MoveAway")]
    move = NSI[NSI.index("!macro MoveAway") : NSI.index('!insertmacro MoveAway ""')]
    assert re.search(r"FileOpen \$2 \S+ a\s+\$\{If\} \$\{Errors\}\s+StrCpy \$3 1", check_closed)
    order = ["StrCpy $3 0", "CheckClosed", "${If} $3 = 0", "ClearErrors", 'Rename "$INSTDIR" "$INSTDIR.old"', "Return"]
    at = [move.index(part) for part in order]
    assert at == sorted(at)


def test_the_installer_shows_the_license_and_the_project_icon():
    assert '!insertmacro MUI_PAGE_LICENSE "${STAGE}\\LICENSE.txt"' in NSI
    assert '!define MUI_ICON "${ICON}"' in NSI and '"$INSTDIR\\beypilot.ico" 0' in NSI
    ico = (PKG / "beypilot.ico").read_bytes()
    assert ico[:4] == b"\x00\x00\x01\x00", "beypilot.ico is not an icon file (make icons writes it)"
    assert int.from_bytes(ico[4:6], "little") >= 4, "beypilot.ico needs the small and the large sizes"


# ---------------------------------------------------------------- PATH
BIN = r"D:\Programs\Beypilot\bin"


@pytest.mark.parametrize(
    "value, added",
    [
        ("", BIN),
        (r"C:\a;%USERPROFILE%\b", rf"C:\a;%USERPROFILE%\b;{BIN}"),
        ("C:\\a;", f"C:\\a;{BIN};"),
        (f"C:\\a;{BIN.upper()}\\;C:\\b", f"C:\\a;{BIN.upper()}\\;C:\\b"),  # there already, written another way
        (f'"{BIN}"', f'"{BIN}"'),
    ],
)
def test_the_users_path_gets_one_entry(value, added):
    assert user_path.changed(value, "add", BIN) == added
    assert user_path.changed(added, "add", BIN) == added


@pytest.mark.parametrize("value", ["", "C:\\a", "C:\\a;", r"%USERPROFILE%\a;;C:\b;", ";"])
def test_the_users_path_is_the_same_after_an_uninstall(value):
    """Windows itself ends the user's PATH with a semicolon."""
    assert user_path.changed(user_path.changed(value, "add", BIN), "remove", BIN) == value


def test_only_our_path_entry_is_removed():
    assert user_path.changed(rf"C:\a;{BIN};%X%\b", "remove", BIN) == r"C:\a;%X%\b"
    assert user_path.changed(rf"C:\a;{BIN}2;;C:\b", "remove", BIN) == rf"C:\a;{BIN}2;;C:\b"
    long = ";".join(f"C:\\folder number {i}" for i in range(2000))  # NSIS itself would cut this off
    assert user_path.changed(user_path.changed(long, "add", BIN), "remove", BIN) == long


# ---------------------------------------------------------------- the client
def test_the_client_must_not_need_the_visual_cpp_runtime():
    dynamic = ["KERNEL32.dll", "VCRUNTIME140.dll", "api-ms-win-crt-runtime-l1-1-0.dll", "d3d11.dll"]
    assert build.imports(pe(dynamic)) == dynamic
    assert build.imports(pe(["kernel32.dll"], ["msvcp140.dll"], pe32=True)) == ["kernel32.dll", "msvcp140.dll"]
    needs = [name for name in [*dynamic, "msvcp140.dll", "vcruntime140_1.dll"] if build.VC_RUNTIME.fullmatch(name)]
    # The Universal C runtime (api-ms-win-crt-*, ucrtbase) is part of Windows 10 and later.
    assert needs == ["VCRUNTIME140.dll", "msvcp140.dll", "vcruntime140_1.dll"]
    with pytest.raises(ValueError, match="not a Windows program"):
        build.imports(b"\x7fELF" + b"\0" * 100)


@pytest.mark.parametrize("folder", ["checkout", "check out"])
@pytest.mark.parametrize("arch", ["x64", "arm64"])
def test_each_flag_reaches_cargo_whole(tmp_path, monkeypatch, folder, arch):
    """Paths with a space stay one flag, the build's own environment is not changed,
    and a client that needs the Visual C++ runtime stops the build."""
    root, stage = tmp_path / folder, tmp_path / "stage"
    monkeypatch.setattr(build, "ROOT", root)
    monkeypatch.setenv("CARGO_HOME", str(tmp_path / "cargo home"))
    monkeypatch.setenv("RUSTFLAGS", "-C debuginfo=2")
    monkeypatch.delenv("CARGO_TARGET_DIR", raising=False)
    seen = {}

    def run(command, what, env):
        seen.update(command=[str(c) for c in command], env=env)
        out = root / "clients/target" / build.TARGETS[arch].triple / "release"
        out.mkdir(parents=True, exist_ok=True)
        (out / "beypilot-windows.exe").write_bytes(pe(seen.get("needs", ["KERNEL32.dll"])))

    monkeypatch.setattr(build, "run", run)
    build.client(build.TARGETS[arch], stage)
    assert seen["env"]["CARGO_ENCODED_RUSTFLAGS"].split("\x1f") == [
        "-C",
        "target-feature=+crt-static",
        f"--remap-path-prefix={root}=beypilot",
        f"--remap-path-prefix={tmp_path / 'cargo home'}=cargo",
    ]
    assert "RUSTFLAGS" not in seen["env"] and "--locked" in seen["command"]
    assert (stage / "bin/beypilot-windows.exe").is_file()
    seen["needs"] = ["VCRUNTIME140.dll"]
    with pytest.raises(SystemExit, match=r"needs VCRUNTIME140\.dll"):
        build.client(build.TARGETS[arch], tmp_path / "other")


def test_every_program_is_built_for_the_installers_processor(tmp_path):
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin/a.exe").write_bytes(pe([], machine=0xAA64))
    (tmp_path / "b.pyd").write_bytes(pe([], machine=0x8664))
    assert build.machine_problems(tmp_path, build.TARGETS["arm64"]) == ["b.pyd is built for 0x8664, expected 0xaa64"]
    assert build.machine_problems(tmp_path, build.TARGETS["x64"]) == ["bin/a.exe is built for 0xaa64, expected 0x8664"]


# ---------------------------------------------------------------- the bundled Python
def test_the_bundled_python_is_pinned_and_checked(tmp_path, monkeypatch):
    """Public #810: Smart App Control lets only signed or reputable code run, so
    the brain runs on the embeddable Python that the PSF signs."""
    for target in build.TARGETS.values():
        url, sha256 = target.python
        assert url.startswith(
            f"https://www.python.org/ftp/python/{build.PYTHON_VERSION}/python-{build.PYTHON_VERSION}-"
        )
        assert re.fullmatch(r"[0-9a-f]{64}", sha256)
    assert build.PYTHON_VERSION.rsplit(".", 1)[0] == dmg.WINDOWS_PY_MINOR
    # The host Python compiles the byte-code, so it is the very same version.
    assert f'PYTHON_VERSION: "{build.PYTHON_VERSION}"' in workflow
    monkeypatch.setattr(build, "CACHE", tmp_path)
    (tmp_path / "x.zip").write_bytes(b"something else")
    with pytest.raises(SystemExit, match="expected " + "0" * 64):
        build.fetch("https://example.com/x.zip", "0" * 64)
    assert not (tmp_path / "x.zip").exists()


def test_every_python_file_needs_its_exact_signer():
    psf, ms = next(iter(build.PSF_SIGNERS)), next(iter(build.MS_SIGNERS))

    def one(name, signer, thumbprint, status="Valid"):
        return {"path": f"C:\\x\\{name}", "status": status, "signer": signer, "thumbprint": thumbprint}

    good = [one("python.exe", build.PSF, psf), one("vcruntime140.dll", build.MS_SIGNERS[ms], ms)]
    assert build.signer_problems(good) == []
    bad = [
        one("python.exe", build.PSF, psf, "HashMismatch"),
        one("a.pyd", build.PSF + " Ltd", psf),  # the name must match exactly
        one("b.pyd", build.PSF, "0" * 40),  # and so must the certificate
        one("c.dll", "", "", "NotSigned"),
        one("vcruntime140.dll", build.PSF, psf),
        one("python3.dll", build.MS_SIGNERS[ms], ms),
    ]
    assert len(build.signer_problems([*good, *bad])) == len(bad), "every wrong file is named, not only the first"
    assert all(re.fullmatch(r"[0-9A-F]{40}", t) for t in [*build.PSF_SIGNERS, *build.MS_SIGNERS])


def test_a_signature_without_a_timestamp_is_refused(tmp_path, monkeypatch, capsys):
    for name in ("a.exe", "b.dll", "notes.txt"):
        (tmp_path / name).write_bytes(b"MZ")
    answers = {"a.exe": ("Valid", True), "b.dll": ("Valid", True)}
    monkeypatch.setattr(
        build,
        "signatures",
        lambda files: [{"path": str(f), "status": answers[f.name][0], "timestamp": answers[f.name][1]} for f in files],
    )
    build.signed([tmp_path])
    assert "2 programs: every signature is valid" in capsys.readouterr().out
    for wrong in (("Valid", False), ("NotSigned", False), ("HashMismatch", True)):
        answers["b.dll"] = wrong
        with pytest.raises(SystemExit, match="1 of 2 programs"):
            build.signed([tmp_path])
        assert "b.dll" in capsys.readouterr().out


# ---------------------------------------------------------------- the brain
def make_site(site: Path) -> None:
    for name in ("setuptools", "_distutils_hack", "adodbapi", "isapi", "pythonwin", "win32com", "win32comext", "bin"):
        (site / name).mkdir(parents=True)
    for name in ("Demos", "test", "scripts", "include", "libs"):
        (site / "win32" / name).mkdir(parents=True)
    (site / "pywin32_system32").mkdir()
    (site / "setuptools-1.dist-info").mkdir()
    (site / "beypilot").mkdir()
    (site / "beypilot-1.dist-info").mkdir()
    for name in (
        "distutils-precedence.pth",
        "pythoncom.py",
        "PyWin32.chm",
        "pywin32_system32/pythoncom313.dll",
        "pywin32_system32/pywintypes313.dll",
        "beypilot-1.dist-info/direct_url.json",
        "beypilot/cli.py",
        "win32/win32gui.pyd",
        *(f"win32/{name}" for name in build.WIN32_KEEP),
    ):
        (site / name).write_bytes(b"x")


def test_only_what_the_brain_runs_is_shipped(tmp_path):
    make_site(tmp_path)
    build.prune(tmp_path)
    left = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file())
    assert left == ["beypilot/cli.py", "pywin32_system32/pywintypes313.dll"] + sorted(
        f"win32/{name}" for name in build.WIN32_KEEP
    )
    # A new layout of a package stops the build instead of shipping more.
    with pytest.raises(SystemExit, match="nothing matches setuptools"):
        build.prune(tmp_path)


def test_mcp_needs_no_more_of_pywin32_than_is_kept():
    import mcp

    utilities = Path(mcp.__file__).parent / "os" / "win32" / "utilities.py"
    imported = set(re.findall(r"^\s*import (\w+)", utilities.read_text(encoding="utf-8"), re.M))
    pywin32 = {m for m in imported if m.startswith(("win32", "pywin", "pythoncom"))}
    assert pywin32 == {"pywintypes", "win32api", "win32con", "win32job"}
    assert all(name in check.IMPORTS for name in pywin32), "the installed brain imports them on Windows"


def test_dependencies_come_only_from_the_windows_hash_lock(tmp_path, monkeypatch):
    commands = []
    monkeypatch.setattr(build, "ROOT", tmp_path)
    monkeypatch.setattr(build, "PYTHON_VERSION", f"{sys.version_info[0]}.{sys.version_info[1]}.0")
    monkeypatch.setenv("PIP_INDEX_URL", "https://example.com/other")
    monkeypatch.delenv("BEYPILOT_PIP_CACHE", raising=False)
    (tmp_path / "src/beypilot").mkdir(parents=True)
    for name in ("pyproject.toml", "README.md", "LICENSE"):
        (tmp_path / name).write_text("x", encoding="utf-8")
    site, work = tmp_path / "site", tmp_path / "work"

    def run(command, what, env=None):
        commands.append(([str(c) for c in command], env))
        python = work / "build-venv/bin/python"
        python.parent.mkdir(parents=True, exist_ok=True)
        python.touch()
        (site / "bin").mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(build, "run", run)
    build.brain(build.TARGETS["arm64"], site, work)
    assert "check-lock" in commands[0][0], "the lock is checked before pip reads it"
    pips = [(c, env) for c, env in commands if "install" in c]
    assert len(pips) == 3
    for command, env in pips:
        assert "--no-deps" in command and "--no-cache-dir" in command
        assert "PIP_INDEX_URL" not in env and env["PIP_CONFIG_FILE"]
    for command, _ in pips[:2]:
        assert "--require-hashes" in command and command[command.index("--only-binary") + 1] == ":all:"
        assert command[command.index("--index-url") + 1] == "https://pypi.org/simple"
        assert command[command.index("-r") + 1].endswith("brain-lock-windows.txt")
    assert pips[1][0][pips[1][0].index("--platform") + 1] == "win_arm64"
    assert "--no-index" in pips[2][0] and "--no-build-isolation" in pips[2][0]
    order = [next(i for i, (c, _) in enumerate(commands) if c is p) for p, _ in pips[1:]]
    report = next(i for i, (c, _) in enumerate(commands) if "check-report" in c)
    assert order[0] < report < order[1], "pip's report is checked before the brain is built on what it installed"


def test_no_path_of_the_build_computer_ships(tmp_path, monkeypatch):
    monkeypatch.setattr(build, "ROOT", Path("/work/check out"))
    monkeypatch.setenv("CARGO_HOME", "/work/cargo")
    site = tmp_path / "brain/python/Lib/site-packages"
    for folder in (tmp_path / "bin", site / "beypilot", site / "beypilot-1.dist-info", site / "wheel"):
        folder.mkdir(parents=True)
    (tmp_path / "bin/clean.exe").write_bytes(b"MZ")
    (site / "wheel/x.pyd").write_bytes(b"/work/cargo/registry")  # its maker's computer, not this one
    assert build.leaks(tmp_path) == []
    (site / "wheel/y.pyc").write_bytes(b"..../work/check out/src")
    (tmp_path / "bin/leak.exe").write_bytes(b"/work/cargo/registry")
    assert build.leaks(tmp_path) == ["bin/leak.exe", "brain/python/Lib/site-packages/wheel/y.pyc"]


def test_the_windows_lock_matches_the_pins_with_pywin32_and_without_mac_packages():
    pins = dmg.check_target_lock("windows")  # raises on any difference
    lock = dmg.parse_lock(dmg.WINDOWS_LOCK.read_text(encoding="utf-8"))
    assert set(lock) == set(pins) and lock["pywin32"][0] == "312" and "setuptools" in lock
    assert not any(n.startswith("pyobjc") for n in lock) and "onnxruntime" not in lock
    assert "pywin32" not in dmg.parse_lock(dmg.LOCK.read_text(encoding="utf-8"))  # it applies on win32 only
    dmg.check_target_lock("macos")


def test_markers_are_evaluated_strictly():
    assert dmg._for_platform("pywin32==312; sys_platform == 'win32'", "win32", "3.13")
    assert not dmg._for_platform("pywin32==312; sys_platform == 'win32'", "darwin", "3.13")
    both = "onnx-asr==0.10.0; python_version >= '3.12' and python_version < '3.14'"
    assert dmg._for_platform(both, "win32", "3.13") and not dmg._for_platform(both, "win32", "3.14")
    with pytest.raises(SystemExit, match="unsupported marker"):
        dmg._for_platform("x==1; platform_machine == 'arm64'", "darwin", "3.13")


def test_the_lock_tool_reads_and_writes_utf8():
    # The Windows build runs check-lock and check-report, where the default
    # encoding is the ANSI code page.
    tool = (ROOT / "scripts/dmg_brain.py").read_text(encoding="utf-8")
    calls = re.findall(r"\.(?:read|write)_text\((.*)", tool)
    assert len(calls) >= 8
    for call in calls:
        assert 'encoding="utf-8"' in call, call


# ---------------------------------------------------------------- the launchers
def test_the_launchers_ship_with_crlf_and_the_license(tmp_path):
    for folder in ("bin", "brain"):
        (tmp_path / folder).mkdir()
    build.texts(tmp_path)
    for name in (*build.LAUNCHERS, "LICENSE.txt"):
        data = (tmp_path / name).read_bytes()
        assert data.isascii() and data.count(b"\n") == data.count(b"\r\n") > 0, name  # cmd can miss a label with LF
    assert (tmp_path / "brain/user_path.py").is_file()


def test_beypilot_brain_cmd_works_by_name_from_path():
    """Public #1105: only bin\\ is on PATH, and the brain launcher sits one folder up."""
    shim = (PKG / "bin" / "beypilot-brain.cmd").read_text(encoding="utf-8")
    code = [ln.strip() for ln in shim.splitlines() if ln.strip() and not ln.strip().lower().startswith("rem")]
    assert code == ["@echo off", '"%~dp0..\\beypilot-brain.cmd" %*']
    brain = (PKG / "beypilot-brain.cmd").read_text(encoding="utf-8")
    assert '"%~dp0brain\\python\\python.exe" -I -B -m beypilot.cli serve %*' in brain


def test_the_launcher_starts_the_brain_once_and_runs_tasks_in_dry_run():
    lines = [ln.strip() for ln in START.splitlines() if not ln.strip().lower().startswith(("rem", "echo"))]
    body = "\n".join(lines)
    # Start the brain only when no brain answers the connection check. The check
    # runs on fake backends: no input hooks, no screen frame, and no sharing
    # notice the user would never see (output goes to nul).
    assert '"%CLIENT%" --fake >nul 2>&1\nset "CODE=%errorlevel%"\nif "%CODE%"=="0" goto not_ours' in body
    assert 'if not "%CODE%"=="1" goto client_failed' in body
    assert '"%CLIENT%" --fake >nul 2>&1 && goto ready' in body
    probes = re.findall(r'"%CLIENT%"[^\n]*>nul', body)
    assert len(probes) == 2 and all("--fake" in p for p in probes), probes
    # Says plainly, before anything, that the Windows preview does not act yet.
    notice = START.index("It does not click or type yet.")
    assert notice < START.index('"%CLIENT%"') and "plans each task and shows what it would do" in START
    assert 'start "Beypilot brain" /min "%HERE%beypilot-brain.cmd" --only-named-hosted' in body
    # A typed task stays text: delayed expansion, quotes dropped, one argument.
    assert "setlocal EnableDelayedExpansion" in body and 'set "TASK=!TASK:"=!"' in body
    assert '"!CLIENT!" --text "!TASK!"' in body
    assert "--mode" not in body, "the Start menu entry runs in the client's default mode, dry-run"


def test_the_windows_check_can_put_its_stand_ins_into_the_launcher():
    script = check.launcher_script()
    assert 'start "' not in script and "beypilot-windows.exe" not in script


@pytest.mark.skipif(sys.platform != "win32", reason="runs the launcher in cmd.exe")
def test_the_launcher_stops_when_the_client_fails_and_never_says_ready(tmp_path):
    check.launcher(tmp_path)


def test_the_installer_check_never_touches_an_installed_copy(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(check, "install", lambda *_: pytest.fail("it started the installer"))
    (tmp_path / "Programs/Beypilot").mkdir(parents=True)
    with pytest.raises(SystemExit, match="already installed"):
        check.main(["check.py", "installer", "Beypilot-1.0.0-windows-x64.exe", "1.0.0"])


def test_the_installer_check_refuses_other_systems_and_wrong_arguments():
    for args in ([], ["installer"], ["installer", "x.exe"], ["launcher", "x", "1.0.0"], ["other"]):
        done = subprocess.run([sys.executable, "-I", PKG / "check.py", *args], capture_output=True, text=True)
        assert done.returncode == 2 and "check.py installer" in done.stderr, args
