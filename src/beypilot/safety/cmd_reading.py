"""cmd.exe's reading of typed text, for the Windows deny check only.

cmd rewrites a command line before it runs it, so a command can be hidden
where no deny pattern sees it:

- `set a=de&& set b=l&& call %a%%b% C:\\x` and, with delayed expansion,
  `!a!!b! C:\\x` run del;
- `%COMSPEC:~-7,3% /c del x` starts cmd (the variable's substring is "cmd"),
  and the substring and replace forms (`%NAME:~start,length%`,
  `%NAME:old=new%`) spell any word out of a variable Windows sets;
- `set p=powershell -enc&& call %p% x` hides an encoded launch;
- `for %i in (del) do %i C:\\x` runs del through a loop variable;
- `cmd /cdel x` runs del: cmd reads only the letter after the slash.

`windows_cmd_reading` returns the text the way cmd would run it: each loop's
body once per item of its list, every variable cmd can name replaced by its
value (set in the text, else the value Windows gives it on a default
install), and a /c, /k or /r switch set apart from a command that touches
it. The deny check reads it as one more reading of the text, so it only
adds denies; the typed text itself never changes.

Only ASCII counts as a letter, a digit or a space here, so the Rust gate
(clients/brain/gate/src/cmd_reading.rs) reads every text the same way.

Not read: what a variable holds on this computer (user folders, PATH), a
loop over files or over a command's output, `for /f` options (tokens,
delims), a , ; = or ^ between /c and its command (see _unglue), and strings
built one character at a time in a loop.
"""

from __future__ import annotations

from bisect import bisect_right

# The reading may be this many characters longer than the text. A longer one
# is not read: the gate denies the text instead. The deny patterns take time
# that grows with the square of the length (about 13 ms for the slowest text
# at 2,000 characters, 58 ms at 4,000), and a few nested variables or loops
# could otherwise make a reading thousands of times longer than the text.
GROWTH = 1_000

_UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_LOWER = str.maketrans(_UPPER, _UPPER.lower())
_LETTERS = frozenset(_UPPER + _UPPER.lower())
_DIGITS = frozenset("0123456789")
_ALNUM = _LETTERS | _DIGITS
_WORD = _ALNUM | {"_"}
_NAME_START = _LETTERS | {"_"}
# A variable name: as the other Windows readings take it (gate._WIN_VARS),
# ASCII only. Parentheses belong to the name: %ProgramFiles(x86)%.
_NAME = _WORD | frozenset("#$@.{}()-")
_BLANK = frozenset(" \t")
# cmd splits words at these too: `cmd,/c del`, `cmd /c;del`.
_DELIMS = _BLANK | frozenset(",;=")
_LINE_ENDS = "\r\n"

# What Windows sets these to on a default 64-bit install. Names are matched
# without regard to case, as cmd does. A user's own folders are not here:
# their names differ from one computer to the next.
DEFAULTS = {
    "allusersprofile": "C:\\ProgramData",
    "commonprogramfiles": "C:\\Program Files\\Common Files",
    "commonprogramfiles(x86)": "C:\\Program Files (x86)\\Common Files",
    "commonprogramw6432": "C:\\Program Files\\Common Files",
    "comspec": "C:\\WINDOWS\\system32\\cmd.exe",
    "driverdata": "C:\\Windows\\System32\\Drivers\\DriverData",
    "os": "Windows_NT",
    "pathext": ".COM;.EXE;.BAT;.CMD;.VBS;.VBE;.JS;.JSE;.WSF;.WSH;.MSC",
    "processor_architecture": "AMD64",
    "programdata": "C:\\ProgramData",
    "programfiles": "C:\\Program Files",
    "programfiles(x86)": "C:\\Program Files (x86)",
    "programw6432": "C:\\Program Files",
    "systemdrive": "C:",
    "systemroot": "C:\\WINDOWS",
    "windir": "C:\\WINDOWS",
}


