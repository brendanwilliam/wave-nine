// Sends Wave Nine a small picture of the League HUD, ten times a second.
//
// It captures one strip at the bottom of the League game window, around your portrait,
// and writes it to standard output. It reads nothing else and never touches the game.
// macOS asks for Screen Recording permission the first time.

import AppKit
import CoreMedia
import CoreVideo
import Foundation
import ScreenCaptureKit

let writeLock = NSLock()

func send(_ line: String, _ body: [UInt8] = []) {
    writeLock.lock()
    defer { writeLock.unlock() }
    fputs(line + "\n", stdout)
    if !body.isEmpty { fwrite(body, 1, body.count, stdout) }
    fflush(stdout)
}

final class Grabber: NSObject, SCStreamOutput, SCStreamDelegate {
    var place = ""            // window size and the strip's position in it, in pixels
    var stopped = false

    func stream(_ stream: SCStream, didOutputSampleBuffer sample: CMSampleBuffer, of type: SCStreamOutputType) {
        guard type == .screen, sample.isValid, let picture = CMSampleBufferGetImageBuffer(sample) else { return }
        CVPixelBufferLockBaseAddress(picture, .readOnly)
        defer { CVPixelBufferUnlockBaseAddress(picture, .readOnly) }
        guard let base = CVPixelBufferGetBaseAddress(picture) else { return }
        let width = CVPixelBufferGetWidth(picture), height = CVPixelBufferGetHeight(picture)
        let stride = CVPixelBufferGetBytesPerRow(picture)
        var body = [UInt8](repeating: 0, count: width * height * 4)
        body.withUnsafeMutableBytes { out in
            for y in 0..<height {
                memcpy(out.baseAddress! + y * width * 4, base + y * stride, width * 4)
            }
        }
        send("FRAME \(width) \(height) \(place)", body)
    }

    func stream(_ stream: SCStream, didStopWithError error: Error) {
        stopped = true
    }
}

/// The game itself, not the League client it launches from.
func gameWindow(_ content: SCShareableContent) -> SCWindow? {
    let games = content.windows.filter { window in
        let name = (window.owningApplication?.applicationName ?? "").lowercased()
        let id = (window.owningApplication?.bundleIdentifier ?? "").lowercased()
        let league = name.contains("league of legends") || name.contains("leagueoflegends") || id.contains("leagueoflegends")
        let client = name.contains("client") && !name.contains("game") || id.contains("leagueclient")
        return league && !client && window.frame.width >= 1000 && window.frame.height >= 600
    }
    return games.max { $0.frame.width * $0.frame.height < $1.frame.width * $1.frame.height }
}

func findContent() async throws -> SCShareableContent {
    try await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: true)
}

func pause(_ seconds: Double) async {
    try? await Task.sleep(nanoseconds: UInt64(seconds * 1_000_000_000))
}

func run() async {
    var asked = false
    while true {
        if !CGPreflightScreenCaptureAccess() {
            if !asked { CGRequestScreenCaptureAccess() }
            asked = true
            send("STATUS permission")
            await pause(3)
            continue
        }
        do {
            let content = try await findContent()
            guard let window = gameWindow(content) else {
                send("STATUS no_window")
                await pause(3)
                continue
            }
            let frame = window.frame
            let middle = CGPoint(x: frame.midX, y: frame.midY)
            guard let display = content.displays.first(where: { $0.frame.contains(middle) }) ?? content.displays.first else {
                send("STATUS no_window")
                await pause(3)
                continue
            }
            // The strip that holds the portrait at any HUD size, in points.
            let strip = CGRect(x: (frame.midX - 0.36 * frame.height).rounded(), y: (frame.maxY - 0.135 * frame.height).rounded(),
                               width: (0.27 * frame.height).rounded(), height: (0.135 * frame.height).rounded())
            let filter = SCContentFilter(display: display, including: [window])
            var scale: CGFloat = 1
            if #available(macOS 14.0, *) { scale = CGFloat(filter.pointPixelScale) }

            let settings = SCStreamConfiguration()
            settings.sourceRect = strip.offsetBy(dx: -display.frame.minX, dy: -display.frame.minY)
            settings.width = Int(strip.width * scale)
            settings.height = Int(strip.height * scale)
            settings.minimumFrameInterval = CMTime(value: 1, timescale: 10)
            settings.pixelFormat = kCVPixelFormatType_32BGRA
            settings.colorSpaceName = CGColorSpace.sRGB
            settings.showsCursor = false

            let grabber = Grabber()
            grabber.place = [frame.width, frame.height, strip.minX - frame.minX, strip.minY - frame.minY]
                .map { String(format: "%.1f", Double($0 * scale)) }.joined(separator: " ")
            let stream = SCStream(filter: filter, configuration: settings, delegate: grabber)
            try stream.addStreamOutput(grabber, type: .screen, sampleHandlerQueue: DispatchQueue(label: "wavenine.frames"))
            try await stream.startCapture()
            send("STATUS capturing")
            while !grabber.stopped {
                await pause(2)
                guard let now = try? await findContent(), let same = gameWindow(now), same.windowID == window.windowID, same.frame == frame else { break }
            }
            try? await stream.stopCapture()
        } catch {
            send("STATUS error \(error.localizedDescription.replacingOccurrences(of: "\n", with: " "))")
            await pause(3)
        }
    }
}

_ = NSApplication.shared      // window capture needs a connection to the window server
Task { await run() }
dispatchMain()
