"""Your own minion pictures. They stay in ~/.wavenine/art and are never part of the app."""

from pathlib import Path

KINDS = ("caster", "cannon", "melee")
MAX_BYTES = 8_000_000


def kind_of_image(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png", "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg", "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp", "image/webp"
    return None


class Art:
    def __init__(self, folder):
        self.folder = Path(folder)

    def find(self, kind):
        return next((p for p in sorted(self.folder.glob(f"{kind}.*"))
                     if p.suffix in (".png", ".jpg", ".webp")), None) if kind in KINDS else None

    def versions(self):
        found = {k: self.find(k) for k in KINDS}
        return {k: p.stat().st_mtime_ns // 1_000_000 for k, p in found.items() if p}

    def read(self, kind):
        path = self.find(kind)
        if path is None:
            return None
        data = path.read_bytes()
        image = kind_of_image(data)
        return (data, image[1]) if image else None

    def save(self, kind, data):
        image = kind_of_image(data)
        if kind not in KINDS or image is None:
            return False
        self.folder.mkdir(parents=True, exist_ok=True)
        self.remove(kind)
        (self.folder / f"{kind}.{image[0]}").write_bytes(data)
        return True

    def remove(self, kind):
        path = self.find(kind)
        while path:
            path.unlink()
            path = self.find(kind)