def windows_cmd_reading(text: str) -> str | None:
    """The text as cmd would run it (see the module docstring), or None when
    that reading would be more than GROWTH characters longer than the text."""
    limit = len(text) + GROWTH
    out = _for_loops(text, limit)
    if out is not None:
        out = _expand(out, limit)
    if out is not None:
        out = _unglue(out)
    return out if out is not None and len(out) <= limit else None


def _lower(text: str) -> str:
    """ASCII letters in lower case; every other character as it is, so each
    index still names the same character."""
    return text.translate(_LOWER)


def _skip(text: str, i: int, chars: frozenset[str]) -> int:
    while i < len(text) and text[i] in chars:
        i += 1
    return i


def _line_end(text: str, i: int) -> int:
    ends = [k for k in (text.find("\r", i), text.find("\n", i)) if k >= 0]
    return min(ends, default=len(text))


# ---------------------------------------------------------------- for loops


def _for_loops(text: str, limit: int) -> str | None:
    """Each `for %X in (list) do body` replaced by the body once per item of
    the list, with %X (or %%X in a batch file) set to that item, one copy
    per line. A loop in a body is read next, in each copy."""
    out = text
    at = 0
    # Each pass takes one loop header away; copies of a body hold fewer
    # headers than the loop they came from, so this ends. The bound only
    # guards against a mistake: past it the text is not read.
    for _ in range(limit):
        loop = _next_for(out, at)
        if loop is None:
            return out
        start, var, items, body_start, body_end = loop
        body = out[body_start:body_end]
        copies = "\n".join(body.replace("%%" + var, item).replace("%" + var, item) for item in items)
        out = out[:start] + copies + out[body_end:]
        if len(out) > limit:
            return None
        at = start
    return None


def _next_for(text: str, at: int) -> tuple[int, str, list[str], int, int] | None:
    low = _lower(text)
    i = low.find("for", at)
    while i >= 0:
        loop = _for_at(text, low, i)
        if loop is not None:
            return loop
        i = low.find("for", i + 1)
    return None


def _for_at(text: str, low: str, i: int) -> tuple[int, str, list[str], int, int] | None:
    """The loop whose `for` starts at i: (start, variable, items, body
    start, body end), or None. Its switches: /d, /l, /r with an optional
    folder, /f with optional quoted options."""
    n = len(text)
    if i > 0 and text[i - 1] in _WORD:
        return None
    j = i + 3
    if j >= n or text[j] not in _BLANK:
        return None
    j = _skip(text, j, _BLANK)
    while j < n and text[j] == "/":
        switch = low[j + 1 : j + 2]
        if switch not in ("d", "l", "r", "f") or (j + 2 < n and text[j + 2] not in _BLANK):
            return None
        j = _skip(text, j + 2, _BLANK)
        if switch == "f" and j < n and text[j] in "\"'":
            close = text.find(text[j], j + 1)
            if close < 0:
                return None
            j = _skip(text, close + 1, _BLANK)
        elif switch == "r" and j < n and text[j] not in "%/":
            while j < n and text[j] not in _BLANK:
                j += 1
            j = _skip(text, j, _BLANK)
    if j >= n or text[j] != "%":
        return None
    j += 1
    if j < n and text[j] == "%":
        j += 1
    if j + 1 >= n or text[j] not in _LETTERS or text[j + 1] not in _BLANK:
        return None
    var = text[j]
    j = _skip(text, j + 1, _BLANK)
    if low[j : j + 2] != "in":
        return None
    j = _skip(text, j + 2, _BLANK)
    if j >= n or text[j] != "(":
        return None
    close = text.find(")", j)
    if close < 0 or close > _line_end(text, j):
        return None
    items = _items(text[j + 1 : close])
    j = _skip(text, close + 1, _BLANK)
    if low[j : j + 2] != "do" or (j + 2 < n and text[j + 2] in _WORD):
        return None
    body_start = _skip(text, j + 2, _BLANK)
    body_end = _line_end(text, body_start)
    line = text[body_start:body_end]
    if "(" in line and ")" not in line:
        body_end = n  # a block that goes on past this line: the rest of the text
    return i, var, items, body_start, body_end


