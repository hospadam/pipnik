import SwiftUI
import ServiceManagement

@MainActor
final class Meter: ObservableObject {
    @Published var state: Snapshot?
    @Published var busy = false
    @Published var error: String?
    private let home = FileManager.default.homeDirectoryForCurrentUser
    private var timer: Timer?

    init() {
        refresh()
        timer = Timer.scheduledTimer(withTimeInterval: 2, repeats: true) { [weak self] _ in
            Task { @MainActor in self?.refresh() }
        }
        timer?.tolerance = 0.5
    }

    func refresh() {
        let url = home.appending(path: ".local/share/pipnik/state/menu.json")
        let next = Snapshot.read(url, now: Date().timeIntervalSince1970)
        if state != next { state = next }
    }

    func send(_ args: String...) {
        guard !busy else { return }
        busy = true
        error = nil
        let command = home.appending(path: ".local/bin/pipnik")
        Task {
            let ok = await Task.detached {
                let process = Process()
                process.executableURL = command
                process.arguments = args
                process.standardOutput = FileHandle.nullDevice
                do { try process.run() } catch { return false }
                process.waitUntilExit()
                return process.terminationStatus == 0
            }.value
            if !ok { error = "Couldn’t apply that change. Check Pipnik Setup and try again." }
            try? await Task.sleep(for: .milliseconds(1150))
            refresh()
            busy = false
        }
    }
}

@main
struct PipnikMenu: App {
    @StateObject private var meter = Meter()
    var body: some Scene {
        MenuBarExtra {
            Dashboard(meter: meter)
        } label: {
            Image(nsImage: menuIcon(waiting: meter.state?.waiting == true))
                .accessibilityLabel(meter.state?.waiting == true ? "Pipnik needs input" : "Pipnik")
        }
        .menuBarExtraStyle(.window)
    }
}

struct Dashboard: View {
    @ObservedObject var meter: Meter
    @State private var settings = false
    @State private var previewCoat: String?
    @State private var pets = 0
    @State private var happy = false
    private var state: Snapshot? { meter.state }
    private var activity: String {
        guard let state else { return "Looking for the helper…" }
        if state.waiting { return "Needs your input" }
        if happy { return ["Purr engines online!", "You found the purr button.", "One small boop for cat…"][pets % 3] }
        if state.active > 0 { return state.active == 1 ? "1 agent working" : "\(state.active) agents working" }
        return "All quiet in orbit"
    }

    var body: some View {
        VStack(spacing: 0) {
            hero
            if let state {
                if settings {
                    PreferencesView(meter: meter, state: state, previewCoat: $previewCoat)
                        .onDisappear { previewCoat = nil }
                } else {
                    VStack(spacing: 15) {
                        if state.waiting, let app = state.app, !app.isEmpty {
                            Button {
                                let match = NSWorkspace.shared.runningApplications.first {
                                    $0.bundleURL?.deletingPathExtension().lastPathComponent == app
                                }
                                if match?.activate(options: [.activateIgnoringOtherApps]) != true {
                                    meter.error = "Couldn’t bring the waiting app forward."
                                }
                            } label: {
                                Label("Switch to \(app)", systemImage: "arrow.up.forward.app")
                                    .frame(maxWidth: .infinity)
                            }.controlSize(.large).buttonStyle(.borderedProminent).tint(.indigo)
                        }
                        ForEach(state.providers, id: \.name) { provider in
                            AccountView(provider: provider)
                        }
                        if state.providers.isEmpty { Text("Open Claude Code or Codex to sync usage.") }
                        HStack {
                            stat("Runs today", "bolt.fill", .indigo, "\(state.runs)")
                            Spacer()
                            stat("Agent time", "clock.fill", .teal, state.minutes < 60 ? "\(state.minutes)m" : "\(state.minutes/60)h \(state.minutes%60)m")
                            Spacer()
                            stat("Day streak", "flame.fill", .orange, "\(state.streak)")
                        }
                        .padding(.horizontal, 16).padding(.vertical, 12)
                        .background(.primary.opacity(0.048), in: RoundedRectangle(cornerRadius: 13))
                        if state.needsDisplay {
                            Text("Connect your display by USB. Mac tracking is still on.")
                                .font(.callout).foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
                        }
                    }.padding(18)
                }
            } else {
                Text("Open Pipnik Setup to install or restart the Mac helper.")
                    .fixedSize(horizontal: false, vertical: true).padding(20)
            }
            if let error = meter.error {
                Text(error).font(.callout).foregroundStyle(.red).fixedSize(horizontal: false, vertical: true).padding(10)
            }
            Divider()
            HStack(spacing: 14) {
                Button { settings.toggle() } label: {
                    Label(settings ? "Overview" : "Settings", systemImage: settings ? "chevron.left" : "gearshape")
                }.disabled(state == nil)
                if meter.busy { ProgressView().controlSize(.small) }
                Spacer()
                if state?.macOnly != true {
                    Button { meter.send("party", "Hooray!") } label: {
                        Image(systemName: "party.popper")
                    }.help("Launch fireworks on the display").disabled(state?.board == nil || meter.busy)
                }
                Button { NSApp.terminate(nil) } label: { Image(systemName: "power") }
                    .help("Quit the menu app. The USB helper stays on.").keyboardShortcut("q")
            }.buttonStyle(.plain).foregroundStyle(.secondary).padding(.horizontal, 18).padding(.vertical, 13)
        }
        .frame(width: 364)
        .onAppear { meter.refresh() }
        .task(id: pets) {
            guard pets > 0 else { return }
            do { try await Task.sleep(for: .seconds(2)) } catch { return }
            happy = false
        }
    }

