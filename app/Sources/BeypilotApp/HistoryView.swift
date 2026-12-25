import BeypilotClient
import BeypilotCore
import SwiftUI

/// History: tasks by day, each action with its six clocks
/// (See, Send, Think, Act, App, Check). At least 820 x 520; the bars take the
/// room a larger window gives.
struct HistoryView: View {
    @ObservedObject var state: AppState
    @ViewState var selection: String?
    @ViewState var query = ""

    var filtered: [TaskRecord] {
        Self.filter(state.tasks, matching: query)
    }

    private static func searchTerm(_ query: String) -> String {
        query.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    static func filter(_ tasks: [TaskRecord], matching query: String) -> [TaskRecord] {
        let term = searchTerm(query)
        return term.isEmpty ? tasks : tasks.filter { $0.title.localizedCaseInsensitiveContains(term) }
    }

    var groups: [(Message, [TaskRecord])] {
        let cal = Calendar.current
        var today: [TaskRecord] = [], yesterday: [TaskRecord] = [], earlier: [TaskRecord] = []
        for t in filtered {
            if cal.isDateInToday(t.started) { today.append(t) } else if cal.isDateInYesterday(t.started) { yesterday.append(t) } else { earlier.append(t) }
        }
        return [(Message("Today"), today), (Message("Yesterday"), yesterday), (Message("Earlier"), earlier)].filter { !$0.1.isEmpty }
    }

    static func detailTask(from tasks: [TaskRecord], matching query: String, selection: String?) -> TaskRecord? {
        let visible = filter(tasks, matching: query)
        return visible.first { $0.id == selection } ?? visible.first { $0.state != "active" } ?? visible.first
    }

    var body: some View {
        NavigationSplitView {
            List(selection: $selection) {
                ForEach(groups, id: \.0.key) { g in
                    Section(g.0.text) {
                        ForEach(g.1) { t in row(t).tag(t.id) }
                    }
                }
            }
            .searchable(text: $query, placement: .sidebar, prompt: Text(L("Search tasks")))
            .navigationSplitViewColumnWidth(min: 220, ideal: 250, max: 320)
        } detail: {
            if let t = Self.detailTask(from: state.tasks, matching: query, selection: selection) {
                detail(t)
            } else {
                empty
            }
        }
        .rebuiltForDirection(of: state.language)
        .navigationTitle(L("History"))
        .tint(P.action)
        .frame(minWidth: Self.minimum.width, idealWidth: 880, minHeight: Self.minimum.height, idealHeight: 560)
        .onAppear {
            if selection == nil { selection = Self.detailTask(from: state.tasks, matching: query, selection: nil)?.id }
        }
        .shownInAppLanguage(state)
    }

    static let minimum = CGSize(width: 820, height: 520)

    @ViewBuilder var empty: some View {
        if Self.searchTerm(query).isEmpty {
            ContentUnavailableView {
                Label(L("No tasks yet"), systemImage: "clock.arrow.circlepath")
            } description: {
                Text(L("Open Beypilot from the menu bar and ask for something. Each task appears here with its steps."))
            }
        } else {
            ContentUnavailableView {
                Label(L("No tasks match your search"), systemImage: "magnifyingglass")
            } description: {
                Text(L("Check the spelling, or search for another word."))
            }
        }
    }

    func row(_ t: TaskRecord) -> some View {
        HStack(spacing: 8) {
            StepGlyph(status: t.state == "active" ? .active : t.landed ? .done : .failed)
            VStack(alignment: .leading, spacing: 1) {
                Text(t.title).font(T.body).lineLimit(1).help(t.title)
                Text(formatTime(t.started)).font(T.caption).foregroundStyle(.secondary)
            }
            Spacer()
            Text(formatDuration(t.duration)).font(T.mono.monospacedDigit()).foregroundStyle(.secondary)
        }
        .frame(height: 36)
        .accessibilityElement(children: .combine)
    }

    func detail(_ t: TaskRecord) -> some View {
        let scale = max(1, t.steps.map(\.totalMs).max() ?? 1)
        let waited = t.steps.compactMap(\.waitedMs).reduce(0, +)
        return ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                VStack(alignment: .leading, spacing: 4) {
                    Text(t.title).font(.system(size: 20, weight: .semibold)).foregroundStyle(P.ink)
                        .textSelection(.enabled).accessibilityAddTraits(.isHeader)
                    Text(meta(t, waited: waited)).font(T.callout).foregroundStyle(P.ink2)
                }
                if !t.notes.isEmpty {
                    Text(.sentences(t.notes.map { Message(english: $0) })).font(T.body).foregroundStyle(P.ink2)
                        .padding(12).frame(maxWidth: .infinity, alignment: .leading)
                        .background(RoundedRectangle(cornerRadius: Theme.Radius.group, style: .continuous).fill(P.card))
                }
                legend
                VStack(spacing: 0) {
                    ForEach(Array(t.steps.enumerated()), id: \.1.id) { i, s in
                        actionRow(i + 1, s, scale: scale)
                        if i < t.steps.count - 1 { Divider().overlay(P.hairline) }
                    }
                }
                HStack(spacing: 8) {
                    Button(L("Replay in Dry-run")) {
                        state.mode = .dryRun
                        state.ask(t.title, replay: true)  // never remembered: the title may be model text
                    }.buttonStyle(SecondaryButton())
                    Button(L("Copy log")) {
                        let log = t.steps.map { "\($0.line)\t\(String(format: "%.2f s", $0.totalMs / 1000))" }.joined(separator: "\n")
                        NSPasteboard.general.clearContents()
                        NSPasteboard.general.setString(log, forType: .string)
                    }.buttonStyle(SecondaryButton())
                }
            }
            .padding(20)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .background(P.surface)
    }

