import AppKit
import BeypilotClient
import BeypilotCore
import SwiftUI

/// About Beypilot: icon, name and version, then what is new in this version.
/// Everything comes from the app itself; opening it asks no server.
struct AboutView: View {
    static let width: CGFloat = 480

    @ObservedObject var state: AppState
    let notes: ReleaseNotes?

    var body: some View {
        AboutLayout {
            VStack(alignment: .leading, spacing: 14) {
                HStack(spacing: 14) {
                    Image(nsImage: NSApplication.shared.applicationIconImage).resizable()
                        .frame(width: 64, height: 64).accessibilityHidden(true)
                    VStack(alignment: .leading, spacing: 3) {
                        Text("Beypilot").font(T.display).foregroundStyle(P.ink).accessibilityAddTraits(.isHeader)
                        Text(L("Version {version}", ["version": .code(Beypilot.version)])).font(T.body).foregroundStyle(P.ink2)
                        Text(L("Copyright (c) DevSolux (www.devsolux.com). MIT License.")).font(T.caption).foregroundStyle(P.ink2)
                    }
                    .textSelection(.enabled)
                }
                Divider()
                HStack(alignment: .firstTextBaseline) {
                    Text(L("What's New")).font(T.title).foregroundStyle(P.ink).accessibilityAddTraits(.isHeader)
                    Spacer()
                    if let date = notes?.dateText(locale: UIText.locale) {
                        Text(date).font(T.callout).foregroundStyle(P.ink2)
                    }
                }
            }
            NotesPanel(notes: notes)
        }
        .padding(20)
        .frame(width: Self.width)
        .shownInAppLanguage(state)
    }
}

/// The product details, then the notes panel. The panel is 450 points high
/// whatever it holds; only a window that has no room for that makes it smaller.
struct AboutLayout: Layout {
    static let panelHeight: CGFloat = 450
    static let spacing: CGFloat = 10

    private func details(_ width: CGFloat?, _ subviews: Subviews) -> CGFloat {
        subviews[0].sizeThatFits(ProposedViewSize(width: width, height: nil)).height.rounded(.up)
    }

    private func panel(_ height: CGFloat?, details: CGFloat) -> CGFloat {
        max(0, min(Self.panelHeight, (height ?? .infinity) - details - Self.spacing))
    }

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let details = details(proposal.width, subviews)
        return CGSize(width: proposal.width ?? AboutView.width, height: details + Self.spacing + panel(proposal.height, details: details))
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        let details = details(bounds.width, subviews)
        subviews[0].place(at: bounds.origin, proposal: ProposedViewSize(width: bounds.width, height: details))
        subviews[1].place(at: CGPoint(x: bounds.minX, y: bounds.minY + details + Self.spacing),
                          proposal: ProposedViewSize(width: bounds.width, height: panel(bounds.height, details: details)))
    }
}

/// The notes in their own scroll area, or the sentence that there are none.
struct NotesPanel: View {
    let notes: ReleaseNotes?
    @ViewState private var focused = false
    @Environment(\.locale) private var locale  // drawn again in a new language

    var body: some View {
        let shape = RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous)
        Group {
            if let notes {
                NotesText(notes: notes, label: L("What's New"), focused: $focused)
            } else {
                Text(L("No release notes available for this version.")).font(T.body).foregroundStyle(P.ink2)
                    .multilineTextAlignment(.center).padding(20)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(P.card)
        .clipShape(shape)
        .overlay {
            shape.strokeBorder(focused ? Color(nsColor: .keyboardFocusIndicatorColor) : P.hairlineStrong, lineWidth: focused ? 2 : 1)
                .allowsHitTesting(false)
        }
    }
}

/// The notes as read-only text. The system's text view brings the wheel, the
/// keys, selection and VoiceOver. The text is laid out once, not on each scroll.
struct NotesText: NSViewRepresentable {
    let notes: ReleaseNotes
    let label: String
    @Binding var focused: Bool

    func makeNSView(context: Context) -> NSScrollView {
        // TextKit 1 knows the whole height, so the last line is always reached.
        let text = NotesTextView(usingTextLayoutManager: false)
        text.isEditable = false
        text.drawsBackground = false
        text.textContainerInset = NSSize(width: 10, height: 12)
        text.isVerticallyResizable = true
        text.isHorizontallyResizable = false
        text.autoresizingMask = [.width]
        text.maxSize = NSSize(width: CGFloat.greatestFiniteMagnitude, height: .greatestFiniteMagnitude)
        text.textContainer?.widthTracksTextView = true  // long lines wrap, nothing scrolls sideways
        text.focusChanged = { focused = $0 }
        let scroll = NSScrollView()
        scroll.drawsBackground = false
        scroll.hasVerticalScroller = true
        scroll.autohidesScrollers = true
        scroll.documentView = text
        // Only now: text that grows outside a scroll view grows upwards, above its start.
        text.textStorage?.setAttributedString(Self.text(of: notes))
        text.rewind()
        return scroll
    }

    func updateNSView(_ scroll: NSScrollView, context: Context) {
        scroll.documentView?.setAccessibilityLabel(label)
    }

    // MARK: Text

    private static let indent: CGFloat = 18

    static func text(of notes: ReleaseNotes) -> NSAttributedString {
        let out = NSMutableAttributedString()
        for (i, block) in notes.blocks.enumerated() {
            if i > 0 { out.append(NSAttributedString(string: "\n", attributes: out.attributes(at: out.length - 1, effectiveRange: nil))) }
            out.append(text(of: block, first: i == 0))
        }
        return out
    }

