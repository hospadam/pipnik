import Foundation

@main
struct MenuCheck {
    static func main() {
        let url = URL(fileURLWithPath: CommandLine.arguments[1])
        let now = TimeInterval(CommandLine.arguments[2])!
        guard let state = Snapshot.read(url, now: now) else { fatalError("Incompatible menu snapshot") }
        precondition(state.providers.first?.windows.first?.remaining(at: now) == 3)
        precondition(Snapshot.Limit(label: "WEEK", used: 0, reset: 0).remaining(at: now) == nil)
        precondition(Snapshot.Limit(label: "WEEK", used: 0, reset: now+1).remaining(at: now) == 100)
        precondition(Snapshot.Limit(label: "WEEK", used: 97, reset: now).remaining(at: now) == nil)
        var json = try! JSONSerialization.jsonObject(with: Data(contentsOf: url)) as! [String: Any]
        json["waiting"] = false
        let cleared = try! JSONDecoder().decode(Snapshot.self, from: JSONSerialization.data(withJSONObject: json))
        precondition(cleared.updated == state.updated && cleared != state)
        precondition(state.board == nil && state.waiting && state.app == "Terminal")
        precondition(Snapshot.read(url, now: now + 31) == nil)
        precondition(Snapshot.read(url, now: now - 1) == nil)
    }
}
