# Homebrew cask template, filled at release: the Release workflow sets `version`
# and `sha256` (the SHA-256 of the DMG as listed in SHA256SUMS) and attaches the
# filled file to the release as Beypilot-<version>-homebrew-cask.rb. In a tap its
# name is beypilot.rb. The zero placeholder below never matches a real download,
# so an unfilled cask fails closed.
cask "beypilot" do
  version "0.0.0"
  sha256 "0000000000000000000000000000000000000000000000000000000000000000"

  url "https://github.com/devsolux/beypilot/releases/download/v#{version}/Beypilot-#{version}-macos-aarch64.dmg",
      verified: "github.com/devsolux/beypilot/"
  name "Beypilot"
  desc "Open-source voice and screen agent that clicks and types in your apps"
  homepage "https://beypilot.run/"

  livecheck do
    url :url
    strategy :github_latest
  end

  depends_on arch: :arm64
  depends_on macos: ">= :sonoma"

  app "Beypilot.app"

  zap trash: [
    "~/.config/beypilot",
    "~/.beypilot",
    "~/Library/Application Support/Beypilot",
    "~/Library/Logs/Beypilot",
    "~/Library/Preferences/com.devsolux.beypilot.plist",
  ]

  caveats <<~EOS
    Beypilot is not notarized yet. The first time you open it, macOS blocks it:
    open System Settings > Privacy & Security and click Open Anyway.
  EOS
end
