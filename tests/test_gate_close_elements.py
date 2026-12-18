"""Quitting and closing ask by element too, not only by shortcut: a press on
a window's close button or on a menu item like "Quit Mail" asks at risk 0
and with confirmations off, as cmd+q and cmd+w do (README "Safety",
SECURITY.md). Before, only the shortcuts asked, so a page that talked the
model into clicking Quit lost the user's unsaved work without a question."""

import asyncio

import pytest

from brain_host import as_brain_host

from beypilot.commands import parse_line
from beypilot.decide.fake import FakeDecider
from beypilot.safety.gate import SafetyGate, closes_element


class Table:
    """The element table the model was shown this turn (commands.parse_line)."""

    table = 1

    def __init__(self, *els: dict) -> None:
        self.els = {e["id"]: e for e in els}

    def get(self, n: int) -> dict | None:
        return self.els.get(n)


def el(role: str, title: str = "", **extra) -> dict:
    return {"id": 1, "role": role, "title": title, "x": 10, "y": 10, "w": 80, "h": 20, **extra}


def verdict(platform: str, line: str, element: dict, *, confirmations: bool = True, targets=()):
    gate = SafetyGate(FakeDecider({"risk": 0}), platform=platform, confirmations=confirmations)
    cmd = parse_line(line, elements=Table(element), width=1000, height=800)

    async def go():
        return await gate.finalize(cmd, await gate.assess(cmd, targets=list(targets)))

    return asyncio.run(go())


CLOSING = [
    ("macos", el("AXMenuItem", "Quit Mail")),
    ("macos", el("AXMenuItem", "Force Quit…")),
    ("macos", el("AXMenuItem", "Close Window")),
    ("macos", el("AXMenuItem", "Close Tab")),
    ("macos", el("AXMenuItem", "Mail beenden")),
    ("macos", el("AXMenuItem", "Fenster schließen")),
    ("macos", el("AXMenuItem", "Quitter Mail")),
    ("macos", el("AXMenuItem", "Salir de Mail")),
    ("macos", el("AXMenuItem", "Esci da Mail")),
    ("macos", el("AXMenuItem", "Mail’den Çık")),
    ("macos", el("AXButton", "", subrole="AXCloseButton")),
    ("windows", el("menuitem", "Exit")),
    ("linux", el("menuitem", "Quit")),
]


@pytest.mark.parametrize("platform, element", CLOSING)
@pytest.mark.parametrize("confirmations", [True, False])
def test_pressing_a_quit_or_close_element_asks(monkeypatch, platform, element, confirmations):
    as_brain_host(monkeypatch, platform)
    assert closes_element(element)
    v = verdict(platform, "press #1", element, confirmations=confirmations)
    assert v.action == "confirm" and v.reason.startswith("quits or closes:"), (element, v)


@pytest.mark.parametrize("confirmations", [True, False])
def test_a_click_by_position_on_the_close_button_asks(monkeypatch, confirmations):
    as_brain_host(monkeypatch, "macos")
    button = el("AXButton", "", subrole="AXCloseButton")
    v = verdict("macos", "click 15 15", button, confirmations=confirmations, targets=[button])
    assert v.action == "confirm" and v.reason.startswith("quits or closes:"), v


@pytest.mark.parametrize(
    "element",
    [
        el("AXMenuItem", "Exit Full Screen"),
        el("AXMenuItem", "Vollbildmodus beenden"),
        el("AXMenuItem", "Closed Captions"),
        el("AXButton", "Close"),  # a dialog's own Close button: left to the score
        el("AXMenuItem", "Show All Windows"),
    ],
)
def test_items_that_close_nothing_are_left_to_the_score(monkeypatch, element):
    as_brain_host(monkeypatch, "macos")
    assert not closes_element(element)
    assert verdict("macos", "press #1", element).action == "allow"


def test_holding_force_quit_asks(monkeypatch):
    """`hold cmd`, `hold option`, `hold escape`: Escape alone is a safe key,
    but with Cmd and Option down it is Force Quit."""
    as_brain_host(monkeypatch, "macos")
    gate = SafetyGate(FakeDecider({"risk": 0}), platform="macos")
    v = gate.rule_check(parse_line("hold escape"), ["cmd", "option"])
    assert v is not None and v.action == "confirm" and v.reason.startswith("quits or closes:"), v
