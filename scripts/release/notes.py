"""Write the release notes: the changes, the signatures, how to check and how to update. Stdlib only.

    python3 scripts/release/notes.py <out.md>

The workflow's prepare job gives MACOS_PLAN and WINDOWS_PLAN (scripts/release/plan.py)
and GITHUB_REPOSITORY. The changes are the version's section of CHANGELOG.md.
In a dry run without that section the notes say so; a tag never gets that far
(scripts/release/ready.py).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import files  # noqa: E402
import plan  # noqa: E402
import ready  # noqa: E402

MAC_FIRST_START = """\
**Mac, first start of a downloaded copy.** Apple has not notarized this version, so macOS blocks it once. Open \
Beypilot, click Done, then open System Settings > Privacy & Security and click Open Anyway."""

WINDOWS_FIRST_START = """\
**Windows, first start of a downloaded installer.** The installer has no Authenticode signature, so SmartScreen may \
show "Windows protected your PC". Click More info, then Run anyway. Where Smart App Control is on, Windows refuses \
the installer without that choice."""


def notes(version: str, repository: str, macos: str, windows: str, changes: str) -> str:
    app = files.APP
    example = f"{app}-{version}-linux-x86_64.AppImage"
    parts = [
        changes,
        "## Install and update",
        "Download the file for your computer. For an update, download the new version and replace the old one: Beypilot "
        "does not look for updates itself. SoluxHub, the DevSolux launcher, also installs and updates Beypilot on every "
        "system, but it is not publicly available yet.",
        "| System | File |\n| --- | --- |\n"
        f"| Mac with Apple silicon, macOS 14 or newer | `{app}-{version}-macos-aarch64.dmg` |\n"
        f"| Windows, Intel or AMD | `{app}-{version}-windows-x64.exe` |\n"
        f"| Windows on Arm | `{app}-{version}-windows-arm64.exe` |\n"
        f"| Linux, Intel or AMD, glibc 2.39 or newer | `{app}-{version}-linux-x86_64.AppImage` |\n"
        f"| Linux on Arm, glibc 2.39 or newer | `{app}-{version}-linux-aarch64.AppImage` |",
    ]
    if macos != "notarized":
        parts.append(MAC_FIRST_START)
    if windows != "azure":
        parts.append(WINDOWS_FIRST_START)
    parts += [
        "## Signatures",
        f"- Mac: {plan.MACOS_TEXT[macos]}.\n"
        f"- Windows: {plan.WINDOWS_TEXT[windows]}.\n"
        "- Linux: the Sigstore bundle.\n"
        "- Every file has a [Sigstore](https://www.sigstore.dev) bundle, `<file>.sigstore.json`. It proves that this "
        "repository's release workflow built the file for exactly this tag.",
        "Check a download with [cosign](https://docs.sigstore.dev/cosign/system_config/installation/) 3, here for "
        f"`{example}`:",
        "```sh\n"
        f"cosign verify-blob --bundle {example}.sigstore.json \\\n"
        f"  --certificate-identity https://github.com/{repository}/.github/workflows/release.yml@refs/tags/v{version} \\\n"
        "  --certificate-oidc-issuer https://token.actions.githubusercontent.com \\\n"
        f"  {example}\n"
        "```",
        "`SHA256SUMS` lists the SHA-256 of every file: `sha256sum --check --ignore-missing SHA256SUMS`, on a Mac "
        "`shasum -a 256 --check --ignore-missing SHA256SUMS`.",
    ]
    return "\n\n".join(parts) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    version = ready.versions.read()
    text = (ready.ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    changes = ready.changelog_section(text, version) or f"CHANGELOG.md has no section for {version} yet (dry run)."
    env = os.environ
    Path(argv[1]).write_text(
        notes(version, env["GITHUB_REPOSITORY"], env["MACOS_PLAN"], env["WINDOWS_PLAN"], changes), encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