    func meta(_ t: TaskRecord, waited: Double) -> String {
        let cal = Calendar.current
        let day = cal.isDateInToday(t.started) ? Message("Today") : cal.isDateInYesterday(t.started) ? Message("Yesterday")
            : Message(verbatim: formatDay(t.started))
        let took = formatSeconds(t.duration, places: 1)
        let facts = [
            L("{day} {time}", ["day": .message(day), "time": .text(formatTime(t.started))]),
            (InputMode(rawValue: t.mode)?.title ?? Message(verbatim: t.mode)).text,
            L("{n} actions", ["n": .int(t.steps.count)]),
            waited > 0 ? L("{time}, {waited} of it waiting for you",
                           ["time": .text(took), "waited": .text(formatSeconds(waited / 1000, places: 1))]) : took,
        ]
        return facts.map { Bidi.isolated($0, in: UIText.language) }.joined(separator: " · ")
    }

    static var clockNames: [String] {
        [L("See"), L("Send"), L("Think"), L("Act"), L("App"), L("Check")]
    }
    static let clockColors: [Color] = [P.ink3, P.ink3.opacity(0.5), P.canopy, P.canopyHi.opacity(0.6), P.sky, P.sky.opacity(0.45)]

    /// One line, or a grid where the names are longer.
    var legend: some View {
        ViewThatFits(in: .horizontal) {
            HStack(spacing: 14) { legendItems }
            LazyVGrid(columns: [GridItem(.adaptive(minimum: 130), alignment: .leading)], alignment: .leading, spacing: 6) { legendItems }
        }
        .accessibilityHidden(true)
    }

    @ViewBuilder private var legendItems: some View {
        ForEach(0..<6) { i in
            HStack(spacing: 5) {
                RoundedRectangle(cornerRadius: 2).fill(Self.clockColors[i]).frame(width: 9, height: 9)
                Text(Self.clockNames[i]).font(T.caption).foregroundStyle(P.ink2)
            }
            .fixedSize()
        }
        HStack(spacing: 5) {
            Hatch().frame(width: 9, height: 9).clipShape(RoundedRectangle(cornerRadius: 2))
            Text(L("Waited for you")).font(T.caption).foregroundStyle(P.ink2)
        }
        .fixedSize()
    }

