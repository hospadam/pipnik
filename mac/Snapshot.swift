import Foundation

struct Snapshot: Decodable, Equatable {
    struct Limit: Decodable, Equatable {
        let label: String
        let used: Double
        let reset: TimeInterval
        func remaining(at now: TimeInterval) -> Int? {
            // A rolled-over Claude window arrives with zero usage and no reset date.
            if reset == 0 && used == 0 { return nil }
            if reset > 0 && reset <= now { return nil }
            return Int(min(100, max(0, 100 - used)).rounded())
        }
    }
    struct Account: Decodable, Equatable {
        let name, status: String
        let active: Int
        let fetched: TimeInterval
        let windows: [Limit]
    }
    struct Preferences: Decodable, Equatable {
        let name, coat, accounts, look: String
        let companion, sounds, `case`: Bool
    }
    let updated: TimeInterval
    let board: String?
    let macOnly: Bool?
    let waiting: Bool
    let app: String?
    let level, progress, hat: Int?
    let runs, minutes, streak: Int
    let providers: [Account]
    let preferences: Preferences
    let coats: [String]
    var active: Int { providers.reduce(0) { $0 + $1.active } }
    var needsDisplay: Bool { board == nil && macOnly != true }
    var device: String {
        if macOnly == true { return "On this Mac" }
        switch board {
        case "s3-lcd-320x480": return "Hosyond S3"
        case "c6-lcd-147": return "Waveshare C6"
        case nil: return "USB offline"
        default: return "Connected"
        }
    }

    static func read(_ url: URL, now: TimeInterval) -> Snapshot? {
        guard let bytes = try? Data(contentsOf: url),
              let snapshot = try? JSONDecoder().decode(Self.self, from: bytes),
              (0...30).contains(now - snapshot.updated) else { return nil }
        return snapshot
    }
}
