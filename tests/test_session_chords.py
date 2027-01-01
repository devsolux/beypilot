"""macOS lock, log out, Force Quit and power chords: loginwindow handles them
even when the keys are posted to one process, so Private Drive and Background
refuse them with the rest of their turn, like the other system shortcuts."""

import asyncio

import pytest
from brain_host import as_brain_host
from test_brain import make

from beypilot.brain.loop import global_shortcut, private_drive_shortcut
from beypilot.commands import parse_line


def press(keys):
    return parse_line(f"press {keys}", width=100, height=100)


SESSION_CHORDS = [
    "ctrl+cmd+q",
    "cmd+control+q",
    "cmd+shift+q",
    "cmd+option+shift+q",
    "cmd+option+escape",
    "cmd+opt+esc",
    "cmd+option+shift+escape",
    "rightcmd+ctrl+q",
    "fn+ctrl+cmd+q",
    # The Dock, VoiceOver and the keyboard focus keys.
    "cmd+option+d",
    "cmd+f5",
    "option+cmd+f5",
    "ctrl+f2",
    "fn+ctrl+f2",
    "ctrl+f3",
    "ctrl+f8",
]


@pytest.mark.parametrize("keys", SESSION_CHORDS)
def test_session_chords_are_system_shortcuts_on_macos(keys):
    assert global_shortcut(press(keys), "macos"), keys
    assert private_drive_shortcut(press(keys), "macos"), keys


@pytest.mark.parametrize(
    "keys", ["cmd+q", "ctrl+q", "cmd+option+q", "cmd+escape", "option+escape", "cmd+shift+t", "f5", "cmd+d", "fn+f2"]
)
def test_ordinary_quit_and_escape_chords_still_run(keys):
    assert not global_shortcut(press(keys), "macos"), keys
    assert not private_drive_shortcut(press(keys), "macos"), keys


def test_session_chords_are_macos_only():
    for keys in ("ctrl+cmd+q", "cmd+shift+q"):
        assert not global_shortcut(press(keys), "linux"), keys


@pytest.mark.parametrize(
    "platform, lines",
    [
        ("macos", ["hold ctrl", "hold cmd", "press q"]),
        ("macos", ["hold rightcmd", "press space"]),
        ("macos", ["hold cmd", "hold space"]),
        ("macos", ["hold cmd", "hold a", "press space"]),  # another key down changes nothing
        ("macos", ["hold cmd", 'type "a b"']),  # typed under a held Cmd, the space is Cmd+Space
        ("windows", ["hold alt", "press tab"]),
    ],
    ids=lambda v: v if isinstance(v, str) else " / ".join(v),
)
@pytest.mark.parametrize("mode", ["private_drive", "background"])
def test_a_system_chord_split_over_hold_lines_is_refused(monkeypatch, mode, platform, lines):
    """`hold alt`, `press tab` is Alt+Tab, as `press alt+tab` is."""
    as_brain_host(monkeypatch, platform)
    *held, chord = lines
    brain, provider, backend, _ = make(
        ["\n".join([*lines, 'press x\nrelease all\ndone "ok"\n']), 'done "ok"\n'],
        platform=platform,
        app_client=True,
        app_response_timeout_s=0.05,
        early_done_threshold=None,
        **{mode: True},
    )
    brain.cfg.dry_run = False
    asyncio.run(brain.run("switch apps"))
    down = [e.key for e in backend.posted if e.kind in ("key_down", "unicode")]
    assert len(down) == len(held), down  # the held keys went down, nothing after them
    assert brain.executor.held.keys == []
    assert f"{chord} refused" in provider.calls[1]["messages"][1].content


@pytest.mark.parametrize("mode", ["private_drive", "background"])
def test_a_lock_chord_is_refused_with_the_rest_of_its_turn(monkeypatch, mode):
    as_brain_host(monkeypatch, "macos")
    brain, provider, backend, _ = make(
        ['press ctrl+cmd+q\ntype "x"\ndone "locked"\n', 'done "ok"\n'],
        platform="macos",
        app_client=True,
        app_response_timeout_s=0.05,
        early_done_threshold=None,
        **{mode: True},
    )
    brain.cfg.dry_run = False
    result = asyncio.run(brain.run("lock the screen"))
    assert backend.posted == []
    assert result.turns == 2
    ctx2 = provider.calls[1]["messages"][1].content
    assert "ctrl+cmd+q refused" in ctx2
    assert "(skipped: an earlier line was refused)" in ctx2


def test_private_drive_feedback_off_macos_does_not_claim_keys_go_to_the_app(monkeypatch):
    as_brain_host(monkeypatch, "windows")
    brain, provider, _, _ = make(
        ['press win+r\ndone "ran"\n', 'done "ok"\n'],
        private_drive=True,
        platform="windows",
        app_client=True,
        app_response_timeout_s=0.05,
        early_done_threshold=None,
    )
    brain.cfg.dry_run = False
    asyncio.run(brain.run("open the run box"))
    ctx2 = provider.calls[1]["messages"][1].content
    assert "refused: in Private mode system shortcuts and screenshots are not sent" in ctx2
    assert "keys go only to the shared app" not in ctx2
