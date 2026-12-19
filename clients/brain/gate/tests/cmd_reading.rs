//! cmd's reading of typed text in the Windows deny check, against the Python
//! gate: every case of fixtures/cmd_reading.json (written by hand, checked
//! against Python by tests/test_gate_cmd_reading.py) gets the same reading,
//! character for character, and the same verdict.

use std::path::PathBuf;

use beypilot_gate::cmd_reading::windows_cmd_reading;
use beypilot_gate::deny::windows_deny_text;
use serde_json::Value;

#[test]
fn every_case_reads_and_denies_as_python_does() {
    let path = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/fixtures/cmd_reading.json");
    let doc: Value = serde_json::from_str(&std::fs::read_to_string(path).expect("fixture")).expect("json");
    let cases = doc["cases"].as_array().expect("cases");
    assert!(cases.len() >= 40);
    let mut bad = Vec::new();
    for case in cases {
        let text = case["text"].as_str().expect("text");
        let reading = case["reading"].as_str().map(str::to_string);
        let deny = case["deny"].as_bool().expect("deny");
        let got = (windows_cmd_reading(text), windows_deny_text(text));
        if got != (reading.clone(), deny) {
            bad.push(format!("{text:?}: want {reading:?} {deny}, got {:?} {}", got.0, got.1));
        }
    }
    assert!(bad.is_empty(), "{} cases differ:\n{}", bad.len(), bad.join("\n"));
}