    private func stat(_ label: String, _ icon: String, _ tint: Color, _ value: String) -> some View {
        VStack(spacing: 4) {
            HStack(spacing: 4) {
                Image(systemName: icon).foregroundStyle(tint).font(.system(size: 13))
                Text(value).font(.system(size: 16, weight: .bold, design: .rounded)).lineLimit(1).minimumScaleFactor(0.8)
            }
            Text(label).font(.caption).foregroundStyle(.secondary)
        }
    }

    private var hero: some View {
        HStack(spacing: 10) {
            if state?.preferences.companion != false {
                Button {
                    pets += 1
                    happy = true
                } label: {
                    Pip(coat: previewCoat ?? state?.preferences.coat ?? "cloud", hat: state?.hat ?? 0,
                        waiting: state?.waiting == true,
                        busy: (state?.active ?? 0) > 0, happy: happy).frame(width: 98, height: 98).shadow(color: .black.opacity(0.28), radius: 5, y: 5)
                }.buttonStyle(.plain).accessibilityLabel("Pet \(state?.preferences.name ?? "Pip")")
            }
            VStack(alignment: .leading, spacing: 9) {
                HStack(spacing: 6) {
                    Circle().fill(state?.needsDisplay ?? true ? Color.gray : .mint).frame(width: 7, height: 7)
                    Text(state?.device ?? "Helper offline").font(.system(size: 11, weight: .semibold, design: .rounded))
                }.foregroundStyle(.white.opacity(0.85))
                Text(activity).font(.system(size: 21, weight: .bold, design: .rounded))
                    .foregroundStyle(state?.waiting == true ? Color.orange : .white).lineLimit(1).minimumScaleFactor(0.72)
                if let state, let level = state.level {
                    HStack(spacing: 8) {
                        Text("\(state.preferences.name)  ·  Level \(level)").lineLimit(1).font(.callout.bold())
                        GaugeBar(percent: state.progress ?? 0, color: .mint)
                            .frame(width: 70).help("\(state.progress ?? 0)% to next level")
                    }.foregroundStyle(Color(red: 0.43, green: 1, blue: 0.87))
                }
            }.frame(maxWidth: .infinity, alignment: .leading)
        }
        .padding(.horizontal, 14).frame(height: 136)
        .background { Orbit(happy: happy, showPad: state?.preferences.companion != false) }
    }
}

struct GaugeBar: View {
    let percent: Int
    let color: Color

