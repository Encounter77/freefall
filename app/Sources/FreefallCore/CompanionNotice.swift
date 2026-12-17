import Foundation

/// What the companion says when something goes wrong, in two sizes: a plain
/// line that fits the 40-character overlay label, and the full reason for the
/// answer card. Pure, so every message is testable without a window.
public struct CompanionNotice: Equatable, Sendable {
    /// The overlay label's limit, in characters.
    public static let limit = 40

    /// At most `limit` characters, plain words, never cut mid-word.
    public let short: String
    /// Everything we know, for the answer card.
    public let full: String

    public init(short: String, full: String) {
        self.short = Self.fit(short)
        self.full = full
    }

    /// `text` on one line within `limit` characters: whole words, then "…".
    public static func fit(_ text: String, limit: Int = limit) -> String {
        let one = text.split(whereSeparator: \.isNewline).joined(separator: " ")
            .split(separator: " ", omittingEmptySubsequences: true).joined(separator: " ")
        guard one.count > limit else { return one }
        var out = ""
        for word in one.split(separator: " ") {
            let next = out.isEmpty ? String(word) : out + " " + word
            if next.count > limit - 1 { break }
            out = next
        }
        if out.isEmpty { out = String(one.prefix(limit - 1)) }  // one long word
        while let last = out.last, ",;:-".contains(last) { out.removeLast() }
        return out + "…"
    }

    // MARK: - Errors from the brain (`error` events)

    /// A plain line for an `error` event. Short messages pass as they are;
    /// long ones get a plain summary by code, and the card keeps the message.
    public static func error(code: String, message: String) -> CompanionNotice {
        let msg = message.trimmingCharacters(in: .whitespacesAndNewlines)
        if msg.count <= limit, !msg.isEmpty { return CompanionNotice(short: msg, full: msg) }
        let lower = msg.lowercased()
        let short: String
        switch code {
        case "timeout":
            short = tr("Took too long, so I stopped")
        case "stuck":
            short = tr("Stuck on the same step, so I stopped")
        case "max_turns":
            short = tr("Ran out of steps before finishing")
        case "unverified":
            short = tr("Done, but I could not confirm it")
        case "instant":
            short = tr("That command did not run")
        case "insert":
            short = tr("Insert did not run")
        case "agent_acting":
            short = tr("Another agent is acting")
        case "acting_lock":
            short = tr("Cannot create the acting lock")
        case "audio", "audio_busy", "audio_empty":
            short = tr("I could not hear that")
        case "capture_start":
            short = tr("Screen capture stopped")
        default:
            if lower.contains("401") || lower.contains("403") || lower.contains("api key") || lower.contains("unauthorized") {
                short = tr("The model refused the key")
            } else if lower.contains("429") || lower.contains("quota") || lower.contains("rate limit") {
                short = tr("The model is busy or out of quota")
            } else if lower.contains("timed out") || lower.contains("took longer") || lower.contains("timeout") {
                short = tr("The model took too long")
            } else if lower.contains("connect") || lower.contains("network") || lower.contains("offline") {
                short = tr("Could not reach the model")
            } else {
                short = tr("That did not work")
            }
        }
        return CompanionNotice(short: short, full: msg.isEmpty ? short : msg)
    }

    // MARK: - The connection to the brain

    /// Lost the connection; Freefall is trying again by itself.
    public static func reconnecting(reason: String, attempt: Int, of total: Int) -> CompanionNotice {
        let why = reason.trimmingCharacters(in: .whitespacesAndNewlines)
        return CompanionNotice(
            short: tr("Lost the brain. Reconnecting"),
            full: String(format: tr("Freefall lost its connection to the brain%@. It is reconnecting by itself (try %lld of %lld). Nothing runs until it is back."),
                         why.isEmpty ? "" : " (\(why))", attempt, total))
    }

    /// Back after a lost connection.
    public static var reconnected: CompanionNotice {
        CompanionNotice(short: tr("Back online"),
                        full: tr("Freefall is connected to the brain again. A task that was running when the connection dropped was stopped; ask again to run it."))
    }

    /// Every try failed: the user decides what next.
    public static func gaveUp(reason: String, tries: Int) -> CompanionNotice {
        let why = reason.trimmingCharacters(in: .whitespacesAndNewlines)
        return CompanionNotice(
            short: tr("Can't reach the brain"),
            full: String(format: tr("Freefall could not reach the brain after %lld tries%@. Check Settings > Brain, or ask again to try once more."),
                         tries, why.isEmpty ? "" : " (\(why))"))
    }
}

/// When to try the brain again after the connection drops: a few quick tries
/// that back off, then stop and say so. Pure, so the schedule is testable.
public struct ReconnectPolicy: Equatable, Sendable {
    public let delays: [Double]

    public init(delays: [Double] = [0.5, 1, 2, 4, 8]) { self.delays = delays }

    public var tries: Int { delays.count }

    /// Seconds before try `attempt` (1-based), or nil when every try is used.
    public func delay(before attempt: Int) -> Double? {
        attempt >= 1 && attempt <= delays.count ? delays[attempt - 1] : nil
    }
}
