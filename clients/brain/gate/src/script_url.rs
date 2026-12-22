//! `starts_script_url` (Python `safety/gate.py`): typed text that starts with
//! `javascript:` or `vbscript:` runs in the open web page, so it asks.
//!
//! Python folds the text with NFKC and drops invisible marks. No crate here
//! has NFKC, and the rule needs only the characters that fold to a letter of
//! those two words, to a colon or to whitespace, so `FOLDS` lists them.
//! `tests/test_gate_parity_fixture.py` compares the list with Python's
//! Unicode tables, code point by code point.

use beypilot_pycompat::text::is_space;

use crate::deny::drop_marks;

pub const SCRIPT_URL_REASON: &str = "types a script address, which runs code in the open web page";

const SCHEMES: [&str; 2] = ["javascript", "vbscript"];

/// The non-ASCII characters that Python reads as this one once folded
/// (NFKC, no invisible marks, upper and lower case the same). The space
/// stands for whitespace: a spacing accent folds to a space and a mark. The
/// colon row holds what starts with a colon (U+2A74 folds to `::=`).
#[rustfmt::skip]
const FOLDS: &[(char, &str)] = &[
    (' ', "\u{a8}\u{af}\u{b4}\u{b8}\u{2d8}\u{2d9}\u{2da}\u{2db}\u{2dc}\u{2dd}\u{37a}\u{384}\u{385}\u{1fbd}\u{1fbf}\u{1fc0}\u{1fc1}\u{1fcd}\u{1fce}\u{1fcf}\u{1fdd}\u{1fde}\u{1fdf}\u{1fed}\u{1fee}\u{1ffd}\u{1ffe}\u{2017}\u{203e}\u{fe49}\u{fe4a}\u{fe4b}\u{fe4c}\u{ffe3}"),
    (':', "\u{2a74}\u{fe13}\u{fe55}\u{ff1a}"),
    ('a', "\u{aa}\u{1d2c}\u{1d43}\u{2090}\u{24b6}\u{24d0}\u{ff21}\u{ff41}\u{1d400}\u{1d41a}\u{1d434}\u{1d44e}\u{1d468}\u{1d482}\u{1d49c}\u{1d4b6}\u{1d4d0}\u{1d4ea}\u{1d504}\u{1d51e}\u{1d538}\u{1d552}\u{1d56c}\u{1d586}\u{1d5a0}\u{1d5ba}\u{1d5d4}\u{1d5ee}\u{1d608}\u{1d622}\u{1d63c}\u{1d656}\u{1d670}\u{1d68a}\u{1f130}"),
    ('b', "\u{1d2e}\u{1d47}\u{212c}\u{24b7}\u{24d1}\u{ff22}\u{ff42}\u{1d401}\u{1d41b}\u{1d435}\u{1d44f}\u{1d469}\u{1d483}\u{1d4b7}\u{1d4d1}\u{1d4eb}\u{1d505}\u{1d51f}\u{1d539}\u{1d553}\u{1d56d}\u{1d587}\u{1d5a1}\u{1d5bb}\u{1d5d5}\u{1d5ef}\u{1d609}\u{1d623}\u{1d63d}\u{1d657}\u{1d671}\u{1d68b}\u{1f131}"),
    ('c', "\u{1d9c}\u{2102}\u{212d}\u{216d}\u{217d}\u{24b8}\u{24d2}\u{a7f2}\u{ff23}\u{ff43}\u{1d402}\u{1d41c}\u{1d436}\u{1d450}\u{1d46a}\u{1d484}\u{1d49e}\u{1d4b8}\u{1d4d2}\u{1d4ec}\u{1d520}\u{1d554}\u{1d56e}\u{1d588}\u{1d5a2}\u{1d5bc}\u{1d5d6}\u{1d5f0}\u{1d60a}\u{1d624}\u{1d63e}\u{1d658}\u{1d672}\u{1d68c}\u{1f12b}\u{1f132}"),
    ('i', "\u{130}\u{131}\u{1d35}\u{1d62}\u{2071}\u{2110}\u{2111}\u{2139}\u{2148}\u{2160}\u{2170}\u{24be}\u{24d8}\u{ff29}\u{ff49}\u{1d408}\u{1d422}\u{1d43c}\u{1d456}\u{1d470}\u{1d48a}\u{1d4be}\u{1d4d8}\u{1d4f2}\u{1d526}\u{1d540}\u{1d55a}\u{1d574}\u{1d58e}\u{1d5a8}\u{1d5c2}\u{1d5dc}\u{1d5f6}\u{1d610}\u{1d62a}\u{1d644}\u{1d65e}\u{1d678}\u{1d692}\u{1d6a4}\u{1f138}"),
    ('j', "\u{2b2}\u{1d36}\u{2149}\u{24bf}\u{24d9}\u{2c7c}\u{ff2a}\u{ff4a}\u{1d409}\u{1d423}\u{1d43d}\u{1d457}\u{1d471}\u{1d48b}\u{1d4a5}\u{1d4bf}\u{1d4d9}\u{1d4f3}\u{1d50d}\u{1d527}\u{1d541}\u{1d55b}\u{1d575}\u{1d58f}\u{1d5a9}\u{1d5c3}\u{1d5dd}\u{1d5f7}\u{1d611}\u{1d62b}\u{1d645}\u{1d65f}\u{1d679}\u{1d693}\u{1f139}"),
    ('p', "\u{1d3e}\u{1d56}\u{209a}\u{2119}\u{24c5}\u{24df}\u{ff30}\u{ff50}\u{1d40f}\u{1d429}\u{1d443}\u{1d45d}\u{1d477}\u{1d491}\u{1d4ab}\u{1d4c5}\u{1d4df}\u{1d4f9}\u{1d513}\u{1d52d}\u{1d561}\u{1d57b}\u{1d595}\u{1d5af}\u{1d5c9}\u{1d5e3}\u{1d5fd}\u{1d617}\u{1d631}\u{1d64b}\u{1d665}\u{1d67f}\u{1d699}\u{1f13f}"),
    ('r', "\u{2b3}\u{1d3f}\u{1d63}\u{211b}\u{211c}\u{211d}\u{24c7}\u{24e1}\u{ff32}\u{ff52}\u{1d411}\u{1d42b}\u{1d445}\u{1d45f}\u{1d479}\u{1d493}\u{1d4c7}\u{1d4e1}\u{1d4fb}\u{1d52f}\u{1d563}\u{1d57d}\u{1d597}\u{1d5b1}\u{1d5cb}\u{1d5e5}\u{1d5ff}\u{1d619}\u{1d633}\u{1d64d}\u{1d667}\u{1d681}\u{1d69b}\u{1f12c}\u{1f141}"),
    ('s', "\u{17f}\u{2e2}\u{209b}\u{24c8}\u{24e2}\u{ff33}\u{ff53}\u{1d412}\u{1d42c}\u{1d446}\u{1d460}\u{1d47a}\u{1d494}\u{1d4ae}\u{1d4c8}\u{1d4e2}\u{1d4fc}\u{1d516}\u{1d530}\u{1d54a}\u{1d564}\u{1d57e}\u{1d598}\u{1d5b2}\u{1d5cc}\u{1d5e6}\u{1d600}\u{1d61a}\u{1d634}\u{1d64e}\u{1d668}\u{1d682}\u{1d69c}\u{1f142}"),
    ('t', "\u{1d40}\u{1d57}\u{209c}\u{24c9}\u{24e3}\u{ff34}\u{ff54}\u{1d413}\u{1d42d}\u{1d447}\u{1d461}\u{1d47b}\u{1d495}\u{1d4af}\u{1d4c9}\u{1d4e3}\u{1d4fd}\u{1d517}\u{1d531}\u{1d54b}\u{1d565}\u{1d57f}\u{1d599}\u{1d5b3}\u{1d5cd}\u{1d5e7}\u{1d601}\u{1d61b}\u{1d635}\u{1d64f}\u{1d669}\u{1d683}\u{1d69d}\u{1f143}"),
    ('v', "\u{1d5b}\u{1d65}\u{2164}\u{2174}\u{24cb}\u{24e5}\u{2c7d}\u{ff36}\u{ff56}\u{1d415}\u{1d42f}\u{1d449}\u{1d463}\u{1d47d}\u{1d497}\u{1d4b1}\u{1d4cb}\u{1d4e5}\u{1d4ff}\u{1d519}\u{1d533}\u{1d54d}\u{1d567}\u{1d581}\u{1d59b}\u{1d5b5}\u{1d5cf}\u{1d5e9}\u{1d603}\u{1d61d}\u{1d637}\u{1d651}\u{1d66b}\u{1d685}\u{1d69f}\u{1f145}"),
];

