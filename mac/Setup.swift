import SwiftUI

@main
struct PipnikSetup: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) private var delegate

    var body: some Scene {
        Window("Pipnik Setup", id: "setup") {
            SetupView()
        }
        .windowResizability(.contentSize)
        .windowStyle(.hiddenTitleBar)
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}

private enum Setup {
    static func run(_ args: [String]) async throws -> (Bool, String) {
        let resources = Bundle.main.resourceURL!
        let process = Process()
        process.executableURL = resources.appending(path: "runtime/bin/python3")
        process.arguments = ["-E", "-s", "-B", resources.appending(path: "setup_helper.py").path] + args
        let pipe = Pipe()
        process.standardOutput = pipe
        try process.run()
        let output = pipe.fileHandleForReading.readDataToEndOfFile()
        process.waitUntilExit()
        let text = String(decoding: output, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
        return (process.terminationStatus == 0, text.isEmpty ? "Setup stopped unexpectedly. Please try again." : text)
    }
}

private struct Detection: Decodable {
    let macOnly: Bool?
    let claude, codex: Bool
}

private struct SetupView: View {
    @State private var detection: Detection?
    @State private var pickedMode = false
    @State private var macOnly = true
    private enum Step {
        case welcome, tools, finished(String), uninstalled(String)
    }
    @State private var step = Step.welcome
    @State private var inspecting = true
    private var reviewing: Bool { if case .tools = step { return true }; return false }
    private var removed: Bool { if case .uninstalled = step { return true }; return false }
    private var result: String? {
        switch step {
        case .finished(let message), .uninstalled(let message): return message
        default: return nil
        }
    }
    @State private var claude = false
    @State private var busy = false
    @State private var error: String?
    @State private var confirmRemoval = false
    private let installed = FileManager.default.fileExists(atPath:
        NSHomeDirectory() + "/.local/share/pipnik/pipnik.py")

    private var title: String {
        if removed { return "See you in orbit!" }
        if result != nil { return "Ready for takeoff!" }
        if reviewing { return "Your coding tools" }
        return installed ? "Welcome back!" : "Hi, I’m Pip!"
    }

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 16) {
                Pip(coat: "cloud", hat: 2, waiting: false, busy: busy, happy: result != nil)
                    .frame(width: 96, height: 96)
                VStack(alignment: .leading, spacing: 6) {
                    Text(title).font(.system(size: 25, weight: .bold, design: .rounded))
                    Text(result != nil ? (removed ? "Your progress is safe." : "Look for my ears in the menu bar.") :
                            reviewing ? "I’ll show what’s left on your plans and flag agents waiting for you." :
                            "I keep an eye on your agents, right from your menu bar.")
                        .font(.system(size: 14, design: .rounded)).foregroundStyle(.white.opacity(0.86))
                        .frame(width: 260, alignment: .leading).fixedSize(horizontal: false, vertical: true)
                }
                Spacer()
            }
            .foregroundStyle(.white).padding(.leading, 15).frame(height: 136)
            .background { Orbit(happy: result != nil, showPad: true) }

