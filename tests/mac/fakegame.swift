// Stands in for League when checking the overlay on a Mac. It fills the screen in the ways a game can,
// and prints whether the overlay is really in front of it.

import AppKit

func say(_ text: String) { print(text); fflush(stdout) }

final class Game: NSObject, NSApplicationDelegate {
    let window = NSWindow(contentRect: NSScreen.screens[0].frame, styleMask: [.borderless, .resizable], backing: .buffered, defer: false)
    var ticks = 0, stage = "borderless"

    func applicationDidFinishLaunching(_ note: Notification) {
        window.backgroundColor = NSColor(red: 0.2, green: 0.35, blue: 0.3, alpha: 1)
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        Timer.scheduledTimer(timeInterval: 1, target: self, selector: #selector(tick), userInfo: nil, repeats: true)
    }

    @objc func tick() {
        ticks += 1
        if ticks % 8 == 0 { say("\(stage): overlay \(overlayIsAbove() ? "above" : "HIDDEN")") }
        switch ticks {
        case 8:                                   // what full-screen games do when you click into them
            stage = "takeover"
            window.level = NSWindow.Level(rawValue: Int(CGShieldingWindowLevel()))
            window.orderFrontRegardless()
        case 16:
            stage = "back to borderless"
            window.level = .normal
        case 24:
            stage = "own space"
            window.styleMask = [.titled, .resizable]
            window.collectionBehavior = [.fullScreenPrimary]
            window.toggleFullScreen(nil)
        case 33: exit(0)
        default: break
        }
    }

    func overlayIsAbove() -> Bool {
        let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly], kCGNullWindowID) as? [[String: Any]] ?? []
        for info in list {                        // front to back
            let owner = info[kCGWindowOwnerName as String] as? String ?? ""
            if owner.contains("Wave Nine") || owner.contains("waveoverlay") { return true }
            if info[kCGWindowOwnerPID as String] as? pid_t == ProcessInfo.processInfo.processIdentifier { return false }
        }
        return false
    }
}

let app = NSApplication.shared
app.setActivationPolicy(.regular)
let game = Game()
app.delegate = game
app.run()
