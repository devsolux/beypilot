import BeypilotClient
import BeypilotCore
import SwiftUI

/// Step 3, Voice: the talk shortcut, then speech to text. The on-device
/// models are the installer from Settings > Voice (`SpeechModels`): size,
/// installed state, the recommended default, download progress and Cancel.
/// Nothing downloads until the user picks a model, and nothing is bundled in
/// the DMG; every file is checked against its SHA-256 by the brain before it
/// counts. Continuing with no model is fine: speech then goes to the cloud,
/// or the user types instead.
extension OnboardingView {
    @ViewBuilder var voiceStep: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(spacing: 10) {
                let hold = Message.split("Hold {keys} to talk, in any app.", at: "keys")
                if !hold.before.isEmpty { holdText(hold.before) }
                if state.companion.talk == .defaultTalk {
                    HStack(spacing: 10) {
                        OBKeycap(text: L("⌃ control", context: "keycap"))
                        Text(verbatim: "+").font(.title3).foregroundStyle(OB.ink2)
                        OBKeycap(text: L("space", context: "keycap"))
                    }
                    .leftToRight()  // in the order the keys are pressed and written everywhere
                } else {
                    OBKeycap(text: state.companion.talk.shown.text)
                }
                if !hold.after.isEmpty { holdText(hold.after) }
            }
            .accessibilityElement(children: .ignore)
            .obLabel(L("Hold {keys} to talk, in any app. Change it in Settings > Shortcuts.", ["keys": .message(state.companion.talk.words)]))

            speechModelList