def _items(listing: str) -> list[str]:
    """The words of a loop's list, without quotes: `(del x)`, `("del")`."""
    words = listing.replace('"', "").replace("'", "")
    for ch in _DELIMS:
        words = words.replace(ch, " ")
    return [w for w in words.split(" ") if w]


# ---------------------------------------------------------------- variables


def _expand(text: str, limit: int) -> str | None:
    """Every variable cmd can name, expanded once (see _Expansion)."""
    return _Expansion(text, limit).run()


class _Expansion:
    """One expansion of a text, in the order cmd runs it. Each `set` value is
    expanded once, from the values set before it. A reference reads the last
    value set before it, else Windows' own (DEFAULTS), else it stays as
    written; a value is never expanded again, as cmd never does (a value
    holding %PATH% stays %PATH%). `call` expands its line a second time, so
    `call %%a%%` reads a too. A `set` line itself stays as written: its value
    is read where a reference uses it, so a script that adds to PATH line by
    line does not grow with every line."""

    def __init__(self, text: str, limit: int) -> None:
        self.text = text
        self.limit = limit
        # Per lower-case name: where each `set` of it ends, and its value.
        self.ends: dict[str, list[int]] = {}
        self.values: dict[str, list[str]] = {}

    def run(self) -> str | None:
        out: list[str] = []
        at = 0
        for name, end, value_start, value_end in _assignments(self.text):
            value = self._span(value_start, value_end)
            before = self._span(at, value_start)
            if value is None or before is None:
                return None
            self.ends.setdefault(name, []).append(end)
            self.values.setdefault(name, []).append(value)
            out += (before, self.text[value_start:value_end])
            at = value_end
        rest = self._span(at, len(self.text))
        if rest is None:
            return None
        out.append(rest)
        joined = "".join(out)
        return joined if len(joined) <= self.limit else None

    def _value(self, name: str, at: int) -> str | None:
        ends = self.ends.get(name)
        if ends:
            k = bisect_right(ends, at)
            if k:
                return self.values[name][k - 1]
        return DEFAULTS.get(name)

    def _span(self, lo: int, hi: int) -> str | None:
        """text[lo:hi] with each %NAME%, %%NAME%% and !NAME! that has a value
        replaced by it, and any other %% read as %; None when that is longer
        than the limit."""
        text = self.text
        out: list[str] = []
        size = 0
        last = i = lo
        while i < hi:
            mark = text[i]
            if mark not in "%!":
                i += 1
                continue
            ref = _reference(text, i, hi)
            if ref is None and text.startswith("%%", i) and i + 1 < hi:
                piece = text[last : i + 1]
                last = i = i + 2
            elif ref is None:
                i += 1
                continue
            else:
                name, modifier, end = ref
                value = self._value(_lower(name), i)
                if value is not None and modifier is not None:
                    value = _modify(value, modifier)
                if value is None:
                    i = end
                    continue
                piece = text[last:i] + value
                last = i = end
            out.append(piece)
            size += len(piece)
            if size > self.limit:
                return None
        out.append(text[last:hi])
        return None if size + hi - last > self.limit else "".join(out)


def _assignments(text: str) -> list[tuple[str, int, int, int]]:
    """Every `set NAME=value` and `set "NAME=value"`, in text order: (name in
    lower case, end, value start, value end). A value ends at & or | or the
    line end, a quoted one at its closing quote. `set /a` and `set /p` set no
    text value."""
    found = []
    low = _lower(text)
    n = len(text)
    i = low.find("set")
    while i >= 0:
        end = i + 1
        j = i + 3
        if (i == 0 or text[i - 1] not in _WORD) and j < n and text[j] in _BLANK:
            j = _skip(text, j, _BLANK)
            quoted = j < n and text[j] == '"'
            k = j + 1 if quoted else j
            if k < n and text[k] in _NAME_START:
                e = _skip(text, k + 1, _NAME)
                if e < n and text[e] == "=":
                    stops = '"\r\n' if quoted else "&|\r\n"
                    v = value_end = e + 1
                    while value_end < n and text[value_end] not in stops:
                        value_end += 1
                    end = value_end + 1 if quoted and value_end < n and text[value_end] == '"' else value_end
                    found.append((_lower(text[k:e]), end, v, value_end))
        i = low.find("set", max(end, i + 1))
    return found


