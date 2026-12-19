//! cmd.exe's reading of typed text, for the Windows deny check only. Port of
//! `beypilot/safety/cmd_reading.py`, step for step: the same loops, the same
//! variable rules and the same limit, so both gates read every text alike
//! (`tests/cmd_reading.rs` holds them to `fixtures/cmd_reading.json`).
//!
//! cmd rewrites a command line before it runs it, so a command can be hidden
//! where no deny pattern sees it: `set a=de&& set b=l&& call %a%%b% C:\x`,
//! `%COMSPEC:~-7,3% /c del x`, `set p=powershell -enc&& call %p% x`,
//! `for %i in (del) do %i C:\x` and `cmd /cdel x`. [`windows_cmd_reading`]
//! returns the text as cmd would run it; the deny check reads it as one more
//! reading, so it only adds denies.
//!
//! Only ASCII counts as a letter, a digit or a space, and indices count
//! characters (Python `str` indices), so nothing depends on Unicode tables.

/// Python `GROWTH`: how many characters longer than the text the reading may
/// be. A longer one is not read, and the gate denies the text instead.
pub const GROWTH: usize = 1_000;

/// Python `DEFAULTS`: what Windows sets these to on a default 64-bit install,
/// by lower-case name.
const DEFAULTS: [(&str, &str); 16] = [
    ("allusersprofile", "C:\\ProgramData"),
    ("commonprogramfiles", "C:\\Program Files\\Common Files"),
    ("commonprogramfiles(x86)", "C:\\Program Files (x86)\\Common Files"),
    ("commonprogramw6432", "C:\\Program Files\\Common Files"),
    ("comspec", "C:\\WINDOWS\\system32\\cmd.exe"),
    ("driverdata", "C:\\Windows\\System32\\Drivers\\DriverData"),
    ("os", "Windows_NT"),
    ("pathext", ".COM;.EXE;.BAT;.CMD;.VBS;.VBE;.JS;.JSE;.WSF;.WSH;.MSC"),
    ("processor_architecture", "AMD64"),
    ("programdata", "C:\\ProgramData"),
    ("programfiles", "C:\\Program Files"),
    ("programfiles(x86)", "C:\\Program Files (x86)"),
    ("programw6432", "C:\\Program Files"),
    ("systemdrive", "C:"),
    ("systemroot", "C:\\WINDOWS"),
    ("windir", "C:\\WINDOWS"),
];

fn is_word(c: char) -> bool {
    c.is_ascii_alphanumeric() || c == '_'
}

fn is_name_start(c: char) -> bool {
    c.is_ascii_alphabetic() || c == '_'
}

/// Python `_NAME`: a variable name's characters.
fn is_name(c: char) -> bool {
    is_word(c) || matches!(c, '#' | '$' | '@' | '.' | '{' | '}' | '(' | ')' | '-')
}

fn is_blank(c: char) -> bool {
    matches!(c, ' ' | '\t')
}

/// Python `_DELIMS`: cmd also splits words at , ; and =.
fn is_delim(c: char) -> bool {
    is_blank(c) || matches!(c, ',' | ';' | '=')
}

fn is_line_end(c: char) -> bool {
    matches!(c, '\r' | '\n')
}

/// Python `_lower`: ASCII letters in lower case, every other character as it is.
fn lower(text: &[char]) -> Vec<char> {
    text.iter().map(char::to_ascii_lowercase).collect()
}

fn skip(text: &[char], mut i: usize, pred: fn(char) -> bool) -> usize {
    while i < text.len() && pred(text[i]) {
        i += 1;
    }
    i
}

/// Python `_line_end`: the first line break at or after `i`, else the end.
fn line_end(text: &[char], i: usize) -> usize {
    let from = i.min(text.len());
    text[from..]
        .iter()
        .position(|&c| is_line_end(c))
        .map_or(text.len(), |k| from + k)
}