    private static func text(of block: ReleaseNotes.Block, first: Bool) -> NSAttributedString {
        let out = NSMutableAttributedString()
        if let marker = block.marker { out.append(NSAttributedString(string: marker + "\t", attributes: [.font: font([])])) }
        for span in block.spans {
            var look: [NSAttributedString.Key: Any] = [.font: font(span.styles, heading: block.kind == .heading, code: block.kind == .code)]
            if span.styles.contains(.strikethrough) { look[.strikethroughStyle] = NSUnderlineStyle.single.rawValue }
            // A line break inside a paragraph keeps the paragraph's indent.
            let words = block.kind == .code ? span.text : span.text.replacingOccurrences(of: "\n", with: "\u{2028}")
            out.append(NSAttributedString(string: words, attributes: look))
        }
        let style = NSMutableParagraphStyle()
        let edge = CGFloat(block.depth) * indent
        style.alignment = .left
        style.headIndent = edge
        style.firstLineHeadIndent = block.marker == nil ? edge : edge - indent
        style.tabStops = [NSTextTab(textAlignment: .left, location: edge)]
        style.lineSpacing = 2
        style.paragraphSpacingBefore = block.kind == .heading && !first ? 10 : 0
        let all = NSRange(location: 0, length: out.length)
        out.addAttributes([.foregroundColor: NSColor(P.ink), .paragraphStyle: style.copy()], range: all)
        style.paragraphSpacing = 6  // after the block, so not between the lines of code
        out.addAttribute(.paragraphStyle, value: style, range: (out.string as NSString).paragraphRange(for: NSRange(location: out.length, length: 0)))
        return out
    }

    private static func font(_ styles: [ReleaseNotes.Style], heading: Bool = false, code: Bool = false) -> NSFont {
        let weight: NSFont.Weight = heading || styles.contains(.strong) ? .semibold : .regular
        if code || styles.contains(.code) { return .monospacedSystemFont(ofSize: 12, weight: weight) }
        let font = NSFont.systemFont(ofSize: 13, weight: weight)
        return styles.contains(.emphasis) ? NSFontManager.shared.convert(font, toHaveTrait: .italicFontMask) : font
    }
}

/// Takes the keyboard when the window opens, says when it has it, and lets
/// Tab move on.
final class NotesTextView: NSTextView {
    var focusChanged: (Bool) -> Void = { _ in }

    /// Back to the first line, with nothing selected.
    func rewind() {
        setSelectedRange(NSRange(location: 0, length: 0))
        scroll(.zero)
    }

    /// A new width (the scroll bar takes its room late) moves the first line to
    /// the edge and hides the space above it. What is at the top stays there.
    override func setFrameSize(_ newSize: NSSize) {
        let atTop = visibleRect.minY <= 0
        super.setFrameSize(newSize)
        if atTop { scroll(.zero) }
    }

    override func viewDidMoveToWindow() {
        super.viewDidMoveToWindow()
        window?.initialFirstResponder = self
    }

    override func becomeFirstResponder() -> Bool {
        let took = super.becomeFirstResponder()
        if took { focusChanged(true) }
        return took
    }

    override func resignFirstResponder() -> Bool {
        let left = super.resignFirstResponder()
        if left { focusChanged(false) }
        return left
    }
}

/// The one About window: as high as its content, inside the screen it is on.
final class AboutWindow: NSWindow {
    private var host: NSHostingController<AboutView>?

    convenience init(state: AppState, notes: ReleaseNotes?) {
        self.init(contentRect: .zero, styleMask: [.titled, .closable], backing: .buffered, defer: false)
        let host = NSHostingController(rootView: AboutView(state: state, notes: notes))
        host.sizingOptions = []  // sized by fit(), which knows the screen
        self.host = host
        contentViewController = host
        title = AppWindows.title("about").text
        fit()
        let center = NotificationCenter.default
        center.addObserver(self, selector: #selector(screenChanged), name: NSWindow.didChangeScreenNotification, object: self)
        center.addObserver(self, selector: #selector(screenChanged), name: NSApplication.didChangeScreenParametersNotification, object: nil)
    }

    @objc private func screenChanged() { fit() }

    /// Takes the size of the content, or what the screen has room for.
    func fit(in area: CGRect? = nil) {
        guard let host, let area = area ?? (screen ?? NSScreen.main)?.visibleFrame else { return }
        let room = contentRect(forFrameRect: area).size
        let size = host.sizeThatFits(in: CGSize(width: AboutView.width, height: room.height))
        var wanted = frameRect(forContentRect: CGRect(origin: .zero, size: size))
        wanted.origin = CGPoint(x: frame.minX, y: frame.maxY - wanted.height)  // the title bar stays where it is
        wanted = CommandBox.clamped(wanted, to: area)
        if wanted != frame { setFrame(wanted, display: true) }
    }

    override func makeKeyAndOrderFront(_ sender: Any?) {
        fit()
        super.makeKeyAndOrderFront(sender)
    }

    /// Esc closes it, from the notes and without any.
    override func cancelOperation(_ sender: Any?) { performClose(sender) }

    override func keyDown(with event: NSEvent) {
        if event.charactersIgnoringModifiers == "\u{1B}" { cancelOperation(nil) } else { super.keyDown(with: event) }
    }

    /// Opened again, it starts at the top. Brought to the front, it stays where the reader was.
    override func close() {
        super.close()
        (initialFirstResponder as? NotesTextView)?.rewind()
    }
}