    func actionRow(_ n: Int, _ s: Step, scale: Double) -> some View {
        let values = [s.see, s.send, s.think, s.act, s.app, s.check].map { $0 ?? 0 }
        return HStack(spacing: 12) {
            Text(n.formatted(.number.locale(UIText.locale))).font(T.mono).foregroundStyle(P.ink3).frame(width: 18, alignment: .leading)
            StepGlyph(status: s.ok ? .done : .failed)
            VStack(alignment: .leading, spacing: 2) {
                Text(s.shownText).font(T.body).foregroundStyle(P.ink).lineLimit(1)
                Text(Bidi.leftToRight(s.line, in: UIText.language)).font(T.mono).foregroundStyle(P.ink3).lineLimit(1)
            }
            .help(s.line)
            .frame(width: 190, alignment: .leading)
            VStack(alignment: .leading, spacing: 3) {
                GeometryReader { room in bar(values, waited: s.waitedMs ?? 0, scale: scale, width: room.size.width) }
                    .frame(height: 10)
                if let waited = s.waitedMs, waited > 0 {
                    Text(L("waited {time} for you", ["time": .text(formatSeconds(waited / 1000, places: 1))])).font(T.caption).foregroundStyle(P.holdText)
                }
            }
            .frame(minWidth: 120, maxWidth: .infinity)
            .help(zip(Self.clockNames, values).map {
                L("{clock} {n} ms", ["clock": .text($0), "n": .int(Int($1))])
            }.joined(separator: "  "))
            Text(formatSeconds(s.totalMs / 1000, places: 2)).font(T.monoStrong.monospacedDigit()).foregroundStyle(P.ink)
                .fixedSize().frame(minWidth: 58, alignment: .trailing)
        }
        .padding(.vertical, 10)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(L("Action {number}, {action}, {seconds} seconds: think {think} milliseconds, act {act}",
                              ["number": .int(n), "action": .message(s.shownText),
                               "seconds": .decimal(s.totalMs / 1000, places: 1),
                               "think": .int(Int(s.think ?? 0)), "act": .int(Int(s.act ?? 0))]))
    }

    /// One action's six clocks side by side; the time it waited for the user is striped.
    private func bar(_ values: [Double], waited: Double, scale: Double, width: Double) -> some View {
        HStack(spacing: 1) {
            ForEach(0..<6) { i in
                let w = max(0, values[i] / scale * (width - 5))
                if w > 0 {
                    if i == 3, waited > 0 {
                        let ww = min(w, waited / scale * (width - 5))
                        HStack(spacing: 0) {
                            RoundedRectangle(cornerRadius: 2).fill(Self.clockColors[3]).frame(width: max(1, w - ww))
                            Hatch().frame(width: ww).clipShape(RoundedRectangle(cornerRadius: 2))
                        }
                    } else {
                        RoundedRectangle(cornerRadius: 2).fill(Self.clockColors[i]).frame(width: max(1.5, w))
                    }
                }
            }
        }
        .frame(width: width, height: 10, alignment: .leading)
    }
}

/// Amber diagonal stripes for time spent waiting on a confirmation.
struct Hatch: View {
    var body: some View {
        Canvas { ctx, size in
            ctx.fill(Path(CGRect(origin: .zero, size: size)), with: .color(P.hold.opacity(0.25)))
            var x: CGFloat = -size.height
            while x < size.width {
                var p = Path()
                p.move(to: CGPoint(x: x, y: size.height))
                p.addLine(to: CGPoint(x: x + size.height, y: 0))
                ctx.stroke(p, with: .color(P.hold), lineWidth: 1.6)
                x += 4
            }
        }
    }
}
