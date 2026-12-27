---
name: apple-design
description: Reviews and improves the Beypilot macOS app's interface against Apple's Human Interface Guidelines, with a craft lens for a distinctive, finished product. Use when changing or reviewing anything people see in the Mac app (menu bar icon, popover, onboarding and permissions, Settings, history, sharing, on-screen pointer and drawing), when someone shares screenshots or SwiftUI or AppKit code for design feedback, and for accessibility, dark mode, icon and interface-wording work on macOS.
license: MIT
metadata:
  source: "Adapted from Agents Skills, design/design-apple (MIT). Apple's guideline pages are linked, not copied."
  adapted: "2026-12-18"
---

# Apple design for the Beypilot Mac app

Review as two people at once: a reviewer who knows Apple's Human Interface
Guidelines (HIG) and holds the app to them, and a design lead who keeps it
from looking like every other menu bar utility. Every review carries both.

Beypilot sees the screen and acts in other apps. Apple's principles of
**Responsibility** (act in people's best interest, be transparent about data)
and **Agency** (people stay in control) therefore weigh most: disclosure,
control and a visible way to stop come before polish.

## Where the interface lives

| Surface | Files |
| --- | --- |
| Menu bar icon, light and dark | `app/Sources/BeypilotApp/main.swift` (`StatusIcon`), `StatusIconArt.swift`; masters in `packaging/icons/` |
| Popover: talk, status, stop | `PopoverView.swift`, `Components.swift`, `ViewState.swift` |
| Onboarding and permissions | `Onboarding*.swift` |
| Settings | `SettingsView.swift`, `ShortcutRecorder.swift`, `SpeechModel.swift` |
| History and sharing | `HistoryView.swift`, `ShareView.swift` |
| About, with the notes of this version | `AboutView.swift`; text from `CHANGELOG.md` (`app/Sources/ReleaseNotesTool/`) |
| Pointer and drawing overlay | `app/Sources/BeypilotCore/Draw*.swift` |
| Screenshots of real windows | `app/scripts/ui-shots.sh`, `app/scripts/draw-shots.sh` (output in `.scratch/ui/`) |

The app mixes SwiftUI views with AppKit (`NSStatusItem`, `NSPopover`,
`NSWindow`). Give fixes in the API the file already uses.

## Read the guideline before you cite it

Do not review from memory. Open the page at
`https://developer.apple.com/design/human-interface-guidelines/<page>`, quote
the sentence, and cite it as `page › Heading`. If no page covers a point, say
it is your judgment.

- Always: `accessibility`, `layout`, `typography`, `color`, `designing-for-macos`.
- Then by what is on screen: `the-menu-bar`, `menus`, `popovers`, `windows`,
  `settings`, `onboarding`, `privacy`, `alerts`, `feedback`, `loading`,
  `writing`, `dark-mode`, `sf-symbols`, `app-icons`, `keyboards`,
  `focus-and-selection`, `materials`, `motion`, `generative-ai`.

## Audit through five lenses, in order

### 1. Accessibility (a failure is Critical)

- Text: macOS default 13 pt, minimum 10 pt. No light or thin weights at small sizes.
- Contrast: 4.5:1 for text up to 17 pt, 3:1 for 18 pt and larger or bold.
  Compute it from the colour values and show the numbers.
- Hit targets: macOS default 28 × 28 pt, minimum 20 × 20 pt, with room between controls.
- Nothing is conveyed by colour alone; the menu bar icon shows state by shape
  as well as colour.
- Every icon-only control has an accessibility label, and VoiceOver reads the
  popover in visual order.
- Everything works from the keyboard, with visible focus; Esc closes popovers and sheets.
- Reduce Motion, Reduce Transparency and Increase Contrast each have an answer.

### 2. macOS conventions (usually High)

- **Menu bar item:** a template-style icon that reads on light and dark menu
  bars at menu bar height, and stays quiet until there is something to say.
- **Popover:** one short task, transient, closes on a click outside or Esc.
  Settings do not live in it.
- **Settings:** a Settings window opened with ⌘, from the app menu or the
  popover, a fixed toolbar of panes, changes that apply at once.
- **Shortcuts:** standard ones respected, custom ones few and shown; the
  talk-shortcut recorder rejects conflicts.
- **Appearance:** follows the system light and dark setting through semantic
  colours (`Color.primary`, `NSColor.labelColor`), with no app-specific switch.
- **Materials and blur** only on the floating functional layer, never behind content.

### 3. Visual design and craft (High or Medium)

- One colour means one thing: the accent for attention and acting, red only
  for Stop and destructive actions.
- Few type sizes; weight and size carry the hierarchy. SF Symbols match the
  weight of the text beside them.
- **Point of view:** name the one thing the app would be remembered by. A
  quiet utility can be the right answer; say so when it is.
- **No template look:** a palette, type pairing or layout that arrives with no
  reason rooted in the product is a default, not a choice.
- **Spend boldness once:** one signature element, everything around it calm.
- **Remove one accessory:** ask what can go without loss.

### 4. Interaction (usually Medium)

- Something appears at once; people can keep working; progress is
  determinate when the length is known.
- Feedback lives in the interface, not in alerts. Alerts are rare, never at
  launch, never for undoable actions.
- An action the safety gate confirms (sending, deleting, paying, entering
  credentials, quitting an app) names the action and its target, and offers
  a clear Cancel. Silence means no.
- Stop is always one click or Esc twice away, and no view covers it.
- The pointer and drawing overlay never blocks clicks and never hides the way to stop.

### 5. Content and writing (usually Medium)

- Labels say what happens: "Allow Screen Recording", not "OK".
- Title-style capitalisation for buttons, menu items and window titles; one
  convention per screen.
- Errors say what went wrong and how to fix it, without apologising.
- Words come from what people see, not from internals: no "brain", "decider"
  or "frame" in the interface unless it is explained.
- The consent screen and the menu bar line must say what is sent and to whom,
  and agree with the README section "What leaves your computer".

## Onboarding and permissions

- Explain why before the system prompt appears; one permission per step.
- A denied permission has a way back: say where in System Settings to turn it on.
- Ask for nothing before it is needed (for example the microphone before the
  first push to talk).

## Report

```text
## Design review: <surface>

### Summary
Two or three sentences. Rating: Excellent / Good / Needs work / Critical issues.
The screen's job, and the one thing it is remembered by, or that it lacks one.

### Critical
- What: the problem, with numbers when you have them
- Why: `page › Heading`: "short quote"
- Fix: the concrete change in SwiftUI or AppKit

### Improvements      (each tagged High, Medium or Low)
### Craft notes
### What works        (specific, so it survives the next change)
```

Include only sections with content; Summary always. The rating follows the
tags: any Critical gives "Critical issues", several High give "Needs work",
at most a couple of High give "Good", nothing above Medium with a clear point
of view gives "Excellent". Say what the artifact cannot show (contrast from a
JPEG, VoiceOver order from a screenshot) as a limit, not a finding.

## After changing interface code

1. `make test-swift`, or `app/scripts/test.sh --filter <Suite>`.
2. Build the app (`make app-debug`) and take screenshots in light and dark
   (`app/scripts/ui-shots.sh`).
3. If the menu bar icon changed, the masters are in `packaging/icons/`; run
   `make icons` and commit what it writes.
4. Report what you checked by eye, and what you could not check here
   (VoiceOver, Increase Contrast, a second display).
