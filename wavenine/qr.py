"""A small QR code maker, enough for one web address (up to 106 letters)."""

# For versions 1 to 5 at the lowest error correction: data bytes, repair bytes.
SIZES = {1: (19, 7), 2: (34, 10), 3: (55, 15), 4: (80, 20), 5: (108, 26)}

EXP, LOG = [1] * 512, [0] * 256
for i in range(1, 512):
    EXP[i] = (EXP[i - 1] << 1) ^ (0x11D if EXP[i - 1] & 128 else 0)
for i in range(255):
    LOG[EXP[i]] = i


def _repair(data, count):
    poly = [1]
    for i in range(count):
        poly = [a ^ b for a, b in zip(poly + [0], [0] + [EXP[LOG[p] + i] if p else 0 for p in poly])]
    rest = list(data) + [0] * count
    for i in range(len(data)):
        lead = rest[i]
        if lead:
            for j, p in enumerate(poly):
                rest[i + j] ^= EXP[LOG[p] + LOG[lead]]
    return rest[len(data):]


def make(text):
    """Return rows of True (dark) and False (light)."""
    raw = text.encode()
    version = next((v for v, (room, _) in SIZES.items() if len(raw) + 2 <= room), None)
    if version is None:
        raise ValueError("too long for this QR code maker")
    room, repair = SIZES[version]
    bits = f"0100{len(raw):08b}" + "".join(f"{b:08b}" for b in raw) + "0000"
    data = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    data += [(0xEC, 0x11)[i % 2] for i in range(room - len(data))]
    stream = "".join(f"{b:08b}" for b in data + _repair(data, repair))

    n = 17 + 4 * version
    grid = [[None] * n for _ in range(n)]
    for top, left in ((0, 0), (0, n - 7), (n - 7, 0)):                  # the three big corner squares
        for y in range(-1, 8):
            for x in range(-1, 8):
                if 0 <= top + y < n and 0 <= left + x < n:
                    grid[top + y][left + x] = max(abs(y - 3), abs(x - 3)) in (0, 1, 3)
    if version > 1:                                                     # the small square
        for y in range(-2, 3):
            for x in range(-2, 3):
                grid[n - 7 + y][n - 7 + x] = max(abs(y), abs(x)) != 1
    for i in range(8, n - 8):
        grid[6][i] = grid[i][6] = i % 2 == 0

    code = 0b01000 << 10                                                # lowest correction, mask 0
    for i in range(14, 9, -1):
        if code >> i & 1:
            code ^= 0x537 << (i - 10)
    code = (0b01000 << 10 | code) ^ 0x5412
    for i in range(15):
        dark = bool(code >> i & 1)
        grid[i if i < 6 else i + 1 if i < 8 else n - 15 + i][8] = dark
        grid[8][n - 1 - i if i < 8 else 7 if i == 8 else 14 - i] = dark
    grid[n - 8][8] = True

    at, up, x = 0, True, n - 1
    while x > 0:
        if x == 6:
            x -= 1
        for y in range(n - 1, -1, -1) if up else range(n):
            for col in (x, x - 1):
                if grid[y][col] is None:
                    bit = at < len(stream) and stream[at] == "1"
                    grid[y][col] = bit != ((y + col) % 2 == 0)
                    at += 1
        up, x = not up, x - 2
    return grid


def path(grid):
    """The dark squares as one SVG path, one unit each."""
    return "".join(f"M{x} {y}h1v1h-1z" for y, row in enumerate(grid) for x, dark in enumerate(row) if dark)