            VStack(alignment: .leading, spacing: 14) {
                if let result {
                    Text(result).font(.headline)
                    if !removed {
                        Label("Click the cat to see remaining usage and reset times.", systemImage: "menubar.rectangle")
                        Label("An exclamation point means an agent needs you.", systemImage: "exclamationmark.bubble")
                        Label("Click Pip to pet me. Open Settings to change my coat or start the menu app at login.", systemImage: "heart")
                    }
                } else if reviewing {
                    tool("Claude Code", found: detection?.claude)
                    tool("Codex", found: detection?.codex)
                    Text(detection?.claude == true || detection?.codex == true
                         ? "Sign in and run a prompt in a detected tool to start tracking."
                         : "You can finish setup now. Install Claude Code or Codex and sign in when you’re ready.")
                        .foregroundStyle(.secondary)
                    Text(macOnly ? "Pip keeps your activity on this Mac." :
                            "Pip sends usage, project names and agent status to your display over USB.")
                        .font(.callout).foregroundStyle(.secondary)
                    Divider()
                    Toggle("Add usage to Claude Code’s status line", isOn: $claude)
                    Text("Optional. Keeps your existing command. The helper starts at login.")
                        .font(.callout).foregroundStyle(.secondary)
                } else {
                    Text("Where should Pip live?").font(.headline)
                    if installed && !inspecting && detection?.macOnly == nil && !pickedMode {
                        Text("Choose a mode to continue. Pip couldn’t read your previous choice.")
                    }
                    option(true, "macbook", "Mac only", "Track usage and agents here. Add a screen later.")
                    option(false, "display.2", "Mac + display", "Connect one display running Pipnik with a USB data cable.")
                }
                if let error { Text(error).foregroundStyle(.red) }
            }
            .fixedSize(horizontal: false, vertical: true).frame(maxWidth: .infinity, alignment: .leading)
            .disabled(busy).padding(24)
            Divider()
            HStack {
                if busy {
                    ProgressView().controlSize(.small)
                    Text("Setting up…")
                } else if result == nil && installed && !reviewing {
                    Button("Uninstall…") { confirmRemoval = true }
                }
                Spacer()
                if result != nil {
                    Button("Done") { NSApp.terminate(nil) }.keyboardShortcut(.defaultAction)
                } else {
                    Button(reviewing ? "Back" : "Cancel") {
                        if reviewing { step = .welcome; error = nil } else { NSApp.terminate(nil) }
                    }.keyboardShortcut(.cancelAction)
                    Button(reviewing ? action : "Continue") {
                        if reviewing {
                            perform([macOnly ? "mac" : "install"] + (claude ? ["claude"] : []))
                        } else { step = .tools }
                    }.keyboardShortcut(.defaultAction)
                        .disabled(inspecting || (installed && !pickedMode && detection?.macOnly == nil))
                }
            }.disabled(busy).padding(18)
        }
        .frame(width: 460)
        .task {
            defer { inspecting = false }
            guard let (ok, output) = try? await Setup.run(["inspect"]), ok,
                  let info = try? JSONDecoder().decode(Detection.self, from: Data(output.utf8)) else {
                NSLog("Pipnik Setup could not inspect installed tools and mode.")
                return
            }
            detection = info
            if !pickedMode, let previous = info.macOnly { macOnly = previous }
        }
        .alert("Remove Pipnik from this Mac?", isPresented: $confirmRemoval) {
            Button("Remove", role: .destructive) { perform(["remove"]) }
            Button("Cancel", role: .cancel) {}
        } message: {
            Text("This stops the helper and restores Claude Code’s status line. Your display firmware and progress stay in place.")
        }
    }

    private var action: String {
        if macOnly { return installed ? "Update on Mac" : "Install on Mac" }
        return installed ? "Update & Connect" : "Install & Connect"
    }

    private func option(_ local: Bool, _ symbol: String, _ name: String, _ detail: String) -> some View {
        let selected = local == macOnly && (pickedMode || !installed || detection?.macOnly != nil)
        return Button {
            pickedMode = true
            macOnly = local
        } label: {
            HStack(spacing: 12) {
                Image(systemName: symbol).font(.title2).frame(width: 32)
                VStack(alignment: .leading, spacing: 4) {
                    Text(name).font(.headline)
                    Text(detail).font(.callout).foregroundStyle(.secondary)
                }
                Spacer()
                Image(systemName: selected ? "checkmark.circle.fill" : "circle")
                    .foregroundStyle(selected ? Color.accentColor : .secondary).font(.title3)
            }
            .padding(14)
            .background(selected ? Color.accentColor.opacity(0.08) : .clear, in: RoundedRectangle(cornerRadius: 12))
            .overlay(RoundedRectangle(cornerRadius: 12).stroke(selected ? Color.accentColor : .secondary.opacity(0.25)))
            .contentShape(Rectangle())
        }.buttonStyle(.plain).accessibilityAddTraits(selected ? .isSelected : [])
    }

    private func tool(_ name: String, found: Bool?) -> some View {
        HStack {
            Text(name).font(.headline)
            Spacer()
            Label(found == nil ? "Detection unavailable" : found == true ? "Found" : "Not found",
                  systemImage: found == true ? "checkmark.circle.fill" : "minus.circle")
                .foregroundStyle(found == true ? Color.green : .secondary)
        }
    }

    private func perform(_ args: [String]) {
        busy = true
        error = nil
        Task {
            defer { busy = false }
            do {
                let (ok, message) = try await Setup.run(args)
                guard ok else { error = message; return }
                let menu = FileManager.default.homeDirectoryForCurrentUser.appending(path: "Applications/Pipnik.app")
                for app in NSRunningApplication.runningApplications(withBundleIdentifier: "local.pipnik.menu")
                    where app.bundleURL?.path == menu.path {
                    app.terminate()
                    for _ in 0..<20 where !app.isTerminated { try await Task.sleep(for: .milliseconds(100)) }
                }
                let removed = args.first == "remove"
                if !removed {
                    try await NSWorkspace.shared.openApplication(at: menu, configuration: .init())
                }
                step = removed ? .uninstalled(message) : .finished(message)
            } catch {
                self.error = error.localizedDescription
            }
        }
    }
}
