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

private struct SetupView: View {
    @State private var claude = false
    @State private var busy = false
    @State private var result: String?
    @State private var error: String?
    @State private var confirmRemoval = false
    private let installed = FileManager.default.fileExists(atPath:
        NSHomeDirectory() + "/.local/share/pipnik/pipnik.py")

    var body: some View {
        VStack(spacing: 0) {
            VStack(spacing: 12) {
                Image(nsImage: NSApplication.shared.applicationIconImage)
                    .resizable().frame(width: 86, height: 86)
                Text(result == nil ? "Connect your Pipnik" : "All done")
                    .font(.system(size: 26, weight: .bold, design: .rounded))
                Text(result ?? "Plug in your Pipnik display with a USB data cable. Pipnik lives in your menu bar. Its helper starts at login and sends usage and agent activity over USB.")
                    .foregroundStyle(.secondary).multilineTextAlignment(.center)
                    .lineSpacing(3).fixedSize(horizontal: false, vertical: true)
                if result == nil {
                    Divider().padding(.vertical, 5)
                    Toggle("Add usage updates to Claude Code’s status line", isOn: $claude)
                        .disabled(busy)
                    Text("Optional. Keeps your existing status line.")
                        .font(.callout).foregroundStyle(.secondary)
                }
                if let error {
                    Text(error).foregroundStyle(.red).multilineTextAlignment(.center)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            .padding(30)
            Divider()
            HStack {
                if busy {
                    ProgressView().controlSize(.small)
                    Text("Working…")
                } else if result == nil && installed {
                    Button("Uninstall…") { confirmRemoval = true }
                }
                Spacer()
                if result == nil {
                    Button("Cancel") { NSApp.terminate(nil) }.keyboardShortcut(.cancelAction)
                    Button(installed ? "Update & Connect" : "Install & Connect") {
                        perform(claude ? ["install", "claude"] : ["install"])
                    }.keyboardShortcut(.defaultAction)
                } else {
                    Button("Done") { NSApp.terminate(nil) }.keyboardShortcut(.defaultAction)
                }
            }.disabled(busy).padding(18)
        }
        .frame(width: 450)
        .alert("Remove Pipnik from this Mac?", isPresented: $confirmRemoval) {
            Button("Remove", role: .destructive) { perform(["remove"]) }
            Button("Cancel", role: .cancel) {}
        } message: {
            Text("This stops the helper and restores Claude Code’s status line. Your display firmware and progress stay in place.")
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
                if args.first == "install" {
                    try await NSWorkspace.shared.openApplication(at: menu, configuration: .init())
                }
                result = message
            } catch {
                self.error = error.localizedDescription
            }
        }
    }
}
