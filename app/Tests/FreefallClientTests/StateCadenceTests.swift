import Foundation
import Testing
@testable import FreefallClient
@testable import FreefallCore

/// The brain's safety gate trusts a focus report only once it arrives 1.2 s
/// after the line that moved focus ran. The client must therefore keep
/// reporting its state on every timer tick, not only when something changed:
/// the one report right after a click arrives too early, and a state that
/// then goes quiet leaves the focused element unknown for good.
@Suite struct StateCadenceTests {
    static let token = "test-owner-token-" + String(repeating: "0", count: 32)

    @Test func everyTickReportsTheStateEvenWhenNothingChanged() {
        var cfg = SessionConfig()
        cfg.mode = .dryRun
        cfg.captureEnabled = false
        cfg.inputTap = false
        cfg.ownerToken = Self.token
        let s = ClientSession(config: cfg)
        var sent: [Envelope] = []
        s.connection.sentTap = { sent.append($0) }
        s.opened()
        var nonce = ""
        for e in sent where e.type == EventType.sessionCreate {
            if case .object(let o) = e.data, case .string(let n) = o["owner_nonce"] { nonce = n }
        }
        var data: [String: JSONValue] = ["session": "s_fake", "brain": "freefall/0.2", "provider": "fake:demo"]
        data["owner_proof"] = .string(BrainLaunch.ownerProof(token: Self.token, role: .brain, nonce: nonce))
        s.handle(Envelope(type: EventType.sessionCreated, ts: 0, data: .object(data)))
        s.publishState()
        s.publishState()
        s.publishState()
        let states = sent.filter { $0.type == EventType.clientState }
        #expect(states.count == 3)
    }
}