    var body: some View {
        GeometryReader { proxy in
            Capsule().fill(color.opacity(0.16))
                .overlay(alignment: .leading) {
                    Capsule().fill(color.gradient).frame(width: proxy.size.width * Double(percent) / 100)
                }
                .mask {
                    HStack(spacing: 2) {
                        ForEach(0..<(proxy.size.width > 120 ? 20 : 8), id: \.self) { _ in
                            RoundedRectangle(cornerRadius: 1.5)
                        }
                    }
                }
        }.frame(height: 8)
    }
}

private struct AccountMark: View {
    let claude: Bool
    let tint: Color

    var body: some View {
        Canvas { ctx, size in
            ctx.translateBy(x: size.width/2, y: size.height/2)
            if claude {
                for i in 0..<13 {
                    ctx.rotate(by: .degrees(360/13))
                    let length = i % 3 == 0 ? 10.5 : 9.0
                    ctx.fill(Path(roundedRect: CGRect(x: -1.2, y: -length, width: 2.4, height: length+1),
                                  cornerRadius: 1), with: .color(tint))
                }
            } else {
                for _ in 0..<6 {
                    ctx.rotate(by: .degrees(60))
                    let petal = Path(roundedRect: CGRect(x: -3.8, y: -9, width: 10, height: 11), cornerRadius: 4.6)
                    ctx.stroke(petal, with: .color(tint), lineWidth: 1.6)
                }
            }
        }.frame(width: 22, height: 22).accessibilityHidden(true)
    }
}

struct AccountView: View {
    let provider: Snapshot.Account
    private var age: String {
        let seconds = max(0, Int(Date().timeIntervalSince1970 - provider.fetched))
        if seconds < 60 { return "now" }
        return seconds < 3600 ? "\(seconds/60)m ago" : "\(seconds/3600)h ago"
    }

    var body: some View {
        let now = Date().timeIntervalSince1970
        let claude = provider.name == "Claude"
        let tint = claude ? Color(red: 0.91, green: 0.46, blue: 0.31) : Color(red: 0.05, green: 0.73, blue: 0.61)
        VStack(alignment: .leading, spacing: 9) {
            HStack(spacing: 7) {
                if claude || provider.name == "OpenAI" {
                    AccountMark(claude: claude, tint: tint)
                } else {
                    Image(systemName: "person.circle")
                }
                Text(provider.name).font(.system(size: 15, weight: .bold, design: .rounded))
                if provider.fetched > 0 && !provider.windows.isEmpty {
                    Text("Synced \(age)").font(.caption).foregroundStyle(.secondary)
                        .help("Last synced \(Date(timeIntervalSince1970: provider.fetched).formatted())")
                }
                Spacer()
                if provider.windows.count == 1, let first = provider.windows.first { remaining(first.remaining(at: now)) }
            }
            if provider.windows.isEmpty {
                Text(provider.status).foregroundStyle(.secondary)
            }
            ForEach(provider.windows.indices, id: \.self) { i in
                let limit = provider.windows[i]
                let reset = Date(timeIntervalSince1970: limit.reset)
                let left = limit.remaining(at: now)
                let label = limit.label == "WEEK" ? "Weekly" : limit.label == "5 HR" ? "5-hour window" : limit.label.capitalized
                let multiple = provider.windows.count > 1
                if multiple {
                    HStack {
                        Text(label).font(.callout.weight(.medium))
                        Spacer()
                        remaining(left)
                    }
                }
                GaugeBar(percent: left ?? 0, color: tint)
                HStack(spacing: 4) {
                    if !multiple { Text(label).fontWeight(.medium) }
                    Spacer()
                    if left == nil { Text("Waiting for refresh") }
                    else if limit.reset > 0 {
                        Image(systemName: "arrow.clockwise").font(.system(size: 10, weight: .medium))
                        let format: Date.FormatStyle = Calendar.current.isDateInToday(reset)
                            ? .dateTime.hour().minute() : .dateTime.weekday().hour().minute()
                        Text("Resets \(reset.formatted(format))").help(reset.formatted())
                    }
                }.font(.system(size: 11.5)).foregroundStyle(.secondary)
            }
        }
    }

