#!/usr/bin/env python3
"""Encryption of backup files: AES-256-GCM in segments, key derived from a passphrase.

File layout (all integers big endian)::

    header   b"OMBK" | version (1) | scrypt log2(n) (1) | r (1) | p (1) | salt (16)
             | nonce prefix (7) | segment size (4)
    segments each: AES-GCM(segment) + tag (16); the nonce is the prefix, the segment
             counter (4) and a last-segment flag (1); the header is the associated data.

Segments keep the memory use flat for any size of backup and stay far below the GCM
limit per nonce; the last-segment flag makes a truncated file fail to decrypt.

This file needs only the Python standard library and ``cryptography``, so it also
decrypts a backup on a machine without Odoo::

    python3 backup_crypto.py backup.zip.enc backup.zip

The passphrase is asked for, or read from the OM_BACKUP_PASSPHRASE environment variable.
"""
import base64
import hashlib
import os
import struct
import sys

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

MAGIC = b'OMBK'
VERSION = 1
SEGMENT_SIZE = 1024 * 1024
TAG_SIZE = 16
HEADER_STRUCT = struct.Struct('>4sBBBB16s7sI')
HEADER_SIZE = HEADER_STRUCT.size
SCRYPT_LOG2_N = 15
SCRYPT_R = 8
SCRYPT_P = 1
ENCRYPTED_SUFFIX = '.enc'


class DecryptionError(ValueError):
    pass


def derive_key(passphrase, salt, log2_n=SCRYPT_LOG2_N, r=SCRYPT_R, p=SCRYPT_P):
    if not passphrase:
        raise ValueError("An empty passphrase cannot encrypt or decrypt a backup.")
    if isinstance(passphrase, str):
        passphrase = passphrase.encode('utf-8')
    return Scrypt(salt=salt, length=32, n=2 ** log2_n, r=r, p=p, backend=default_backend()).derive(passphrase)


def _nonce(prefix, counter, last):
    if counter >= 2 ** 32:
        raise ValueError("Backup too large for one encrypted file.")
    return prefix + struct.pack('>IB', counter, 1 if last else 0)


class EncryptingWriter:
    """File-like object: encrypts what is written to it into ``fileobj``.

    ``close()`` writes the last segment; it does not close ``fileobj``.
    """

    def __init__(self, fileobj, passphrase, segment_size=SEGMENT_SIZE):
        salt = os.urandom(16)
        self._prefix = os.urandom(7)
        self._segment_size = segment_size
        self._header = HEADER_STRUCT.pack(
            MAGIC, VERSION, SCRYPT_LOG2_N, SCRYPT_R, SCRYPT_P, salt, self._prefix, segment_size)
        self._aead = AESGCM(derive_key(passphrase, salt))
        self._fileobj = fileobj
        self._buffer = bytearray()
        self._counter = 0
        self._closed = False
        fileobj.write(self._header)

    def _emit(self, data, last):
        nonce = _nonce(self._prefix, self._counter, last)
        self._fileobj.write(self._aead.encrypt(nonce, bytes(data), self._header))
        self._counter += 1

    def write(self, data):
        if self._closed:
            raise ValueError("write to a closed encrypted stream")
        self._buffer += data
        # keep at least one byte back so the last segment is always written by close()
        while len(self._buffer) > self._segment_size:
            self._emit(self._buffer[:self._segment_size], last=False)
            del self._buffer[:self._segment_size]
        return len(data)

    def flush(self):
        self._fileobj.flush()

    def close(self):
        if not self._closed:
            self._emit(self._buffer, last=True)
            self._buffer = bytearray()
            self._closed = True
            self._fileobj.flush()


def read_header(fileobj):
    header = fileobj.read(HEADER_SIZE)
    if len(header) != HEADER_SIZE:
        raise DecryptionError("Not an encrypted backup (file too short).")
    magic, version, log2_n, r, p, salt, prefix, segment_size = HEADER_STRUCT.unpack(header)
    if magic != MAGIC:
        raise DecryptionError("Not an encrypted backup (unknown file header).")
    if version != VERSION:
        raise DecryptionError("Unsupported encrypted backup version %s." % version)
    if not (10 <= log2_n <= 22 and 1 <= r <= 32 and 1 <= p <= 16 and 1024 <= segment_size <= 64 * 1024 * 1024):
        raise DecryptionError("Damaged encrypted backup header.")
    return header, log2_n, r, p, salt, prefix, segment_size


