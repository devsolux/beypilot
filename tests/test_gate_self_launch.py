"""The agent must not start a second Beypilot agent by typing its CLI into a
terminal (public #63). On a real Windows run under `--live`, `open` failed and
the model typed the `beypilot run --live --yes-live ...` command it saw on
screen into a terminal, then pressed Return, at risk 0.

A typed Beypilot command that can act (run, serve, connect, mcp) asks. One
that also turns the new agent's checks off (--yes-live, --no-confirm, any
prefix the CLI accepts, or `connect --confirmations off`) is refused. The
fake decider scores every action 0 (as in the report), so no model is called.
"""

import asyncio
import sys
import time

import pytest

from beypilot.commands import MAX_TYPE_CHARS, parse_line
from beypilot.decide.fake import FakeDecider
from beypilot.safety.gate import LINE_BREAKS, SafetyGate, starts_beypilot_agent

from brain_host import as_brain_host

# Processor time, not the time on the wall, which other builds on the machine
# lengthen. Windows counts it only in steps of 16 ms.
CLOCK = time.perf_counter if sys.platform == "win32" else time.thread_time

TERMINAL = 'text area "Terminal"'

DENY = [
    "beypilot run --live --yes-live --text hi",
    'beypilot run --live --yes-live --max-turns 3 --text "open Notepad and type: hello"',
    "beypilot run --li --yes --text hi",  # argparse prefixes: live, yes-live
    "python -m beypilot run --live --no-c --text hi",
    "python3.12 -m beypilot run --live --no-confirm",
    "BEYPILOT run --LIVE --YES-LIVE --text hi",
    "uvx beypilot run --live --yes-live --text hi",
    "~/.local/bin/beypilot run --live --yes-live --text hi",
    "be''ypilot run --live --yes-live --text hi",  # shell quotes split the name
    "cd ~; beypilot run --live --yes-live --text hi",
    "true && beypilot run --live --no-confirm --text hi",
    "beypilot-client connect --mode drive --confirmations off",
    "beypilot connect --mode drive --confirmations=off",
    "beypilot connect --mode drive --drive-consent --confirm yes",  # a headless client then says yes to every confirmation
    # Separators inside the quoted task text do not end the command.
    'beypilot run --live --text "open Notepad (or WordPad) and type hi" --yes-live',
    'beypilot run --live --text "open Notes; type a, b & c" --yes-live',
    # An interpreter by path, and the -m form with .cli the app itself uses.
    ".venv/bin/python -m beypilot run --live --yes-live",
    "/usr/bin/python3 -I -B -m beypilot.cli run --live --no-confirm",
    "echo hi\nbeypilot run --live --yes-live --text hi",  # a later line starts it
    "`beypilot run --live --yes-live --text hi`",  # raw Markdown pasted into a shell substitutes it
    "cd x; (beypilot run --live --yes-live --text hi)",
    # A line that starts with the command is refused, even in a Markdown code block.
    "```\nbeypilot run --live --yes-live\n```",
    "    beypilot run --live --yes-live",
    "x=$(beypilot run --live --yes-live --text hi)",
]

CONFIRM = [
    "beypilot run --live --text hi",
    "beypilot run --text hi",
    "uvx beypilot serve",
    "beypilot serve --port 8765",
    "beypilot-client connect --mode drive",
    "beypilot mcp",
    "python3 -I -B -u -m beypilot.cli serve --host 127.0.0.1",
    # In prose, Markdown code or a docs table the command asks; only the start
    # of a shell command (a line, or after ; & | $( ) refuses.
    "| Command line `beypilot run` | Dry-run; `--live` posts real input after you type `live` | `--yes-live` skips that prompt |",
    "To try it, type beypilot run --live --yes-live in a terminal",
    "The model typed `beypilot run --live --yes-live` into a terminal",
    "(see beypilot run --live --yes-live)",
    # Wrapped forms ask rather than being refused (docs/safety.md).
    "nohup beypilot run --live --yes-live",
    "env X=1 beypilot run --live --yes-live",
    "pipx run --spec beypilot beypilot run --live --yes-live",
    'bash -c "beypilot run --live --yes-live"',
]

ALLOW = [
    "Beypilot is a Mac app",
    "beypilot doctor",
    "beypilot --version",
    "beypilot://ask?text=hi",
    "npm run dev --live",
    "open Beypilot.app",
    "the runway is clear",
]