/// Python `str.find(needle, from)` on characters (`needle` is never empty).
fn find(hay: &[char], needle: &[char], from: usize) -> Option<usize> {
    let last = hay.len().checked_sub(needle.len())?;
    (from..=last).find(|&i| hay[i..i + needle.len()] == *needle)
}

fn find_char(hay: &[char], c: char, from: usize) -> Option<usize> {
    let from = from.min(hay.len());
    hay[from..].iter().position(|&x| x == c).map(|k| from + k)
}

/// Python `str.replace(needle, with)`: every non-overlapping match, left to right.
fn replace_all(hay: &[char], needle: &[char], with: &[char]) -> Vec<char> {
    let mut out = Vec::with_capacity(hay.len());
    let mut at = 0;
    while let Some(k) = find(hay, needle, at) {
        out.extend_from_slice(&hay[at..k]);
        out.extend_from_slice(with);
        at = k + needle.len();
    }
    out.extend_from_slice(&hay[at..]);
    out
}

fn chars(s: &str) -> Vec<char> {
    s.chars().collect()
}

/// Python `windows_cmd_reading(text)`: the text as cmd would run it, or None
/// when that reading would be more than [`GROWTH`] characters longer.
pub fn windows_cmd_reading(text: &str) -> Option<String> {
    let text = chars(text);
    let limit = text.len() + GROWTH;
    let out = for_loops(text, limit)?;
    let out = Expansion::new(&out, limit).run()?;
    let out = unglue(&out);
    (out.len() <= limit).then(|| out.into_iter().collect())
}

// ------------------------------------------------------------------ for loops

struct Loop {
    start: usize,
    var: char,
    items: Vec<Vec<char>>,
    body_start: usize,
    body_end: usize,
}

/// Python `_for_loops`: each `for %X in (list) do body` replaced by the body
/// once per item, %X (or %%X) set to the item, one copy per line.
fn for_loops(text: Vec<char>, limit: usize) -> Option<Vec<char>> {
    let mut out = text;
    let mut at = 0;
    for _ in 0..limit {
        let Some(l) = next_for(&out, at) else {
            return Some(out);
        };
        let body = &out[l.body_start..l.body_end];
        let double = ['%', '%', l.var];
        let single = ['%', l.var];
        let mut next = out[..l.start].to_vec();
        for (k, item) in l.items.iter().enumerate() {
            if k > 0 {
                next.push('\n');
            }
            next.extend(replace_all(&replace_all(body, &double, item), &single, item));
        }
        next.extend_from_slice(&out[l.body_end..]);
        if next.len() > limit {
            return None;
        }
        out = next;
        at = l.start;
    }
    None
}

fn next_for(text: &[char], at: usize) -> Option<Loop> {
    let low = lower(text);
    let word = ['f', 'o', 'r'];
    let mut i = find(&low, &word, at);
    while let Some(k) = i {
        if let Some(l) = for_at(text, &low, k) {
            return Some(l);
        }
        i = find(&low, &word, k + 1);
    }
    None
}

