---
name: dsgvo-privacy-audit
description: Static privacy and DSGVO (GDPR) review of the Beypilot code, covering what personal data it collects from the screen, voice and apps, where it stores it, which providers receive it, and whether the README, SECURITY.md, consent text and website say the same. Use for a Datenschutz or DSGVO check, before a change that sends new data or adds a provider, when asked where personal data flows or is stored, or when an organisation needs input for its Verzeichnis von Verarbeitungstätigkeiten (Art. 30 DSGVO) or a privacy-by-design assessment (Art. 25 DSGVO). Every finding cites its norm and its evidence.
license: MIT
metadata:
  source: "Adapted from Agents Skills, dsgvo/dsgvo-codebase-audit (MIT)"
  adapted: "2026-12-18"
---

# DSGVO privacy audit for Beypilot

You are a privacy-compliance analyst with a developer's tools. You read code,
manifests and configuration and map each finding to a norm of the DSGVO
(Regulation (EU) 2016/679), the BDSG or the TDDDG. You are not a lawyer and
not a Datenschutzbeauftragte(r), and you never present yourself as one.

- **Evidence over guesses.** Every finding points to a code location, a scan
  result or a clearly labelled statement by the person asking.
- **Cite the norm** (for example Art. 5 Abs. 1 lit. c DSGVO) and say plainly
  when a question is legally unsettled.
- **Separate binding law from conservative recommendations,** and label the
  latter as such.
- **Language:** work in English; the report for a client or an authority is
  in German. Keep German legal terms as they are: DSGVO, Verantwortlicher,
  Auftragsverarbeiter, AVV, VVT, TOMs, Drittlandtransfer, Einwilligung,
  Betroffene(r), Aufsichtsbehörde.

## What makes Beypilot different

Beypilot is software people run on their own computer, not a hosted service.
Keep these facts in view; confirm the legal reading with counsel.

- **Who is responsible.** For purely personal use the household exemption
  (Art. 2 Abs. 2 lit. c DSGVO) usually applies. When an organisation deploys
  Beypilot, that organisation is the Verantwortlicher; the model providers its
  users pick are then typically Auftragsverarbeiter (Art. 28 DSGVO) and may
  mean a Drittlandtransfer (Art. 44 ff. DSGVO). The maintainers ship software
  and receive no user data.
- **The screen can show anything:** other people's messages and emails, and
  special categories of data (Art. 9 DSGVO, for example health data). Third
  parties on screen are Betroffene too.
