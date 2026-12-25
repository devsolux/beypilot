import Foundation

/// The macOS permission that lets Beypilot press and type in other apps.
/// macOS 27.3 moved it from Accessibility to "System & App Protection
/// Override" (support.apple.com/149699), and the Accessibility link opens
/// that page. Beypilot names the page the user lands on, and says that it can
/// be limited to chosen apps (public #1508).
public enum ControlPermission {
    public static let overrideName = "System & App Protection Override"
    public static let accessibilityName = "Accessibility"

    static func movesToOverride(_ v: OperatingSystemVersion) -> Bool {
        v.majorVersion > 27 || (v.majorVersion == 27 && v.minorVersion >= 3)
    }

    /// The name System Settings shows for it on macOS `v`.
    public static func name(_ v: OperatingSystemVersion = ProcessInfo.processInfo.operatingSystemVersion) -> String {
        movesToOverride(v) ? overrideName : accessibilityName
    }

    /// `name` in the language shown, as System Settings translates it.
    public static func shown(_ name: String = name()) -> Message {
        name == overrideName ? Message("System & App Protection Override") : Message("Accessibility")
    }

    /// One line under the permission row, nil where the old name still holds.
    public static func note(_ v: OperatingSystemVersion = ProcessInfo.processInfo.operatingSystemVersion) -> Message? {
        guard movesToOverride(v) else { return nil }
        return Message("On this macOS, Accessibility for apps like Beypilot is called System & App Protection Override. You can choose only the apps Beypilot may control (Ask First or At Any Time) instead of Bypass System Protections.")
    }
}