/// Python `_for_at`: the loop whose `for` starts at `i`.
fn for_at(text: &[char], low: &[char], i: usize) -> Option<Loop> {
    let n = text.len();
    if i > 0 && is_word(text[i - 1]) {
        return None;
    }
    let mut j = i + 3;
    if j >= n || !is_blank(text[j]) {
        return None;
    }
    j = skip(text, j, is_blank);
    while j < n && text[j] == '/' {
        let switch = *low.get(j + 1).filter(|c| matches!(c, 'd' | 'l' | 'r' | 'f'))?;
        if j + 2 < n && !is_blank(text[j + 2]) {
            return None;
        }
        j = skip(text, j + 2, is_blank);
        if switch == 'f' && j < n && matches!(text[j], '"' | '\'') {
            let close = find_char(text, text[j], j + 1)?;
            j = skip(text, close + 1, is_blank);
        } else if switch == 'r' && j < n && !matches!(text[j], '%' | '/') {
            while j < n && !is_blank(text[j]) {
                j += 1;
            }
            j = skip(text, j, is_blank);
        }
    }
    if j >= n || text[j] != '%' {
        return None;
    }
    j += 1;
    if j < n && text[j] == '%' {
        j += 1;
    }
    if j + 1 >= n || !text[j].is_ascii_alphabetic() || !is_blank(text[j + 1]) {
        return None;
    }
    let var = text[j];
    j = skip(text, j + 1, is_blank);
    if low.get(j..j + 2) != Some(&['i', 'n'][..]) {
        return None;
    }
    j = skip(text, j + 2, is_blank);
    if j >= n || text[j] != '(' {
        return None;
    }
    let close = find_char(text, ')', j)?;
    if close > line_end(text, j) {
        return None;
    }
    let items = items(&text[j + 1..close]);
    j = skip(text, close + 1, is_blank);
    if low.get(j..j + 2) != Some(&['d', 'o'][..]) || (j + 2 < n && is_word(text[j + 2])) {
        return None;
    }
    let body_start = skip(text, j + 2, is_blank);
    let mut body_end = line_end(text, body_start);
    let line = &text[body_start..body_end];
    if line.contains(&'(') && !line.contains(&')') {
        body_end = n; // a block that goes on past this line: the rest of the text
    }
    Some(Loop {
        start: i,
        var,
        items,
        body_start,
        body_end,
    })
}

/// Python `_items`: the words of a loop's list, without quotes.
fn items(listing: &[char]) -> Vec<Vec<char>> {
    let mut words = vec![];
    let mut word = vec![];
    for &c in listing {
        if matches!(c, '"' | '\'') {
            continue;
        }
        if is_delim(c) {
            if !word.is_empty() {
                words.push(std::mem::take(&mut word));
            }
        } else {
            word.push(c);
        }
    }
    if !word.is_empty() {
        words.push(word);
    }
    words
}

// ------------------------------------------------------------------ variables

/// Python `_Expansion`: one expansion of a text, in the order cmd runs it.
/// Each `set` value is expanded once, from the values set before it; a
/// reference reads the last value set before it, else Windows' own, else
/// it stays as written. A `set` line itself stays as written.
struct Expansion<'a> {
    text: &'a [char],
    limit: usize,
    /// One entry per lower-case name, in the order first set.
    sets: Vec<Variable>,
}

/// Every `set` of one name: where each ends, and the value it sets.
struct Variable {
    name: Vec<char>,
    ends: Vec<usize>,
    values: Vec<Vec<char>>,
}

/// A reference found by `reference`: the name, the modifier after `:` if
/// any, and where the reference ends.
struct Reference<'a> {
    name: &'a [char],
    modifier: Option<&'a [char]>,
    end: usize,
}

struct Assignment {
    name: Vec<char>,
    end: usize,
    value_start: usize,
    value_end: usize,
}

impl<'a> Expansion<'a> {
    fn new(text: &'a [char], limit: usize) -> Self {
        Expansion {
            text,
            limit,
            sets: Vec::new(),
        }
    }

    fn run(mut self) -> Option<Vec<char>> {
        let mut out = Vec::new();
        let mut at = 0;
        for a in assignments(self.text) {
            let value = self.span(a.value_start, a.value_end)?;
            let before = self.span(at, a.value_start)?;
            match self.sets.iter_mut().find(|v| v.name == a.name) {
                Some(v) => {
                    v.ends.push(a.end);
                    v.values.push(value);
                }
                None => self.sets.push(Variable {
                    name: a.name,
                    ends: vec![a.end],
                    values: vec![value],
                }),
            }
            out.extend(before);
            out.extend_from_slice(&self.text[a.value_start..a.value_end]);
            at = a.value_end;
        }
        out.extend(self.span(at, self.text.len())?);
        (out.len() <= self.limit).then_some(out)
    }

    fn value(&self, name: &[char], at: usize) -> Option<Vec<char>> {
        if let Some(v) = self.sets.iter().find(|v| v.name == name) {
            // Python bisect_right(ends, at): the sets that ended at or before `at`.
            let k = v.ends.partition_point(|&e| e <= at);
            if k > 0 {
                return Some(v.values[k - 1].clone());
            }
        }
        let name: String = name.iter().collect();
        DEFAULTS.iter().find(|(n, _)| *n == name).map(|(_, v)| chars(v))
    }