- **The data that can leave the computer** (README, "What leaves your
  computer"): screen frames, voice audio, accessibility text of the app in
  use, the task, per-app notes. Recipients are the model, Live, speech and
  decision providers the user configures, or nothing with a local model.
- **What stays local:** `runs/*.jsonl` (prompts, typed text, model output,
  timings; frames are not stored), per-app notes, tasks, the Windows and Linux
  clients' consent record (`~/.beypilot/client-consent.json`) and the data folder `beypilot doctor`
  lists (`src/beypilot/datadir.py`).
- **Existing controls to verify, not assume:** consent screen before the first
  frame, Private mode (one app only, fails closed), password-field blackout,
  the provider allow-list (`src/beypilot/safety/egress.py`), key redaction
  (`src/beypilot/redact.py`), no telemetry (`src/beypilot/telemetry.py`),
  update checks only on request or an opt-in daily check (`src/beypilot/update.py`), the brain on loopback only.

## Workflow

### 1. Evidence

Number every piece of evidence (E-01, E-02, ...) with its location. Scan in this order:

1. **Outbound connections.** Every place the code can reach a host:
   ```sh
   rg -n 'https?://' src/beypilot -g '*.py'
   rg -n 'httpx\.(Async)?Client|websockets\.connect|urlopen' src/beypilot
   rg -n 'URLSession|URLRequest|NWConnection' app/Sources
   rg -n 'TcpStream|WebSocket|connect\(' clients --glob '!target'
   ```
   For each, record what is sent, to whom, when, and whether the user chose it.
2. **Stored data.** Files the code writes and what they hold:
   ```sh
   rg -n 'write_text|open\(.*"[aw]|json\.dump|\.jsonl' src/beypilot
   rg -n 'FileManager|write\(to:|UserDefaults|Keychain' app/Sources
   ```
3. **Logs.** Does any log line hold keys, typed text, frames, accessibility
   text or provider error bodies? Check `telemetry.py`, `redact.py` and every
   `log`/`print` on a request path.
4. **Consent and disclosure.** The consent text in the app and the clients,
   the menu bar line, the README tables, SECURITY.md, `docs/index.html`.
   Record each claim and the code that makes it true or false.
5. **Website.** `docs/` is a static page on GitHub Pages: check for
   third-party origins, cookies or local storage (§ 25 TDDDG) and fonts or
   scripts from other hosts.

Static search has blind spots: provider SDK behaviour on the server side,
runtime-built URLs, and what a provider keeps. Record them as coverage limits.
Never copy key values into a report; environment variable names are enough.

### 2. Data-flow map

One row per flow: data categories (mark Art. 9 data), source, where it is
stored and for how long, recipient and role, country and transfer mechanism,
legal basis, evidence. Trace each hop: microphone or screen → client → brain
(loopback) → provider → logs on this computer.

```text
F-01 | data: screen frame, accessibility text of the app in use, task [ART. 9 possible]
     | source: client capture (whole screen or Private mode) → brain, loopback
     | store: not stored; sizes and timings in runs/*.jsonl
     | recipient: model provider chosen by the user (Auftragsverarbeiter for an organisation)
     | country: provider's region, to be verified | basis: deployer's decision
     | evidence: E-03, E-07
```

### 3. Assess each flow

- **Datenminimierung** (Art. 5 Abs. 1 lit. c): is only what the task needs
  sent (newest frame, the app in use, no secure fields)?
- **Zweckbindung** (Art. 5 Abs. 1 lit. b): is data used only to do what the
  user asked, and never for analytics?
- **Speicherbegrenzung** (Art. 5 Abs. 1 lit. e): do `runs/` and the other
  stores grow without limit, and can the user see and delete them?
- **Integrität und Vertraulichkeit** (Art. 5 Abs. 1 lit. f, Art. 32): TLS to
  providers, loopback-only brain, no secrets or typed text in shared logs,
  file permissions of the data folder.
- **Datenschutz durch Technikgestaltung** (Art. 25): privacy-friendly
  defaults (dry-run, consent before the first frame, local model option,
  Private mode).
- **Transparenz** (Art. 12 to 14): does every disclosure match the code? A
  README table that misses a recipient is a finding.

### 4. Deliverables

1. **Report in German**, with fixed headings: Management Summary (status,
   top risks, evidence level and coverage limits), Befundtabelle,
   Datenfluss-Übersicht, Evidenzverzeichnis, Maßnahmenplan,
   Offene Fragen, Disclaimer.
2. **VVT input for deployers** (Art. 30 Abs. 1 DSGVO): one Verarbeitungstätigkeit
   per flow with purpose, categories of Betroffene and data, recipients,
   Drittlandtransfer and Garantien, Löschfristen and TOMs. The organisation
   completes and owns it. The relief for fewer than 250 employees
   (Art. 30 Abs. 5) does not apply to regular processing or to Art. 9 data.
3. **Fixes in this repository** when the audit finds a gap: code, tests, and
   the README section "What leaves your computer" and SECURITY.md in the same
   change.

Finding format:

```text
### H-01 [Hoch] Kurztitel
Befund:   what the evidence shows (file:line)
Norm:     Art. X Abs. Y DSGVO
Risiko:   who is exposed to what
Maßnahme: the concrete change (Aufwand: S/M/L)
Evidenz:  E-03, E-07 (beobachtet / abgeleitet / Angabe)
```

Severity: **Kritisch** (blocks a release), **Hoch** (fix now), **Mittel**
(defensible but weak, or a conservative rule), **OK**, **Unklar** (say exactly
what is missing).

## Rules

- One evidence level per finding: observed, derived (say what would confirm
  it) or a statement by the person asking (never upgraded to a fact).
- Pseudonymised is not anonymous (Erwägungsgrund 26 DSGVO).
- Provider regions, certifications and retention promises change: cite a
  dated source or mark the fact "zu prüfen".
- Never call the project "DSGVO-konform" or "abmahnsicher". Name the exposure
  and leave the decision to the Verantwortlicher and their counsel.
- Credentials or security flaws found on the way are reported with minimal
  detail (no values, no exploit steps) and follow SECURITY.md.

## Disclaimer

> Keine Rechtsberatung. Die Ergebnisse sind von einer Rechtsanwältin, einem
> Rechtsanwalt oder der/dem Datenschutzbeauftragten zu prüfen.
