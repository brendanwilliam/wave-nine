// Floats Wave Nine's counts over the League window.
//
// It's an ordinary see-through window that sits above the game and lets every click through.
// It adds nothing to the game, reads nothing from it, and only asks macOS where its window is.
//
// Arguments: address, spot (tl, tc, tr or bl), width and height at a 1440-tall game, "demo" or "game"

import AppKit
import WebKit

setvbuf(stdout, nil, _IOLBF, 0)
let args = CommandLine.arguments
guard args.count == 6, let page = URL(string: args[1]), let baseWidth = Double(args[3]), let baseHeight = Double(args[4]) else { exit(2) }
let baseSize = CGSize(width: CGFloat(baseWidth), height: CGFloat(baseHeight))
let spot = args[2], isDemo = args[5] == "demo"

func send(_ line: String) {
    print(line)
    fflush(stdout)
}

final class Overlay: NSObject, NSApplicationDelegate, WKNavigationDelegate {
    let panel = NSPanel(contentRect: NSRect(origin: .zero, size: baseSize),
                        styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
    let web = WKWebView(frame: .zero)
    let mine = ProcessInfo.processInfo.processIdentifier
    var said = ""
    var known: [pid_t: Bool] = [:]        // which apps are the League game

    func applicationDidFinishLaunching(_ note: Notification) {
        panel.level = .screenSaver
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = false
        panel.ignoresMouseEvents = true   // clicks go to the game
        panel.hidesOnDeactivate = false
        web.setValue(false, forKey: "drawsBackground")
        web.navigationDelegate = self
        panel.contentView = web
        reload()
        Timer.scheduledTimer(timeInterval: 0.25, target: self, selector: #selector(follow), userInfo: nil, repeats: true)
        follow()
    }

    func say(_ line: String) {
        if line != said { said = line; send(line) }
    }

    func isGame(_ pid: pid_t, _ owner: String) -> Bool {
        if let seen = known[pid] { return seen }
        let name = owner.lowercased(), id = (NSRunningApplication(processIdentifier: pid)?.bundleIdentifier ?? "").lowercased()
        let league = name.contains("league of legends") || name.contains("leagueoflegends") || id.contains("leagueoflegends")
        let client = name.contains("client") && !name.contains("game") || id.contains("leagueclient")
        known[pid] = league && !client
        return league && !client
    }

    /// Where the game is, from the top left of the main screen, and what's in front of it.
    func gameArea() -> (area: CGRect, front: [CGRect])? {
        if isDemo {
            guard let screen = NSScreen.screens.first else { return nil }
            let seen = screen.visibleFrame
            return (CGRect(x: seen.minX, y: screen.frame.height - seen.maxY, width: seen.width, height: seen.height), [])
        }
        let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]] ?? []
        var front: [CGRect] = []
        for info in list {                // front to back
            guard let pid = info[kCGWindowOwnerPID as String] as? pid_t, pid != mine,
                  let box = info[kCGWindowBounds as String] as? NSDictionary,
                  let area = CGRect(dictionaryRepresentation: box as CFDictionary) else { continue }
            if isGame(pid, info[kCGWindowOwnerName as String] as? String ?? "") {
                if area.width >= 800 && area.height >= 500 { return (area, front) }
            } else if info[kCGWindowLayer as String] as? Int == 0 && (info[kCGWindowAlpha as String] as? Double ?? 1) > 0 {
                front.append(area)
            }
        }
        return nil
    }

    @objc func follow() {
        guard let (game, front) = gameArea(), let main = NSScreen.screens.first else {
            panel.orderOut(nil)
            say("STATUS waiting")
            return
        }
        let scale = min(1.6, max(0.62, game.height / 1440)), gap = 0.01 * game.height
        let width = (baseSize.width * scale).rounded(), height = (baseSize.height * scale).rounded()
        var x = game.minX + gap, y = game.minY + gap
        switch spot {
        case "tc": x = game.midX - width / 2
        case "tr": x = game.maxX - width - gap; y = game.minY + 0.06 * game.height     // under the score
        case "bl": y = game.maxY - height - gap
        default: break
        }
        let place = CGRect(x: x.rounded(), y: y.rounded(), width: width, height: height)
        if front.contains(where: { $0.intersects(place) }) {     // another app covers this part of the game
            panel.orderOut(nil)
            say("STATUS covered")
            return
        }
        let target = NSRect(x: place.minX, y: main.frame.height - place.maxY, width: width, height: height)
        if panel.frame != target { panel.setFrame(target, display: true) }
        if !panel.isVisible { panel.orderFrontRegardless() }
        say("STATUS showing over \(Int(game.width))x\(Int(game.height)) at \(Int(game.minX)),\(Int(game.minY))")
    }

    @objc func reload() { web.load(URLRequest(url: page)) }

    func webView(_ web: WKWebView, didFinish navigation: WKNavigation!) { send("PAGE loaded") }

    func again(_ error: Error) {
        send("PAGE failed: \(error.localizedDescription.replacingOccurrences(of: "\n", with: " "))")
        perform(#selector(reload), with: nil, afterDelay: 2)
    }
    func webView(_ web: WKWebView, didFail navigation: WKNavigation!, withError error: Error) { again(error) }
    func webView(_ web: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) { again(error) }
    func webViewWebContentProcessDidTerminate(_ web: WKWebView) { reload() }
}

// Wave Nine holds the other end of standard input, so this closes when it does.
DispatchQueue.global().async {
    while readLine() != nil {}
    exit(0)
}

let app = NSApplication.shared
app.setActivationPolicy(.accessory)       // no Dock icon, and it never takes focus from the game
let overlay = Overlay()
app.delegate = overlay
app.run()