def _reference(text: str, i: int, hi: int) -> tuple[str, str | None, int] | None:
    """The variable reference at text[i], ending by hi: `%NAME%`,
    `%NAME:modifier%`, the same with ! (delayed expansion) or between %%
    and %% (`call %%NAME%%`). (name, modifier or None, end), or None."""
    mark = text[i]
    if text.startswith("%%", i) and i + 1 < hi:
        mark = "%%"
    start = i + len(mark)
    if start >= hi or text[start] not in _NAME_START:
        return None
    k = _skip(text, start + 1, _NAME)
    if text.startswith(mark, k) and k + len(mark) <= hi:
        return text[start:k], None, k + len(mark)
    if k < hi and text[k] == ":":
        close = text.find(mark, k + 1, hi)
        if close >= 0 and close + len(mark) <= hi:
            modifier = text[k + 1 : close]
            if "\r" not in modifier and "\n" not in modifier:
                return text[start:k], modifier, close + len(mark)
    return None


def _number(text: str) -> int | None:
    """A whole number of 1 to 9 ASCII digits, maybe negative."""
    digits = text[1:] if text.startswith("-") else text
    if not 1 <= len(digits) <= 9 or any(ch not in _DIGITS for ch in digits):
        return None
    return int(text)


def _modify(value: str, modifier: str) -> str | None:
    """`~start,length` (a substring; negative counts from the end) or
    `old=new` (each old replaced without regard to case; `*old=new` replaces
    everything up to the first old). None when cmd would not read it."""
    if modifier.startswith("~"):
        start_text, comma, length_text = modifier[1:].partition(",")
        start = _number(start_text)
        length = _number(length_text) if comma else None
        if start is None or (comma and length is None):
            return None
        n = len(value)
        s = min(start if start >= 0 else max(0, n + start), n)
        if length is None:
            e = n
        elif length >= 0:
            e = min(n, s + length)
        else:
            e = max(s, n + length)
        return value[s:e]
    old, eq, new = modifier.partition("=")
    star = old.startswith("*")
    if star:
        old = old[1:]
    if not eq or not old:
        return None
    low, low_old = _lower(value), _lower(old)
    k = low.find(low_old)
    if star:
        return value if k < 0 else new + value[k + len(old) :]
    out = []
    at = 0
    while k >= 0:
        out.append(value[at:k] + new)
        at = k + len(old)
        k = low.find(low_old, at)
    return "".join(out) + value[at:]


# ---------------------------------------------------------------- switches


def _unglue(text: str) -> str:
    """A /c, /k or /r after cmd and its other switches, set apart from a
    command that touches it: `cmd /cdel x` reads `cmd /c del x`, as cmd reads
    only the letter after the slash. cmd's other separators between its
    switches (`cmd,/d,/cdel x`) are read as spaces.

    Only a letter or digit right after the switch is set apart. A , ; = ^ or
    an invisible mark there (`cmd /c,del x`) is read as before: the recorded
    parity fixture holds those verdicts, and it changes only with the dev
    repo's generator."""
    low = _lower(text)
    n = len(text)
    out: list[str] = []
    last = 0
    scanned = 0
    i = low.find("cmd")
    while i >= 0:
        if i >= scanned and (i == 0 or text[i - 1] not in _WORD):
            k = i + 3
            if low.startswith(".exe", k):
                k += 4
            if k < n and text[k] in "\"'":
                k += 1
            while True:
                m = _skip(text, k, _DELIMS)
                if m + 1 >= n or text[m] != "/":
                    break
                if low[m + 1] in "ckr":
                    k = m + 2
                    if k < n and text[k] in _ALNUM:
                        out.append(text[last:k] + " ")
                        last = k
                    break
                k = m + 1
                while k < n and text[k] not in _DELIMS and text[k] != "/":
                    k += 1
            scanned = k
        i = low.find("cmd", max(i + 1, scanned))
    out.append(text[last:])
    return "".join(out)
