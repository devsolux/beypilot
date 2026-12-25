import BeypilotClient
import BeypilotCore
import SwiftUI

/// Menu-bar popover: ask, pick a mode, watch the steps. Width 360.
///
/// The microphone is the one strong element; the rest stays quiet around it.
/// Status and Stop sit in the header, which never scrolls, so a long task
/// cannot push Stop out of sight.
struct PopoverView: View {
    @ObservedObject var state: AppState
    /// Opens Settings, on the pane named (nil: the last one used).
    var openSettings: (SettingsView.Pane?) -> Void = { _ in }
    var openHistory: () -> Void = {}
    /// The tallest the box may be on the screen it opens on
    /// (`CommandBox.maxHeight`); nil for previews and `--shot` renders.
    var maximumHeight: CGFloat?
    @ViewState private var activityHeight: CGFloat = 0
    @FocusState var askFocused: Bool

    /// The controller for the popover or the floating window. AppKit places
    /// the popover from the view's size when the controller is attached, so
    /// the measured size is set first: a size that changed after placing
    /// pushed the box past the screen edge or under the menu bar (#854, #1007).
    func makeController() -> NSHostingController<PopoverView> {
        let host = NSHostingController(rootView: self)
        host.sizingOptions = [.preferredContentSize]
        host.view.setFrameSize(host.preferredContentSize)
        return host
    }

    var body: some View {
        VStack(spacing: 0) {
            header.padding(.horizontal, 14).padding(.top, 12).padding(.bottom, 10)
            if let note = state.brainNote, state.status != .connected {
                brainProblem(note).padding(.horizontal, 14).padding(.bottom, 10)
            }
            if state.status == .connected {
                sending.padding(.horizontal, 14).padding(.bottom, 10)
            }
            if let offer = state.modelOffer {
                modelOffer(offer).padding(.horizontal, 14).padding(.bottom, 10)
            }
            askField.padding(.horizontal, 14)
            talkHint.padding(.horizontal, 14).padding(.top, 8)
            if let note = state.talkMovedNote ?? state.shortcutNote {
                shortcutNotice(note, dismissable: state.talkMovedNote != nil).padding(.horizontal, 14).padding(.top, 6)
            }
            mode.padding(.horizontal, 14).padding(.top, 14).padding(.bottom, 14)
            if maximumHeight != nil {
                // Its natural height until the screen runs out; then only the
                // answer, the steps and Recent scroll, and the controls stay.
                ScrollView {
                    activity.onGeometryChange(for: CGFloat.self, of: { $0.size.height }) { activityHeight = $0 }
                }
                .frame(idealHeight: activityHeight, maxHeight: activityHeight)
                .scrollBounceBehavior(.basedOnSize)
            } else {
                activity
            }
            Divider().overlay(P.hairline)
            footer.padding(.horizontal, 6).padding(.vertical, 6)
        }
        .frame(width: 360)
        .frame(maxHeight: maximumHeight)
        .fixedSize(horizontal: false, vertical: true)
        .background(P.surface.opacity(Theme.Accessibility.reduceTransparency ? 1 : 0))
        .shownInAppLanguage(state)
    }

    private var activity: some View {
        VStack(spacing: 0) {
            if let a = state.answer {
                Divider().overlay(P.hairline)
                answerCard(a).padding(14)
            }
            if let t = state.current {
                Divider().overlay(P.hairline)
                now(t).padding(14)
            }
            Divider().overlay(P.hairline)
            recent.padding(14)
        }
    }

    var statusText: (Message, Color) {
        switch state.status {
        case .off: return (Message("Not connected"), P.ink3)
        case .connecting: return (Message("Connecting"), P.hold)
        case .unreachable: return (Message("Not reachable"), P.cutaway)
        case .connected:
            let s = state.menuBarActivity.displayLabel
            return s == .idle ? (Message("Ready"), P.landed) : (s.word, s.dot)
        }
    }

    /// Why the brain is not there, in plain words, with a retry.
    func brainProblem(_ note: Message) -> some View {
        let failed: Bool = { if case .unreachable = state.status { return true }; return false }()
        return HStack(alignment: .top, spacing: 8) {
            if failed {
                Image(systemName: "exclamationmark.triangle.fill").font(.system(size: 12)).foregroundStyle(P.cutawayText)
            } else {
                ProgressView().controlSize(.mini)
            }
            Text(note).font(T.callout).foregroundStyle(P.ink2).fixedSize(horizontal: false, vertical: true)
                .textSelection(.enabled)
            Spacer(minLength: 0)
            if failed { Button(L("Retry")) { state.connect() }.buttonStyle(LinkButton()) }
        }
        .accessibilityElement(children: .combine)
    }