/// The ASCII character `c` reads as in this rule; any other character
/// stays as it is.
fn fold(c: char) -> char {
    if c.is_ascii() {
        return c.to_ascii_lowercase();
    }
    FOLDS.iter().find(|(_, from)| from.contains(c)).map_or(c, |&(to, _)| to)
}

/// Whether the text starts with a script address, also in full-width
/// letters or with invisible marks inside (`java\u{200b}script:`).
pub fn starts_script_url(text: &str) -> bool {
    let bare = drop_marks(text);
    let mut chars = bare.chars().map(fold).skip_while(|&c| is_space(c));
    // The word ends at the first character that is no letter; longer than
    // both schemes, it is neither.
    let mut word = String::new();
    let mut next = chars.next();
    while let Some(c) = next.filter(char::is_ascii_lowercase) {
        if word.len() > SCHEMES[0].len() {
            return false;
        }
        word.push(c);
        next = chars.next();
    }
    while next.is_some_and(is_space) {
        next = chars.next();
    }
    next == Some(':') && SCHEMES.contains(&word.as_str())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn script_addresses_as_python_reads_them() {
        for t in [
            "javascript:alert(1)",
            "  JavaScript : alert(1)",
            "java\u{200b}script:alert(1)",
            "ja\u{301}vascript:alert(1)",
            "\u{ff4a}\u{ff41}\u{ff56}\u{ff41}\u{ff53}\u{ff43}\u{ff52}\u{ff49}\u{ff50}\u{ff54}\u{ff1a}alert(1)",
            "vbscript:msgbox(1)",
            "VBScr\u{131}pt\u{a0}:msgbox(1)",
        ] {
            assert!(starts_script_url(t), "{t:?}");
        }
        for t in [
            "",
            "Java",
            "javascript",
            "javascripts: a list",
            "see javascript:void(0) in the docs",
            "https://example.com/?q=javascript:x",
            "j\u{e1}vascript:alert(1)",
            "bjavascript:x",
        ] {
            assert!(!starts_script_url(t), "{t:?}");
        }
    }
}
