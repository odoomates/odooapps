"""File checksums computed the way cloud storages report them, to check an upload.

* Dropbox ``content_hash``: SHA-256 of the SHA-256 digests of each 4 MiB block.
* OneDrive ``quickXorHash``: 160-bit XOR of the bytes, each byte rotated by 11 bits
  more than the previous one, then the length XORed into the last 8 bytes.
"""
import base64
import hashlib

DROPBOX_BLOCK = 4 * 1024 * 1024
READ_SIZE = 8 * 1024 * 1024

QX_WIDTH = 160  # bits, and also the stride in bytes after which the rotation repeats
QX_SHIFT = 11
QX_MASK = (1 << QX_WIDTH) - 1
# bytes per fold: 160 * 2**16 = 10 MiB, a power-of-two number of 160-byte rows
QX_FOLD_ROWS = 1 << 16


def dropbox_content_hash(path):
    total = hashlib.sha256()
    with open(path, 'rb') as f:
        while block := f.read(DROPBOX_BLOCK):
            total.update(hashlib.sha256(block).digest())
    return total.hexdigest()


def _fold_rows(data):
    """XOR of the 160-byte rows of ``data`` (length a multiple of 160): one row."""
    rows = len(data) // QX_WIDTH
    size = 1
    while size < rows:
        size *= 2
    value = int.from_bytes(data, 'little')
    bits = size * QX_WIDTH * 8
    while bits > QX_WIDTH * 8:
        bits //= 2
        value = (value & ((1 << bits) - 1)) ^ (value >> bits)
    return value.to_bytes(QX_WIDTH, 'little')


class QuickXorHash:

    def __init__(self):
        self.columns = bytearray(QX_WIDTH)  # XOR of the bytes at each position modulo 160
        self.length = 0

    def update(self, data):
        offset = self.length % QX_WIDTH
        self.length += len(data)
        view = memoryview(data)
        if offset:
            head = view[:QX_WIDTH - offset]
            for i, byte in enumerate(head):
                self.columns[offset + i] ^= byte
            view = view[len(head):]
        step = QX_WIDTH * QX_FOLD_ROWS
        while len(view):
            chunk = bytes(view[:step])
            view = view[len(chunk):]
            whole = len(chunk) - len(chunk) % QX_WIDTH
            if whole:
                folded = _fold_rows(chunk[:whole])
                self.columns = bytearray(a ^ b for a, b in zip(self.columns, folded, strict=True))
            for i, byte in enumerate(chunk[whole:]):
                self.columns[i] ^= byte

    def digest(self):
        register = 0
        for position, byte in enumerate(self.columns):
            if byte:
                shift = (position * QX_SHIFT) % QX_WIDTH
                register ^= ((byte << shift) | (byte >> (QX_WIDTH - shift))) & QX_MASK
        out = bytearray(register.to_bytes(QX_WIDTH // 8, 'little'))
        for i, byte in enumerate(self.length.to_bytes(8, 'little')):
            out[QX_WIDTH // 8 - 8 + i] ^= byte
        return bytes(out)

    def b64digest(self):
        return base64.b64encode(self.digest()).decode()


def quickxor_hash(path):
    hasher = QuickXorHash()
    with open(path, 'rb') as f:
        while chunk := f.read(READ_SIZE):
            hasher.update(chunk)
    return hasher.b64digest()