    /// Python `_span`: `text[lo..hi]` with each reference that has a value
    /// replaced by it, and any other `%%` read as `%`; None past the limit.
    fn span(&self, lo: usize, hi: usize) -> Option<Vec<char>> {
        let text = self.text;
        let mut out = Vec::new();
        let (mut last, mut i) = (lo, lo);
        while i < hi {
            if !matches!(text[i], '%' | '!') {
                i += 1;
                continue;
            }
            match reference(text, i, hi) {
                None if text[i] == '%' && i + 1 < hi && text[i + 1] == '%' => {
                    out.extend_from_slice(&text[last..=i]);
                    i += 2;
                    last = i;
                }
                None => {
                    i += 1;
                    continue;
                }
                Some(Reference { name, modifier, end }) => {
                    let mut value = self.value(&lower(name), i);
                    if let (Some(v), Some(m)) = (&value, modifier) {
                        value = modify(v, m);
                    }
                    let Some(value) = value else {
                        i = end;
                        continue;
                    };
                    out.extend_from_slice(&text[last..i]);
                    out.extend(value);
                    i = end;
                    last = i;
                }
            }
            if out.len() > self.limit {
                return None;
            }
        }
        out.extend_from_slice(&text[last..hi]);
        (out.len() <= self.limit).then_some(out)
    }
}

/// Python `_assignments`: every `set NAME=value` and `set "NAME=value"`, in
/// text order. `set /a` and `set /p` set no text value.
fn assignments(text: &[char]) -> Vec<Assignment> {
    let mut found = Vec::new();
    let low = lower(text);
    let n = text.len();
    let word = ['s', 'e', 't'];
    let mut i = find(&low, &word, 0);
    while let Some(k) = i {
        let mut end = k + 1;
        let mut j = k + 3;
        if (k == 0 || !is_word(text[k - 1])) && j < n && is_blank(text[j]) {
            j = skip(text, j, is_blank);
            let quoted = j < n && text[j] == '"';
            let start = if quoted { j + 1 } else { j };
            if start < n && is_name_start(text[start]) {
                let e = skip(text, start + 1, is_name);
                if e < n && text[e] == '=' {
                    let stops: fn(char) -> bool = if quoted {
                        |c| matches!(c, '"' | '\r' | '\n')
                    } else {
                        |c| matches!(c, '&' | '|' | '\r' | '\n')
                    };
                    let value_start = e + 1;
                    let mut value_end = value_start;
                    while value_end < n && !stops(text[value_end]) {
                        value_end += 1;
                    }
                    end = if quoted && value_end < n && text[value_end] == '"' {
                        value_end + 1
                    } else {
                        value_end
                    };
                    found.push(Assignment {
                        name: lower(&text[start..e]),
                        end,
                        value_start,
                        value_end,
                    });
                }
            }
        }
        i = find(&low, &word, end.max(k + 1));
    }
    found
}

/// Python `_reference`: the reference at `text[i]`, ending by `hi`:
/// `%NAME%`, `%NAME:modifier%`, the same with `!`, or between `%%` and `%%`.
fn reference(text: &[char], i: usize, hi: usize) -> Option<Reference<'_>> {
    let double = ['%', '%'];
    let mark: &[char] = if text[i..].starts_with(&double) && i + 1 < hi {
        &double
    } else {
        std::slice::from_ref(&text[i])
    };
    let start = i + mark.len();
    if start >= hi || !is_name_start(text[start]) {
        return None;
    }
    let k = skip(text, start + 1, is_name);
    if text[k..].starts_with(mark) && k + mark.len() <= hi {
        return Some(Reference {
            name: &text[start..k],
            modifier: None,
            end: k + mark.len(),
        });
    }
    if k < hi && text[k] == ':' {
        let close = find(&text[..hi], mark, k + 1)?;
        let modifier = &text[k + 1..close];
        if !modifier.iter().any(|&c| is_line_end(c)) {
            return Some(Reference {
                name: &text[start..k],
                modifier: Some(modifier),
                end: close + mark.len(),
            });
        }
    }
    None
}

