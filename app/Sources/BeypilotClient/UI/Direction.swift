import AppKit
import BeypilotCore
import SwiftUI

extension LayoutDirection {
    /// The reading direction of the language the app shows.
    public static var shown: LayoutDirection { UIText.language.isRightToLeft ? .rightToLeft : .leftToRight }

    /// The direction of a text that is not the app's own (an answer, a note):
    /// its first strong letter decides, else the app's language.
    public static func of(_ text: String) -> LayoutDirection {
        switch Bidi.startsRightToLeft(text) {
        case true?: .rightToLeft
        case false?: .leftToRight
        case nil: .shown
        }
    }
}

extension NSUserInterfaceLayoutDirection {
    public static var shown: NSUserInterfaceLayoutDirection {
        UIText.language.isRightToLeft ? .rightToLeft : .leftToRight
    }
}