    private func remaining(_ left: Int?) -> some View {
        return HStack(alignment: .firstTextBaseline, spacing: 4) {
            Text(left.map { "\($0)%" } ?? "—")
                .font(.system(size: 19, weight: .bold, design: .rounded)).monospacedDigit()
                .foregroundStyle((left ?? 100) <= 10 ? Color.red : .primary)
            if left != nil { Text("left").font(.callout).foregroundStyle(.secondary) }
        }
    }
}

private struct SettingRow: ToggleStyle {
    func makeBody(configuration: Configuration) -> some View {
        HStack {
            configuration.label
            Spacer()
            Toggle(isOn: configuration.$isOn) { configuration.label }.labelsHidden().toggleStyle(.switch)
        }
    }
}

struct PreferencesView: View {
    @ObservedObject var meter: Meter
    let state: Snapshot
    @Binding var previewCoat: String?
    @State private var name = ""
    @State private var login = SMAppService.mainApp.status == .enabled

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Toggle("Show companion", isOn: flag("companion", state.preferences.companion))
            if state.preferences.companion {
                HStack {
                    TextField("Name", text: $name)
                        .onChange(of: name) { value in
                            name = String(value.filter { $0.isASCII && $0 >= " " && $0 <= "~" }.prefix(11))
                        }
                    Button("Save") { meter.send("set", "name", "--", name) }
                        .disabled(name == state.preferences.name || name.trimmingCharacters(in: .whitespaces).isEmpty)
                }
                HStack(spacing: 10) {
                    Text(previewCoat?.capitalized ?? "Coat")
                    Spacer()
                    ForEach(state.coats, id: \.self) { coat in
                        Button { meter.send("set", "coat", coat) } label: {
                            Circle().fill(Pip.color(coat).gradient)
                                .overlay(Circle().stroke(.black.opacity(0.12)))
                                .frame(width: 20, height: 20)
                                .padding(3)
                                .overlay(Circle().stroke(coat == state.preferences.coat ? Color.accentColor : .clear, lineWidth: 2))
                        }.buttonStyle(.plain).help(coat.capitalized).accessibilityLabel(coat.capitalized)
                            .onHover { inside in
                                if inside { previewCoat = coat }
                                else if previewCoat == coat { previewCoat = nil }
                            }
                            .accessibilityAddTraits(coat == state.preferences.coat ? .isSelected : [])
                    }
                }
            }
            Divider()
            HStack {
                Text("Accounts")
                Spacer()
                Picker("Accounts", selection: choice("accounts", state.preferences.accounts)) {
                    Text("Automatic").tag("auto")
                    Text("Claude").tag("claude")
                    Text("OpenAI").tag("openai")
                    Text("Both").tag("both")
                }.labelsHidden()
            }
            if state.macOnly != true {
                HStack {
                    Text("Display")
                    Spacer()
                    Picker("Display", selection: choice("look", state.preferences.look)) {
                        Text("Rocket").tag("rocket")
                        Text("Plain").tag("plain")
                    }.labelsHidden()
                }
                Toggle("Brighter light inside case", isOn: flag("case", state.preferences.case))
            } else {
                Label("To pair a display later, reopen Pipnik Setup and choose Mac + display.", systemImage: "display")
                    .foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
            Toggle("Purrs and alerts on Mac", isOn: flag("sounds", state.preferences.sounds))
            Divider()
            Toggle("Open menu app at login", isOn: Binding(get: { login }, set: { value in
                do {
                    if value { try SMAppService.mainApp.register() }
                    else { try SMAppService.mainApp.unregister() }
                    if SMAppService.mainApp.status == .requiresApproval { SMAppService.openSystemSettingsLoginItems() }
                } catch { meter.error = "Check Login Items in System Settings." }
                login = SMAppService.mainApp.status == .enabled
            }))
        }
        .toggleStyle(SettingRow()).controlSize(.small).padding(18).disabled(meter.busy)
        .onAppear { name = state.preferences.name }
        .onChange(of: state.preferences.name) { name = $0 }
    }

    private func flag(_ key: String, _ value: Bool) -> Binding<Bool> {
        Binding(get: { value }, set: { meter.send("set", key, $0 ? "on" : "off") })
    }

    private func choice(_ key: String, _ value: String) -> Binding<String> {
        Binding(get: { value }, set: { meter.send("set", key, $0) })
    }
}
