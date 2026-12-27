import Foundation

@main
struct MenuCheck {
    static func main() {
        let url = URL(fileURLWithPath: CommandLine.arguments[1])
        let now = TimeInterval(CommandLine.arguments[2])!
        guard let state = Snapshot.read(url, now: now) else { fatalError("Incompatible menu snapshot") }
        precondition(state.providers.first?.windows.first?.left == 3)
        precondition(state.board == nil && state.waiting && state.app == "Terminal")
        precondition(Snapshot.read(url, now: now + 31) == nil)
        precondition(Snapshot.read(url, now: now - 1) == nil)
    }
}
