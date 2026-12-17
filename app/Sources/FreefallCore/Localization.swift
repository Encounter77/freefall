import Foundation

/// Looks up a UI string in the app bundle's Localizable.strings. When there is
/// no translation (English, or tests, which have no resources) it returns the
/// English text unchanged.
public func tr(_ key: String) -> String {
    NSLocalizedString(key, comment: "")
}