    /// The selected model cannot do real work (the Demo model, or no key):
    /// say so plainly and offer one click to a model that can.
    func modelOffer(_ offer: ModelChoice.Offer) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(alignment: .top, spacing: 8) {
                Image(systemName: "exclamationmark.triangle.fill").font(.system(size: 12)).foregroundStyle(P.holdText)
                Text(offer.note).font(T.callout).foregroundStyle(P.ink).fixedSize(horizontal: false, vertical: true)
                Spacer(minLength: 0)
            }
            .accessibilityElement(children: .combine)
            HStack(spacing: 10) {
                Button(offer.title.text) { if !state.acceptModelOffer() { openSettings(.models) } }.buttonStyle(PrimaryButton())
                if offer.provider != nil {
                    Button(L("Other models")) { openSettings(.models) }.buttonStyle(LinkButton())
                }
            }
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .popoverCard()
        .onAppear { if state.chatgptSignIn == .unchecked { state.checkChatGPTPlan() } }
    }

    /// What streams, and to whom, while connected.
    var sending: some View {
        HStack(alignment: .firstTextBaseline, spacing: 6) {
            Image(systemName: "eye").font(.system(size: 11)).accessibilityHidden(true)
            Text(state.sendingText).font(T.callout).lineLimit(2)
            Spacer(minLength: 0)
        }
        .foregroundStyle(P.ink2)
        .accessibilityElement(children: .combine)
    }

    var header: some View {
        HStack(spacing: 8) {
            DropMark(size: 18)
            Text("Beypilot").font(T.title).foregroundStyle(P.ink)
            Spacer()
            HStack(spacing: 5) {
                Circle().fill(statusText.1).frame(width: 7, height: 7)
                Text(statusText.0).font(T.callout).foregroundStyle(P.ink2)
            }
            .accessibilityElement(children: .combine)
            if state.current != nil { stopButton }
        }
        .frame(height: 28)
    }

    /// Red is for stopping only. In the header, so it is always one click away.
    var stopButton: some View {
        Button { state.stop() } label: {
            Label(L("Stop"), systemImage: "stop.fill").labelStyle(.titleAndIcon)
                .font(T.label).foregroundStyle(P.cutawayText)
                .padding(.horizontal, 10).frame(height: 28)
                .background(Capsule().fill(P.cutaway.opacity(0.14)))
                .contentShape(Capsule())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(L("Stop task"))
        .help(L("Esc twice, always on"))
    }

    var askField: some View {
        HStack(spacing: 10) {
            Button { state.listening ? state.stopListening() : state.startListening() } label: {
                Image(systemName: state.listening ? "waveform" : "mic.fill").font(.system(size: 14, weight: .semibold))
                    .symbolEffect(.variableColor.iterative, isActive: state.listening && !Theme.Motion.reduce)
                    .foregroundStyle(.white)
                    .frame(width: 32, height: 32)
                    .background(Circle().fill(P.action))
                    .contentShape(Circle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel(state.listening ? L("Stop listening") : L("Talk"))
            .help(L("Talk: hold {shortcut}", ["shortcut": .message(state.companion.talk.shown)]))
            TextField(L("Ask Beypilot to do something"), text: $state.draft,
                      prompt: Text(L("Ask Beypilot to do something")).foregroundStyle(P.ink3))
                .textFieldStyle(.plain)
                .font(.system(size: 14))
                .foregroundStyle(P.ink)
                .focused($askFocused)
                .onSubmit { state.ask(state.draft) }
                .help(L("Instant commands need no model: {commands}",
                        ["commands": .commas(Beypilot.instantExamples.map { .text($0) })]))
            if canSend {
                Button { state.ask(state.draft) } label: {
                    Image(systemName: "arrow.up").font(.system(size: 12, weight: .bold)).foregroundStyle(P.accentText)
                        .frame(width: 28, height: 28)
                        .background(Circle().fill(P.canopySoft))
                        .contentShape(Circle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel(L("Send the request"))
                .help(L("Send the request"))
                .transition(.opacity)
            }
        }
        .padding(.leading, 6)
        .padding(.trailing, 8)
        .frame(height: 44)
        .background(Capsule().fill(P.card))
        .overlay(Capsule().strokeBorder(askFocused ? P.canopy : P.hairlineStrong, lineWidth: askFocused ? 2 : 1))
        .animation(Theme.Motion.snappy, value: canSend)
    }

    private var canSend: Bool { !state.draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }

    /// The talk shortcut, in words, right under the field (users asked for a
    /// shortcut that already existed). One sentence with the keycap in it: the
    /// words around the key stand in a different order in each language.
    var talkHint: some View {
        HStack(spacing: 6) {
            let parts = Message.split("Hold {keys} to talk from any app", at: "keys")
            if !parts.before.isEmpty { Text(parts.before).font(T.callout).foregroundStyle(P.ink2) }
            Keycap(text: state.companion.talk.shown.text)
            if !parts.after.isEmpty { Text(parts.after).font(T.callout).foregroundStyle(P.ink2) }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.leading, 6)
        .accessibilityElement(children: .combine)
        .accessibilityLabel(L("Talk shortcut: hold {keys}, from any app", ["keys": .message(state.companion.talk.words)]))
    }

    /// Under the talk hint: the shortcut was changed for this Mac, or the
    /// chosen one is held by macOS or another app (also in Settings > Shortcuts).
    func shortcutNotice(_ note: Message, dismissable: Bool) -> some View {
        HStack(alignment: .top, spacing: 6) {
            Image(systemName: "keyboard").font(.system(size: 11)).foregroundStyle(P.holdText)
            Text(note).font(T.caption).foregroundStyle(P.ink2).fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 0)
            if dismissable {
                Button(L("OK")) { state.talkMovedNote = nil }.buttonStyle(LinkButton())
            } else {
                Button(L("Change")) { openSettings(.shortcuts) }.buttonStyle(LinkButton())
            }
        }
    }

    /// Live: always-on voice + screen session (README: Live mode).
    var liveToggle: some View {
        HStack(spacing: 8) {
            VStack(alignment: .leading, spacing: 1) {
                Text(L("Live")).font(T.headline).foregroundStyle(P.ink)
                Text(state.live ? (state.liveDetail ?? Message("Listening and watching")) : Message("Talk while it watches and acts"))
                    .font(T.callout).foregroundStyle(P.ink2).lineLimit(1)
            }
            Spacer()
            Toggle("", isOn: Binding(get: { state.live }, set: { state.setLive($0) }))
                .toggleStyle(.switch).controlSize(.small).labelsHidden().tint(P.action)
                .accessibilityLabel(L("Live mode"))
        }
    }

    var mode: some View {
        VStack(alignment: .leading, spacing: 8) {
            ModeSegments(mode: $state.mode, driveAllowed: state.driveConsent)
            Text(BrainLaunch.provider(named: state.provider).scripted && state.mode != .guide
                 ? Message("The Demo model always runs as a dry run (or Guide): it plans and clicks nothing.")
                 : state.mode.note).font(T.callout).foregroundStyle(P.ink2)
                .fixedSize(horizontal: false, vertical: true)
                .animation(Theme.Motion.snappy, value: state.mode)
            liveToggle.padding(.top, 6)
        }
    }

    /// The latest answer in words: copy it, or type it into the field you were in.
    func answerCard(_ answer: Message) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                SectionHeader(text: state.answerIsProblem ? L("What happened") : L("Answer"))
                Button(L("Dismiss")) { state.answer = nil }.buttonStyle(LinkButton())
            }
            // The whole answer: this part of the box scrolls when the screen runs out.
            Text(answer).font(T.body).foregroundStyle(P.ink).lineLimit(maximumHeight == nil ? 6 : nil).textSelection(.enabled)
                .fixedSize(horizontal: false, vertical: true)
                .frame(maxWidth: .infinity, alignment: .leading)
                .environment(\.layoutDirection, .of(answer.text))
            HStack(spacing: 8) {
                Button(L("Copy")) { state.copyAnswer() }.buttonStyle(SecondaryButton())
                if !state.answerIsProblem {  // an error is for reading, never for typing into an app
                    Button(L("Insert")) { state.insertAnswer() }.buttonStyle(SecondaryButton())
                        .help(L("Types the answer into the field you were in, through the safety checks, in the current mode."))
                } else {
                    Button(L("Copy a report")) { state.copyReport() }.buttonStyle(SecondaryButton())
                        .help(DiagnosticReport.contents.text)
                }
                Spacer()
                if let note = state.answerNote { Text(note).font(T.caption).foregroundStyle(P.ink2) }
            }
        }
        .padding(12)
        .popoverCard()
    }

    func now(_ t: TaskRecord) -> some View {
        TimelineView(.periodic(from: .now, by: 0.25)) { ctx in
            VStack(alignment: .leading, spacing: 8) {
                SectionHeader(text: L("Now", context: "section"))
                VStack(alignment: .leading, spacing: 6) {
                    HStack {
                        Text(t.title).font(T.headline).foregroundStyle(P.ink).lineLimit(1).help(t.title)
                        Spacer()
                        Text(elapsed(t.duration)).font(T.mono.monospacedDigit()).foregroundStyle(P.ink2)
                    }
                    ForEach(t.steps) { s in
                        stepRow(s, time: ctx.date.timeIntervalSinceReferenceDate)
                            .transition(.move(edge: .top).combined(with: .opacity))
                    }
                }
                .padding(12)
                .popoverCard()
                .animation(Theme.Motion.soft, value: t.steps)
            }
        }
    }

    func stepRow(_ s: Step, time: Double) -> some View {
        HStack(spacing: 8) {
            StepGlyph(status: s.status, time: time)
            Text(s.shownText).font(s.status == .active || s.status == .waiting ? T.headline : T.body)
                .foregroundStyle(s.status == .todo ? P.ink3 : P.ink).lineLimit(1).help(s.shownText.text)
            Spacer()
            if s.status == .waiting {
                Text(L("in {n} s", ["n": .int(state.countdown)])).font(T.monoStrong).foregroundStyle(P.holdText)
            } else if s.totalMs > 0 {
                Text(formatSeconds(s.totalMs / 1000, places: 1)).font(T.mono.monospacedDigit()).foregroundStyle(P.ink3)
            }
        }
        .frame(height: 24)
        .accessibilityElement(children: .combine)
        .accessibilityValue(L("{state}, {n} seconds",
                              ["state": .message(s.status.word), "n": .decimal(s.totalMs / 1000, places: 1)]))
    }

    var recent: some View {
        VStack(alignment: .leading, spacing: 6) {
            SectionHeader(text: L("Recent"))
            if state.recent.isEmpty {
                Text(L("Nothing yet. Ask for something above.")).font(T.callout).foregroundStyle(P.ink2).frame(height: 26)
            }
            ForEach(state.recent) { t in
                HStack(spacing: 8) {
                    StepGlyph(status: t.landed ? .done : .failed)
                    Text(t.title).font(T.body).foregroundStyle(P.ink).lineLimit(1).truncationMode(.middle).help(t.title)
                    Spacer()
                    Text(formatDuration(t.duration)).font(T.mono.monospacedDigit()).foregroundStyle(P.ink3)
                    Text(ago(t.started)).font(T.caption).foregroundStyle(P.ink3).lineLimit(1).fixedSize()
                        .frame(minWidth: 34, alignment: .trailing)
                }
                .frame(height: 26)
                .accessibilityElement(children: .combine)
            }
        }
    }

    var footer: some View {
        HStack(spacing: 2) {
            Button(action: openHistory) { Label(L("History"), systemImage: "clock.arrow.circlepath") }
            Button { openSettings(nil) } label: { Label(L("Settings…"), systemImage: "gearshape") }
            Spacer()
            Button { NSApp.terminate(nil) } label: { Label(L("Quit"), systemImage: "power") }
        }
        .labelStyle(.titleAndIcon)
        .buttonStyle(BarButton())
    }

    func elapsed(_ s: Double) -> String {
        Duration.seconds(Int(s)).formatted(.time(pattern: .minuteSecond).locale(UIText.locale))
    }

    func ago(_ d: Date) -> String {
        let s = Date().timeIntervalSince(d)
        if s < 3600 { return L("{n} m", ["n": .int(max(1, Int(s / 60)))]) }
        if s < 86400 { return L("{n} h", ["n": .int(Int(s / 3600))]) }
        return d.formatted(Date.FormatStyle(locale: UIText.locale).weekday(.abbreviated))
    }
}

private extension View {
    /// A group in the box: a tint, so the popover's own material keeps showing.
    func popoverCard() -> some View {
        background(RoundedRectangle(cornerRadius: Theme.Radius.group, style: .continuous).fill(P.card))
    }
}
