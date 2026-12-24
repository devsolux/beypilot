"""The Windows deny check reads text the way cmd runs it (safety/cmd_reading.py).

cmd builds a command out of variables, loop variables and switches before it
runs it: `set a=de&& set b=l&& call %a%%b% C:\\x`, `%COMSPEC:~-7,3% /c del x`,
`set p=powershell -enc&& call %p% ...`, `for %i in (del) do %i C:\\x` and
`cmd /cdel x` all run something the deny patterns refuse when written out.
The cases in clients/brain/gate/tests/fixtures/cmd_reading.json hold the
reading and the verdict; the Rust gate's test reads the same file.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

import pytest
from brain_host import as_brain_host

from beypilot.commands import MAX_TYPE_CHARS, parse_line, quote
from beypilot.decide.fake import FakeDecider
from beypilot.safety import gate as g
from beypilot.safety.cmd_reading import GROWTH, windows_cmd_reading

# Processor time, not the time on the wall, which other builds on the machine
# lengthen. Windows counts it only in steps of 16 ms.
CLOCK = time.perf_counter if sys.platform == "win32" else time.thread_time

CASES = json.loads(
    (Path(__file__).resolve().parents[1] / "clients/brain/gate/tests/fixtures/cmd_reading.json").read_text("utf-8")
)["cases"]


@pytest.mark.parametrize("case", CASES, ids=[c["text"][:40] for c in CASES])
def test_each_case_reads_and_denies_as_recorded(case):
    assert windows_cmd_reading(case["text"]) == case["reading"]
    assert g.windows_deny(case["text"]) == case["deny"]


def test_the_cases_cover_what_the_reading_is_for():
    denied = {c["text"] for c in CASES if c["deny"]}
    for needle in ("%a%%b%", "!a!!b!", "%COMSPEC:~-7,3%", "-enc&&", "for %i in (del)", "cmd /cdel", "%%x%%"):
        assert any(needle in t for t in denied), needle
    assert any(c["reading"] is None for c in CASES)
    assert sum(not c["deny"] for c in CASES) >= 15


@pytest.mark.parametrize(
    "text",
    [
        "set a=de&& set b=l&& call %a%%b% C:\\x",
        "%COMSPEC:~-7,3% /c del x",
        "set p=powershell -enc&& call %p% SQBFAFgA",
        'cmd /v /c "set e=-enc&& powershell !e! SQBFAFgA"',
        "for %i in (x rd) do %i /s /q C:\\x",
        "cmd /cdel x",
    ],
)
def test_a_windows_gate_refuses_them_without_asking(monkeypatch, text):
    as_brain_host(monkeypatch, "windows")
    decider = FakeDecider({"risk": 0})
    verdict = asyncio.run(g.SafetyGate(decider, platform="windows").check(parse_line("type " + quote(text))))
    assert verdict.action == "deny" and verdict.reason == "dangerous shell text"
    assert decider.calls == []


@pytest.mark.parametrize(
    "text",
    [
        # A batch file that adds to PATH line by line: the set lines stay as
        # written, and each value is expanded once.
        "".join(f"set PATH=%PATH%;C:\\tools\\bin{k}\n" for k in range(40)) + "echo %PATH%\n",
        "copy %SystemRoot%\\win.ini C:\\backup && echo %ProgramFiles(x86)%",
        "for %f in (*.txt) do type %f",
        "Save 50% on everything! Hurry! 100%% sure",
        "Use cmd /close to finish",
    ],
)
def test_ordinary_text_is_not_denied(text):
    reading = windows_cmd_reading(text)
    assert reading is not None and len(reading) <= len(text) + GROWTH
    assert not g.windows_deny(text)


def test_a_reading_past_the_limit_is_denied():
    # Nested loops multiply their bodies; a long value used many times
    # multiplies the text. Neither is read past GROWTH characters.
    loops = "".join(f"for %{v} in (a b c d) do " for v in "abcdef") + "echo %a"
    value = "set a=" + "x" * 200 + "&& echo " + "%a%" * 6
    for text in (loops, value):
        assert windows_cmd_reading(text) is None
        assert g.windows_deny(text)


def _seconds(fn, text: str) -> float:
    best = float("inf")
    for _ in range(3):
        t0 = CLOCK()
        fn(text)
        best = min(best, CLOCK() - t0)
    return best


@pytest.mark.parametrize(
    "unit",
    [
        "%a%",
        "!a!",
        "%%",
        "%a:",
        "!a:~",
        "%a:~1,2%",
        "%a:b=c%",
        "%ComSpec%",
        "set a=x&",
        'set "a=',
        "set a=x&%a%",
        "set a=%a%%a%&",
        "set a=%a:~0,1%&",
        "for %i in (",
        "for %i in (a b c) do %i ",
        "for %i in (a) do (",
        "for %i in (a a) do for %j in (b b) do ",
        "cmd/c",
        "cmd/x",
        "cmd /x/x",
        "set a=/cmd /cmd /cmd&&%a%%a%%a%",
    ],
)
def test_the_reading_stays_fast_and_bounded_at_the_type_cap(unit):
    # Each unit takes about 0.1 to 0.5 ms for the reading and under 2 ms for
    # the whole Windows check on an M-series Mac.
    text = (unit * MAX_TYPE_CHARS)[:MAX_TYPE_CHARS]
    reading = windows_cmd_reading(text)
    assert reading is None or len(reading) <= len(text) + GROWTH
    assert _seconds(windows_cmd_reading, text) < 0.02, unit
    assert _seconds(g.windows_deny, text) < 0.05, unit
