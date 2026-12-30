"""Builds the small Swift helpers, once for each version of their source."""

import hashlib
import shutil
import subprocess
from pathlib import Path


class CantBuild(Exception):
    """reason is "no_swift" or "failed"."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def build(source, folder, log, on_build=lambda: None, plist=None):
    """Compile source into folder/bin, unless that's already done. Returns the program's path."""
    name = source.stem + "-"
    code = hashlib.sha256(source.read_bytes() + (plist.read_bytes() if plist else b"")).hexdigest()[:12]
    target = Path(folder) / "bin" / (name + code)
    if target.exists():
        return target
    # The swiftc stub exists even without the tools, so ask xcrun for the real one.
    if not shutil.which("xcrun") or subprocess.run(["xcrun", "--find", "swiftc"], capture_output=True).returncode:
        raise CantBuild("no_swift")
    on_build()
    target.parent.mkdir(parents=True, exist_ok=True)
    fresh = Path(str(target) + ".new")
    extra = [part for word in ("-sectcreate", "__TEXT", "__info_plist", str(plist)) for part in ("-Xlinker", word)] if plist else []
    made = subprocess.run(["xcrun", "swiftc", "-O", "-swift-version", "5", str(source), "-o", str(fresh)] + extra,
                          capture_output=True, text=True)
    log.write_text(made.stderr)
    if made.returncode:
        raise CantBuild("failed")
    for old in target.parent.glob(name + "*"):
        if old != fresh:
            old.unlink()
    fresh.rename(target)
    return target
