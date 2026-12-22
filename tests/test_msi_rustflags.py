"""The MSI build's remapping flags are temporary, even when Cargo fails, and
survive a folder with a space in its name."""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from test_check_msi import pe

REPO = Path(__file__).resolve().parents[1]
SCRIPT = Path("clients/windows/packaging/build-msi.ps1")
# build-msi.ps1 runs this on the client it built, so the fake checkout needs it.
CHECK_MSI = Path("scripts/ci/check_msi.py")


@pytest.mark.skipif(sys.platform != "win32" and not shutil.which("pwsh"), reason="needs PowerShell")
@pytest.mark.parametrize("original", [None, "-C debuginfo=2"])
@pytest.mark.parametrize("outcome", ["success", "failure", "throw"])
def test_msi_restores_rustflags(tmp_path, original, outcome):
    tmp_path = tmp_path / "check out"  # a space, as in many Windows account folders
    script = tmp_path / SCRIPT
    script.parent.mkdir(parents=True)
    shutil.copyfile(REPO / SCRIPT, script)
    (tmp_path / CHECK_MSI).parent.mkdir(parents=True)
    shutil.copyfile(REPO / CHECK_MSI, tmp_path / CHECK_MSI)
    client = tmp_path / "clients/target/release/beypilot-windows.exe"
    client.parent.mkdir(parents=True)
    client.write_bytes(pe(["KERNEL32.dll"]))  # a client the import check passes
    env = dict(os.environ, CARGO_OUTCOME=outcome)
    for name in ("RUSTFLAGS", "CARGO_ENCODED_RUSTFLAGS"):
        if original is None:
            env.pop(name, None)
        else:
            env[name] = original.replace(" ", "\x1f") if "ENCODED" in name else original

    command = r"""
    $ErrorActionPreference = 'Stop'
    $before = $env:RUSTFLAGS
    $encoded = $env:CARGO_ENCODED_RUSTFLAGS
    function cargo {
        $global:observed = $env:CARGO_ENCODED_RUSTFLAGS
        if ($env:CARGO_OUTCOME -eq 'throw') { throw 'cannot start cargo' }
        $global:LASTEXITCODE = if ($env:CARGO_OUTCOME -eq 'failure') { 1 } else { 0 }
        $exe = Join-Path (Get-Location) 'clients\target\release\beypilot-windows.exe'
        @{ reason = 'compiler-artifact'; target = @{ name = 'beypilot-windows' }; executable = $exe } |
            ConvertTo-Json -Compress
    }
    function Invoke-WebRequest { throw 'stopped before download' }
    $expected = @{ success = 'stopped before download'; failure = 'cargo build failed'; throw = 'cannot start cargo' }
    try {
        & .\clients\windows\packaging\build-msi.ps1 -PythonUrl offline -PythonSha256 ('0' * 64)
    } catch {
        if ($_.Exception.Message -ne $expected[$env:CARGO_OUTCOME]) { throw }
        $flags = $observed.Split([char]0x1F)
        if ($flags.Count -ne 4 -or $flags[0] -cne '-C' -or $flags[1] -cne 'target-feature=+crt-static' -or
            $flags[2] -notlike '--remap-path-prefix=*check out=beypilot' -or
            $flags[3] -notlike '--remap-path-prefix=*=cargo') {
            throw "wrong flags: $($flags -join ' | ')"
        }
        if ($before -cne $env:RUSTFLAGS) { throw 'RUSTFLAGS changed' }
        if ($encoded -cne $env:CARGO_ENCODED_RUSTFLAGS) { throw 'CARGO_ENCODED_RUSTFLAGS changed' }
        exit 0
    }
    exit 1
    """
    subprocess.run(
        [shutil.which("pwsh") or "powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
        cwd=tmp_path,
        env=env,
        timeout=30,
        check=True,
    )


def test_paths_never_go_into_the_space_separated_flags():
    """Runs without PowerShell: a path in RUSTFLAGS breaks at its first space."""
    script = (REPO / SCRIPT).read_text(encoding="utf-8")
    plain = re.findall(r"\$env:RUSTFLAGS = (.+)", script)
    assert plain == ['"-C target-feature=+crt-static"', "$PreviousRustFlags"]
    flags = re.search(r"\$Flags = (.+)", script).group(1)
    assert "--remap-path-prefix=$Root=beypilot" in flags and "--remap-path-prefix=$CargoHome=cargo" in flags
    assert "$env:CARGO_ENCODED_RUSTFLAGS = $Flags -join [string][char]0x1F" in script