def is_encrypted(fileobj):
    pos = fileobj.tell()
    try:
        return fileobj.read(4) == MAGIC
    finally:
        fileobj.seek(pos)


def decrypt_stream(src, dst, passphrase):
    """Decrypt ``src`` into ``dst`` (file objects). Raises DecryptionError on a wrong
    passphrase, a damaged file or a truncated file."""
    header, log2_n, r, p, salt, prefix, segment_size = read_header(src)
    aead = AESGCM(derive_key(passphrase, salt, log2_n, r, p))
    chunk_size = segment_size + TAG_SIZE
    counter = 0
    current = src.read(chunk_size)
    while True:
        following = src.read(chunk_size) if len(current) == chunk_size else b''
        last = not following
        if len(current) < TAG_SIZE:
            raise DecryptionError("Encrypted backup is truncated.")
        try:
            dst.write(aead.decrypt(_nonce(prefix, counter, last), current, header))
        except InvalidTag:
            if counter == 0:
                raise DecryptionError("Wrong passphrase, or the encrypted backup is damaged.") from None
            raise DecryptionError("The encrypted backup is damaged or truncated.") from None
        if last:
            break
        counter += 1
        current = following


class HashingWriter:
    """File-like object that counts and hashes (SHA-256 and MD5) what goes through it."""

    def __init__(self, fileobj):
        self._fileobj = fileobj
        self.sha256 = hashlib.sha256()
        self.md5 = hashlib.md5(usedforsecurity=False)
        self.size = 0

    def write(self, data):
        self._fileobj.write(data)
        self.sha256.update(data)
        self.md5.update(data)
        self.size += len(data)
        return len(data)

    def flush(self):
        self._fileobj.flush()


def file_digests(path, chunk_size=SEGMENT_SIZE):
    sha256 = hashlib.sha256()
    md5 = hashlib.md5(usedforsecurity=False)
    size = 0
    with open(path, 'rb') as f:
        while chunk := f.read(chunk_size):
            sha256.update(chunk)
            md5.update(chunk)
            size += len(chunk)
    return size, sha256.hexdigest(), md5.hexdigest()


class SecretBox:
    """Encrypts the stored secrets (passwords, keys, tokens) with a key kept outside
    the database. ``aad`` binds a value to its record and field."""

    PREFIX = 'omsb1:'

    def __init__(self, key_material):
        if isinstance(key_material, str):
            key_material = key_material.encode('utf-8')
        self._aead = AESGCM(hashlib.sha256(b'om_database_backup.secrets\x00' + key_material).digest())

    def encrypt(self, value, aad):
        nonce = os.urandom(12)
        data = self._aead.encrypt(nonce, value.encode('utf-8'), aad.encode('utf-8'))
        return self.PREFIX + base64.b64encode(nonce + data).decode('ascii')

    def decrypt(self, token, aad):
        if not token or not token.startswith(self.PREFIX):
            raise DecryptionError("Unknown secret format.")
        raw = base64.b64decode(token[len(self.PREFIX):])
        try:
            return self._aead.decrypt(raw[:12], raw[12:], aad.encode('utf-8')).decode('utf-8')
        except InvalidTag:
            raise DecryptionError(
                "A stored secret cannot be read with this server's key (database moved to "
                "another server, or the key changed). Enter the secret again.") from None


def _main(argv):
    if len(argv) != 3:
        sys.stderr.write("usage: backup_crypto.py <encrypted backup> <output file>\n")
        return 2
    passphrase = os.environ.get('OM_BACKUP_PASSPHRASE')
    if not passphrase:
        import getpass
        passphrase = getpass.getpass("Backup passphrase: ")
    src_path, dst_path = argv[1], argv[2]
    if os.path.exists(dst_path):
        sys.stderr.write("%s already exists, not overwritten.\n" % dst_path)
        return 2
    tmp_path = dst_path + '.part'
    try:
        with open(src_path, 'rb') as src, open(tmp_path, 'wb') as dst:
            decrypt_stream(src, dst, passphrase)
    except DecryptionError as e:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        sys.stderr.write("%s\n" % e)
        return 1
    os.replace(tmp_path, dst_path)
    sys.stdout.write("Decrypted into %s\n" % dst_path)
    return 0


if __name__ == '__main__':
    sys.exit(_main(sys.argv))
