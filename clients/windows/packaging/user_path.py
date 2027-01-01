"""Add Beypilot's bin folder to the user's PATH, or take it out. The installer runs this.

    python -I -B user_path.py add|remove <folder>

It changes only its own entry. The others, and the kind of the value (one with
%VARIABLES% stays one), are written back as they were.
"""

import sys


def changed(value: str, action: str, folder: str) -> str:
    """The PATH after `action`."""

    def same(entry: str) -> bool:
        return entry.strip().strip('"').rstrip("\\").casefold() == folder.rstrip("\\").casefold()

    entries = value.split(";")
    if action == "remove":
        return ";".join(entry for entry in entries if not same(entry))
    if any(same(entry) for entry in entries):
        return value
    # Windows ends the user's PATH with a semicolon: then ours has one too, and
    # taking the entry out again leaves the value as it was.
    return f"{value}{folder};" if value.endswith(";") else f"{value};{folder}" if value else folder


def main(argv: list[str]) -> int:
    import winreg

    _, action, folder = argv
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_READ | winreg.KEY_WRITE) as key:
        try:
            value, kind = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            value, kind = "", winreg.REG_EXPAND_SZ
        if kind not in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
            print(f"the user's PATH is not text (type {kind}): left as it is")
            return 1
        new = changed(value, action, folder)
        if new != value:
            winreg.SetValueEx(key, "Path", 0, kind, new)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