/// Python `_number`: 1 to 9 ASCII digits, maybe after a minus.
fn number(text: &[char]) -> Option<i64> {
    let digits = text.strip_prefix(&['-']).unwrap_or(text);
    if !(1..=9).contains(&digits.len()) || !digits.iter().all(char::is_ascii_digit) {
        return None;
    }
    text.iter().collect::<String>().parse().ok()
}

/// Python `_modify`: `~start,length` (a substring) or `old=new` (each old
/// replaced without regard to ASCII case; `*old=new` replaces everything up
/// to the first old). None when cmd would not read it.
fn modify(value: &[char], modifier: &[char]) -> Option<Vec<char>> {
    if let Some(range) = modifier.strip_prefix(&['~']) {
        let comma = range.iter().position(|&c| c == ',');
        let start = number(&range[..comma.unwrap_or(range.len())])?;
        let length = match comma {
            Some(c) => Some(number(&range[c + 1..])?),
            None => None,
        };
        let n = value.len() as i64;
        let s = (if start >= 0 { start } else { (n + start).max(0) }).min(n);
        let e = match length {
            None => n,
            Some(l) if l >= 0 => n.min(s + l),
            Some(l) => s.max(n + l),
        };
        return Some(value[s as usize..e as usize].to_vec());
    }
    let eq = modifier.iter().position(|&c| c == '=')?;
    let (mut old, new) = (&modifier[..eq], &modifier[eq + 1..]);
    let star = old.first() == Some(&'*');
    if star {
        old = &old[1..];
    }
    if old.is_empty() {
        return None;
    }
    let (low, low_old) = (lower(value), lower(old));
    let mut k = find(&low, &low_old, 0);
    if star {
        return Some(match k {
            None => value.to_vec(),
            Some(k) => new.iter().chain(&value[k + old.len()..]).copied().collect(),
        });
    }
    let mut out = Vec::new();
    let mut at = 0;
    while let Some(found) = k {
        out.extend_from_slice(&value[at..found]);
        out.extend_from_slice(new);
        at = found + old.len();
        k = find(&low, &low_old, at);
    }
    out.extend_from_slice(&value[at..]);
    Some(out)
}

// ------------------------------------------------------------------ switches

/// Python `_unglue`: a /c, /k or /r after cmd and its other switches, set
/// apart from a letter or digit that touches it (`cmd /cdel x` reads
/// `cmd /c del x`). Any other character there is read as before.
fn unglue(text: &[char]) -> Vec<char> {
    let low = lower(text);
    let n = text.len();
    let word = ['c', 'm', 'd'];
    let exe = ['.', 'e', 'x', 'e'];
    let mut out = Vec::with_capacity(n);
    let (mut last, mut scanned) = (0, 0);
    let mut i = find(&low, &word, 0);
    while let Some(at) = i {
        if at >= scanned && (at == 0 || !is_word(text[at - 1])) {
            let mut k = at + 3;
            if low[k..].starts_with(&exe) {
                k += 4;
            }
            if k < n && matches!(text[k], '"' | '\'') {
                k += 1;
            }
            loop {
                let m = skip(text, k, is_delim);
                if m + 1 >= n || text[m] != '/' {
                    break;
                }
                if matches!(low[m + 1], 'c' | 'k' | 'r') {
                    k = m + 2;
                    if k < n && text[k].is_ascii_alphanumeric() {
                        out.extend_from_slice(&text[last..k]);
                        out.push(' ');
                        last = k;
                    }
                    break;
                }
                k = m + 1;
                while k < n && !is_delim(text[k]) && text[k] != '/' {
                    k += 1;
                }
            }
            scanned = k;
        }
        i = find(&low, &word, (at + 1).max(scanned));
    }
    out.extend_from_slice(&text[last..]);
    out
}
