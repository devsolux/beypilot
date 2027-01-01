"""Quitting and closing ask by element too, not only by shortcut: a press on
a window's close button or on a menu item like "Quit Mail" asks at risk 0
and with confirmations off, as cmd+q and cmd+w do (README "Safety",
SECURITY.md). Before, only the shortcuts asked, so a page that talked the
model into clicking Quit lost the user's unsaved work without a question.
The same goes for the system's Shut Down, Restart, Log Out and Lock Screen
items, and for "Don't Save", which throws the work away outright."""

import asyncio

import pytest

from brain_host import as_brain_host

from beypilot.commands import parse_line
from beypilot.decide.fake import FakeDecider
from beypilot.elements import parse_table
from beypilot.safety.gate import SafetyGate, closes_element, discards_changes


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
    # The system's menus, in every language the names above cover.
    *(
        ("macos", el("AXMenuItem", name))
        for name in (
            *("Shut Down…", "Restart…", "Log Out Sam Example…", "Lock Screen"),
            *("Ausschalten …", "Neustart …", "Sam Example abmelden …", "Bildschirm sperren"),
            *("Sistemi Kapat…", "Yeniden Başlat…", "Oturumu Kapat…", "Ekranı Kilitle"),
            *("Apagar equipo…", "Reiniciar…", "Cerrar sesión…", "Bloquear pantalla"),
            *("Éteindre…", "Redémarrer…", "Fermer la session…", "Verrouiller l’écran"),
            *("Spegni…", "Riavvia…", "Logout Sam Example…", "Blocca schermo"),
        )
    ),
    *(
        ("windows", el("menuitem", name))
        for name in (
            *("Shut down", "Restart", "Sign out", "Update and restart"),
            *("Herunterfahren", "Neu starten", "Abmelden", "Aktualisieren und neu starten"),
            *("Yeniden başlat", "Çıkış yap", "Apagar", "Actualizar y reiniciar"),
            *("Arrêter", "Se déconnecter", "Arresta il sistema", "Disconnetti"),
        )
    ),
    ("linux", el("menuitem", "Power Off…")),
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


@pytest.mark.parametrize("line", ["press #1", "click 15 15"])
def test_the_close_button_asks_as_the_client_reports_it(monkeypatch, line):
    """Through the table the client sends, not an element made by hand: the
    table dropped the subrole, so the rule above never saw a close button."""
    as_brain_host(monkeypatch, "macos")
    sent = {"n": 1, "role": "AXButton", "subrole": "AXCloseButton", "x": 10, "y": 10, "w": 14, "h": 14}
    button = parse_table({"table": "t1", "frame_seq": 1, "frame": [1000, 800], "elements": [sent]}).get(1)
    v = verdict("macos", line, {"id": 1, **button}, confirmations=False, targets=[button])
    assert v.action == "confirm" and v.reason.startswith("quits or closes:"), v


@pytest.mark.parametrize(
    "element",
    [
        el("AXMenuItem", "Exit Full Screen"),
        el("AXMenuItem", "Vollbildmodus beenden"),
        el("AXMenuItem", "Closed Captions"),
        el("AXButton", "Close"),  # a dialog's own Close button: left to the score
        el("AXMenuItem", "Show All Windows"),
        # An app's own items that only start like the system's.
        el("AXMenuItem", "Restart Kernel"),
        el("AXMenuItem", "Restart Numbering"),
        el("AXMenuItem", "Sign out sheet"),
        el("AXMenuItem", "Show Log"),
        el("AXMenuItem", "Log Output"),
        el("AXMenuItem", "Kernel neu starten"),
        el("AXMenuItem", "Lock"),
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


SAVE_DIALOG = "Do you want to keep this document? Your changes will be lost if you don’t save them."
DISCARDING = [
    *("Don’t Save", "Don't Save", "Do Not Save", "Discard Changes", "Discard", "Close without Saving"),
    *("Nicht sichern", "Nicht speichern", "Änderungen verwerfen", "Ohne Speichern schließen"),
    *("Kaydetme", "Değişiklikleri at", "Kaydetmeden kapat"),
    *("No guardar", "Descartar cambios", "Salir sin guardar"),
    *("Ne pas enregistrer", "Ignorer les modifications", "Quitter sans enregistrer"),
    *("Non salvare", "Ignora modifiche", "Esci senza salvare"),
]


@pytest.mark.parametrize("name", DISCARDING)
@pytest.mark.parametrize("confirmations", [True, False])
def test_throwing_unsaved_changes_away_asks(monkeypatch, name, confirmations):
    """Before, "Don't Save" ran at risk 0: the gate reads names that start
    with "Don't" as backing out of a dialog, and the dialog names no risk."""
    as_brain_host(monkeypatch, "macos")
    for button in (el("AXButton", name), el("AXButton", name, dialog=SAVE_DIALOG)):
        for line in ("press #1", "click 15 15", "press space"):
            v = verdict("macos", line, button, confirmations=confirmations, targets=[button])
            assert v.action == "confirm" and v.reason.startswith("discards unsaved changes:"), (line, button, v)


@pytest.mark.parametrize("confirmations", [True, False])
@pytest.mark.parametrize(
    "line, before",
    [
        # Another rule names the line first: a typed line break presses Return.
        ('type "\\n"', []),
        ("press cmd+return", []),
        # The planned focus is a field with a risky name, and the client
        # reports the button: both are targets (Brain._focused).
        ("press return", [el("AXTextField", "Reply")]),
    ],
)
def test_dont_save_asks_whatever_else_names_the_line(monkeypatch, line, before, confirmations):
    """With confirmations off only a reason that names the lost work asks, so
    no other rule or target may take its place."""
    as_brain_host(monkeypatch, "macos")
    button = el("AXButton", "Don't Save")
    v = verdict("macos", line, button, confirmations=confirmations, targets=[*before, button])
    assert v.action == "confirm" and v.reason.startswith("discards unsaved changes:"), v


@pytest.mark.parametrize(
    "name", ["Save", "Cancel", "Don’t Allow", "Don't show again", "Keep", "Abbrechen", "Sichern", "Kaydet", "Ignora"]
)
def test_buttons_that_keep_the_work_are_left_to_the_score(monkeypatch, name):
    as_brain_host(monkeypatch, "macos")
    button = el("AXButton", name, dialog=SAVE_DIALOG)
    assert not discards_changes(button)
    assert verdict("macos", "press #1", button).action == "allow"
