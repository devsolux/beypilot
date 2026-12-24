"""How this release is signed, decided once, before anything is built. Stdlib only.

    python3 scripts/release/plan.py

The workflow's prepare job gives HAS_<NAME>=1 or 0 for every secret and
variable: this script learns whether it is set, never its value. It writes the
plan into the job summary and into GITHUB_OUTPUT:

    macos=notarized | developer-id | adhoc
    notary=apple-id | api-key | none
    windows=azure | none

A set of Apple secrets that is only partly there stops the release and names
what is missing. Azure values that are only partly there count as not set.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

APPLE_ID = ("APPLE_ID", "APPLE_PASSWORD", "APPLE_TEAM_ID")
API_KEY = ("APPLE_API_KEY", "APPLE_API_ISSUER", "APPLE_API_PRIVATE_KEY")
CERTIFICATE = ("APPLE_CERTIFICATE", "APPLE_CERTIFICATE_PASSWORD")
AZURE = (
    "AZURE_TENANT_ID",
    "AZURE_CLIENT_ID",
    "AZURE_CLIENT_SECRET",
    "AZURE_SIGNING_ENDPOINT",
    "AZURE_SIGNING_ACCOUNT",
    "AZURE_SIGNING_PROFILE",
)
NAMES = APPLE_ID + API_KEY + CERTIFICATE + AZURE

MACOS_TEXT = {
    "notarized": "signed with Developer ID, notarized by Apple, ticket stapled",
    "developer-id": "signed with Developer ID, not notarized",
    "adhoc": "ad-hoc signature",
}
WINDOWS_TEXT = {
    "azure": "Authenticode with Azure Artifact Signing and a timestamp",
    "none": "no Authenticode signature",
}


@dataclass
class Plan:
    macos: str = "adhoc"
    notary: str = "none"
    windows: str = "none"
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    notices: list[str] = field(default_factory=list)


def decide(has: dict[str, bool]) -> Plan:
    plan = Plan()

    def missing(names: tuple[str, ...]) -> list[str]:
        return [name for name in names if not has[name]]

    for what, names in (("Apple ID", APPLE_ID), ("App Store Connect key", API_KEY), ("certificate", CERTIFICATE)):
        gone = missing(names)
        if gone and len(gone) < len(names):
            plan.errors.append(f"The {what} secrets are only partly set. Missing: {', '.join(gone)}. Set all or none.")

    if not missing(CERTIFICATE):
        if not missing(APPLE_ID):
            plan.macos, plan.notary = "notarized", "apple-id"
        elif not missing(API_KEY):
            plan.macos, plan.notary = "notarized", "api-key"
        else:
            plan.macos = "developer-id"
            plan.warnings.append(
                "The Mac app is signed with Developer ID but not notarized: neither the Apple ID secrets "
                f"({', '.join(APPLE_ID)}) nor the key ({', '.join(API_KEY)}) are set"
            )
    else:
        plan.warnings.append(
            "The Mac app gets an ad-hoc signature: APPLE_CERTIFICATE is not set. Its Sigstore bundle proves its origin"
        )
        if not missing(APPLE_ID) or not missing(API_KEY):
            plan.warnings.append(
                "The Apple login goes unused: Apple notarizes only apps signed with a Developer ID certificate"
            )

    if gone := missing(AZURE):
        plan.notices.append(
            f"The Windows installers get no Authenticode signature. Missing: {', '.join(gone)}. "
            "Their Sigstore bundles prove their origin"
        )
    else:
        plan.windows = "azure"
    return plan


def main() -> int:
    unknown = [name for name in NAMES if os.environ.get(f"HAS_{name}") not in ("0", "1")]
    if unknown:
        print(f"::error::plan.py needs HAS_<name> as 0 or 1 for: {', '.join(unknown)}")
        return 2
    plan = decide({name: os.environ[f"HAS_{name}"] == "1" for name in NAMES})
    for level, lines in (("error", plan.errors), ("warning", plan.warnings), ("notice", plan.notices)):
        for line in lines:
            print(f"::{level}::{line}")
    if plan.errors:
        return 1
    outputs = f"macos={plan.macos}\nnotary={plan.notary}\nwindows={plan.windows}\n"
    print(outputs, end="")
    if output := os.environ.get("GITHUB_OUTPUT"):
        with Path(output).open("a", encoding="utf-8") as out:
            out.write(outputs)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary).open("a", encoding="utf-8") as out:
            out.write(
                "### Signing plan\n\n| Platform | Signature |\n| --- | --- |\n"
                f"| macOS | {MACOS_TEXT[plan.macos]} |\n"
                f"| Windows | {WINDOWS_TEXT[plan.windows]} |\n"
                "| Every file | Sigstore bundle, without a key |\n\n"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