            OBSwitch(title: L("Also speak replies"),
                     detail: L("Off by default. Answers are always written on screen; this reads them out loud too."),
                     isOn: $state.voiceOn, hint: L("Turns spoken replies on or off. Answers stay written on screen either way."))
            if state.voiceOn {
                HStack(spacing: 12) {
                    OBSegments(label: L("Reply voice"), options: [(SpeechSettings.Engine.system, L("On this Mac")), (.openai, "OpenAI")],
                               selection: Binding(get: { state.voiceEngine }, set: { e in
                                   state.voiceEngine = e
                                   state.voiceName = ""
                               }))
                    Button { state.playTestReply() } label: {
                        Label(L("Play a test reply"), systemImage: "speaker.wave.2.fill").labelStyle(.titleAndIcon)
                    }
                    .buttonStyle(OBSecondaryButton())
                    .obControl(L("Play a test reply"), hint: L("Speaks one sample line in the chosen voice. No microphone needed."))
                }
                Text(voiceNote).font(.callout).foregroundStyle(OB.ink2).fixedSize(horizontal: false, vertical: true)
            }
        }
        .onAppear { if !isStatic { speech.refresh() } }
    }

    private func holdText(_ s: String) -> some View {
        Text(s).font(.system(.title3, weight: .semibold)).foregroundStyle(OB.ink)
    }

    var voiceNote: Message {
        if state.voiceEngine == .system { return Message("Spoken on this Mac. Nothing leaves it.") }
        return state.keyIsSaved("OPENAI_API_KEY")
            ? Message("Each reply's text goes to OpenAI.") : Message("Needs an OpenAI key. Until then it speaks on this Mac.")
    }

    // MARK: Speech to text

    @ViewBuilder var speechModelList: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(L("Speech to text")).font(.system(.headline)).foregroundStyle(OB.ink)
                .obLabel(L("Speech to text")).accessibilityAddTraits(.isHeader)
            if !speech.available {
                Text(L("On-device speech needs Python 3.13 or 3.14 in this brain. You can still use the cloud, or set it up later in Settings > Voice."))
                    .font(.callout).foregroundStyle(OB.ink2).fixedSize(horizontal: false, vertical: true)
            } else if speech.needsRuntime {
                Text(L("On-device speech is not part of this brain. Beypilot.dmg includes it. You can still use the cloud."))
                    .font(.callout).foregroundStyle(OB.ink2).fixedSize(horizontal: false, vertical: true)
            }
            VStack(spacing: 0) {
                ForEach(Array(LocalSpeechModel.all.enumerated()), id: \.element.id) { i, m in
                    if i > 0 { Rectangle().fill(OB.line).frame(height: 1).padding(.leading, 14) }
                    speechRow(m)
                }
                Rectangle().fill(OB.line).frame(height: 1).padding(.leading, 14)
                cloudRow
            }
            .background(RoundedRectangle(cornerRadius: 14).fill(OB.card))
            .overlay(RoundedRectangle(cornerRadius: 14).stroke(OB.line, lineWidth: 1))
            Text(speechNote).font(.callout).foregroundStyle(OB.ink2).fixedSize(horizontal: false, vertical: true)
        }
    }

    var speechNote: Message {
        state.speechModel.isEmpty
            ? Message("Nothing downloads until you pick a model. You can continue without one and pick it later in Settings > Voice.")
            : Message("Your voice stays on this Mac, so Live mode stays off. The text of what you say still goes to your model.")
    }

    func speechRow(_ m: LocalSpeechModel) -> some View {
        let s = speech.state(m.id)
        let inUse = state.speechModel == m.id && s == .ready
        return HStack(spacing: 12) {
            Image(systemName: inUse ? "checkmark.circle.fill" : "waveform")
                .font(.system(size: 15, weight: .semibold))
                .foregroundStyle(inUse ? OB.accentText : OB.ink2)
                .frame(width: 22).accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 2) {
                HStack(spacing: 6) {
                    Text(m.name).font(.system(.body, weight: .semibold)).foregroundStyle(OB.ink)
                    Text(m.isDefault ? L("Recommended · {size}", ["size": .text(m.size)]) : m.size).font(.callout).foregroundStyle(OB.ink2)
                }
                if case .downloading(let p) = s {
                    HStack(spacing: 8) {
                        OBProgressBar(value: p).frame(width: 180)
                        Text(L("Downloading {percent}", ["percent": .text(formatPercent(p))])).font(.callout.monospacedDigit()).foregroundStyle(OB.ink2)
                    }
                } else if case .failed(let why) = s {
                    Text(why).font(.callout).foregroundStyle(OB.ink).fixedSize(horizontal: false, vertical: true)
                } else {
                    Text(m.note).font(.callout).foregroundStyle(OB.ink2).lineLimit(1)
                }
            }
            .accessibilityElement(children: .combine)
            Spacer(minLength: 8)
            speechAction(m, s, inUse: inUse)
        }
        .padding(.horizontal, 12).padding(.vertical, 8)
        .accessibilityElement(children: .contain)
    }

    @ViewBuilder func speechAction(_ m: LocalSpeechModel, _ s: SpeechModelState, inUse: Bool) -> some View {
        switch s {
        case .checking, .unavailable:
            if speech.available && !speech.needsRuntime && !isStatic { ProgressView().controlSize(.small) }
        case .missing, .failed:
            Button(s == .missing ? L("Download") : L("Try again")) { download(m) }
                .buttonStyle(OBSecondaryButton())
                .disabled(speech.working != nil || speech.needsRuntime || !speech.available)
                .obControl(L("Download {model}", ["model": .text(m.name)]),
                           hint: L("Downloads {size} once from Hugging Face, checks every file, then keeps your voice on this Mac", ["size": .text(m.size)]))
        case .downloading:
            Button(L("Cancel")) { speech.cancel() }
                .buttonStyle(OBSecondaryButton())
                .obControl(L("Cancel download"), hint: L("Stops the {model} download. Nothing half-downloaded is kept.", ["model": .text(m.name)]))
        case .ready:
            if inUse {
                OBStatusTag(on: true, onText: L("In use")).obLabel(L("{model}: in use", ["model": .text(m.name)]))
            } else {
                Button(L("Use")) { state.speechModel = m.id }
                    .buttonStyle(OBSecondaryButton())
                    .obControl(L("Use {model}", ["model": .text(m.name)]), hint: L("Already on this Mac. Turns your speech into text here."))
            }
        }
    }

    func download(_ m: LocalSpeechModel) {
        speech.install(m.id) { [state] in state.speechModel = m.id }
    }

    var cloudRow: some View {
        let on = state.speechModel.isEmpty
        return HStack(spacing: 12) {
            Image(systemName: on ? "checkmark.circle.fill" : "cloud")
                .font(.system(size: 15, weight: .semibold)).foregroundStyle(on ? OB.accentText : OB.ink2)
                .frame(width: 22).accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 2) {
                Text(L("Cloud")).font(.system(.body, weight: .semibold)).foregroundStyle(OB.ink)
                Text(L("No download. Your voice goes with your request, to the companies you agreed to."))
                    .font(.callout).foregroundStyle(OB.ink2).fixedSize(horizontal: false, vertical: true)
            }
            .accessibilityElement(children: .combine)
            Spacer(minLength: 8)
            if on {
                OBStatusTag(on: true, onText: L("In use")).obLabel(L("Cloud speech to text: in use"))
            } else {
                Button(L("Use")) { state.speechModel = "" }
                    .buttonStyle(OBSecondaryButton())
                    .obControl(L("Use cloud speech to text"), hint: L("Sends your voice with your request instead of keeping it on this Mac"))
            }
        }
        .padding(.horizontal, 12).padding(.vertical, 8)
    }
}

/// A thin progress bar drawn in SwiftUI (so it also renders to PNG).
struct OBProgressBar: View {
    let value: Double
    var body: some View {
        GeometryReader { g in
            ZStack(alignment: .leading) {
                Capsule().fill(OB.line)
                Capsule().fill(OB.action).frame(width: g.size.width * min(1, max(0, value)))
            }
        }
        .frame(height: 6)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(L("Download progress"))
        .accessibilityValue(formatPercent(value))
    }
}