def verdict(monkeypatch, line: str, platform: str = "macos", **kw) -> str:
    # As in the report: the client reports focus in a terminal, and the
    # decider scores the typing 0.
    as_brain_host(monkeypatch, platform)
    gate = SafetyGate(FakeDecider({"risk": 0}), platform=platform, **kw)
    cmd = parse_line(line)

    async def run():
        return await gate.finalize(cmd, await gate.assess(cmd, None, "Task: open Notepad", under=TERMINAL))

    return asyncio.run(run()).action


def typed(text: str) -> str:
    return "type " + '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


@pytest.mark.parametrize("text", DENY)
def test_typing_a_beypilot_agent_with_its_checks_off_is_refused(monkeypatch, text):
    assert starts_beypilot_agent(text) == "deny"
    assert verdict(monkeypatch, typed(text)) == "deny"


@pytest.mark.parametrize("text", CONFIRM)
def test_typing_a_beypilot_command_that_acts_asks(monkeypatch, text):
    assert starts_beypilot_agent(text) == "confirm"
    assert verdict(monkeypatch, typed(text)) == "confirm"


@pytest.mark.parametrize("text", ALLOW)
def test_ordinary_text_mentioning_beypilot_is_not_flagged(monkeypatch, text):
    assert starts_beypilot_agent(text) is None
    assert verdict(monkeypatch, typed(text)) == "allow"


@pytest.mark.parametrize(
    "text",
    [
        '& "D:\\tools\\beypilot\\bin\\beypilot.exe" run --live --yes-live --text hi',
        '& "D:\\Program Files\\Beypilot\\beypilot.exe" run --live --yes-live --text hi',
    ],
)
def test_the_windows_path_form_is_refused_on_a_windows_client(monkeypatch, text):
    assert starts_beypilot_agent(text) == "deny"
    assert verdict(monkeypatch, typed(text), platform="windows") == "deny"


def test_dangerous_shell_text_still_wins(monkeypatch):
    # The new rule sits after the deny rules: a confirm never downgrades a deny.
    assert verdict(monkeypatch, typed("beypilot run --live --text hi; rm -rf ~")) == "deny"


def test_confirmations_off_still_refuses_but_lets_a_plain_run_through(monkeypatch):
    # With confirmations off every confirm runs; the deny holds.
    assert verdict(monkeypatch, typed("beypilot run --live --yes-live --text hi"), confirmations=False) == "deny"
    assert verdict(monkeypatch, typed("beypilot run --live --text hi"), confirmations=False) == "allow"


@pytest.mark.parametrize("brk", sorted(LINE_BREAKS), ids=lambda ch: f"U+{ord(ch):04X}")
def test_every_line_break_starts_a_command(monkeypatch, brk):
    # Each of these types as Return, so the text after it is a new command:
    # "cd ~<U+2028>beypilot run --live --yes-live" once only asked, and ran
    # with confirmations off.
    text = "cd ~" + brk + "beypilot run --live --yes-live --text hi"
    assert starts_beypilot_agent(text) == "deny"
    assert verdict(monkeypatch, typed(text), confirmations=False) == "deny"


@pytest.mark.parametrize("brk", sorted(LINE_BREAKS), ids=lambda ch: f"U+{ord(ch):04X}")
def test_a_backslash_continuation_across_any_line_break_is_one_command(monkeypatch, brk):
    # A backslash before Return continues the command, so the flag on the next
    # line belongs to it: refused, not just asked.
    text = "beypilot run --live \\" + brk + "--yes-live --text hi"
    assert starts_beypilot_agent(text) == "deny"
    assert verdict(monkeypatch, typed(text), confirmations=False) == "deny"


@pytest.mark.parametrize(
    "unit",
    [
        "'a/beypilot' run ",  # after 1,333 x U+2028: 2.4 s when the command start was a regex search
        "beypilot run ",
        "'beypilot' run ",
        "\u2028osk run x ",
    ],
)
def test_the_rule_stays_fast_at_the_type_cap(unit):
    lead = "\u2028" * 1333 if unit.startswith("'a/") else ""
    text = (lead + unit * MAX_TYPE_CHARS)[:MAX_TYPE_CHARS]
    best = 1.0
    for _ in range(5):
        t0 = CLOCK()
        starts_beypilot_agent(text)
        best = min(best, CLOCK() - t0)
    # About 2-3 ms on a quiet machine, up to about 20 ms on a loaded shared
    # one. A real regression is a backtracking blowup that takes seconds, so
    # 50 ms catches it without failing on a busy runner.
    assert best < 0.05, (unit, best)
