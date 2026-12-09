"""Encrypted storage for client returns.

One SQLite file holds every record as an AES-256-GCM ciphertext. Nothing about a client is
stored in the clear: not names, not the kind of record, not the number of facts. The only
plaintext in the file is what is needed to unlock it (salt, key-derivation settings and the
wrapped data key) and each record's random id and timestamps.

Keys: the passphrase goes through scrypt to make a key-encryption key, which unwraps a random
256-bit data key. Changing the passphrase rewraps the data key; records are not rewritten.
Each record is bound to its own id, so ciphertexts cannot be swapped between rows unnoticed.

What this does not do: it cannot protect a return while the vault is unlocked on a compromised
machine, and a lost passphrase cannot be recovered. Back up the file; keep the passphrase
somewhere other than the Mac.

The build plan named SQLCipher. This uses the `cryptography` package instead because it
installs everywhere without a custom SQLite build; the protection of data at rest is equivalent
for this use (authenticated AES-256 with a passphrase-derived key).
"""
import json
import os
import secrets
import sqlite3
import time
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

FORMAT = 1
SCRYPT_N = 2 ** 17  # OWASP's recommended minimum work factor for scrypt with r=8, p=1
MIN_PASSPHRASE = 12


class VaultError(Exception):
    pass


class WrongPassphrase(VaultError):
    pass


def _kek(passphrase: str, salt: bytes, n: int) -> bytes:
    return Scrypt(salt=salt, length=32, n=n, r=8, p=1).derive(passphrase.encode("utf-8"))


class Vault:
    def __init__(self, db: sqlite3.Connection, key: bytes):
        self._db, self._key = db, AESGCM(key)

    # -- opening

    @classmethod
    def create(cls, path: str | Path, passphrase: str, *, scrypt_n: int = SCRYPT_N) -> "Vault":
        path = Path(path)
        if path.exists():
            raise VaultError(f"{path} already exists")
        if len(passphrase) < MIN_PASSPHRASE:
            raise VaultError(f"the passphrase needs at least {MIN_PASSPHRASE} characters")
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)  # owner-only from the start
        os.close(fd)
        db = cls._connect(path)
        db.executescript(
            "CREATE TABLE meta (key TEXT PRIMARY KEY, value BLOB NOT NULL);"
            "CREATE TABLE records (id TEXT PRIMARY KEY, nonce BLOB NOT NULL, body BLOB NOT NULL,"
            " created REAL NOT NULL, updated REAL NOT NULL);")
        salt, key, nonce = secrets.token_bytes(16), secrets.token_bytes(32), secrets.token_bytes(12)
        wrapped = AESGCM(_kek(passphrase, salt, scrypt_n)).encrypt(nonce, key, b"ledgerline-data-key")
        db.executemany("INSERT INTO meta VALUES (?, ?)", [
            ("format", str(FORMAT).encode()), ("scrypt_n", str(scrypt_n).encode()),
            ("salt", salt), ("key_nonce", nonce), ("key", wrapped)])
        db.commit()
        return cls(db, key)

    @classmethod
    def open(cls, path: str | Path, passphrase: str) -> "Vault":
        if not Path(path).exists():
            raise VaultError(f"{path} does not exist")
        db = cls._connect(Path(path))
        meta = dict(db.execute("SELECT key, value FROM meta"))
        if int(meta["format"]) != FORMAT:
            raise VaultError("this file was written by a different version")
        try:
            key = AESGCM(_kek(passphrase, meta["salt"], int(meta["scrypt_n"]))).decrypt(
                meta["key_nonce"], meta["key"], b"ledgerline-data-key")
        except InvalidTag:
            db.close()
            raise WrongPassphrase("wrong passphrase") from None
        return cls(db, key)

    @staticmethod
    def _connect(path: Path) -> sqlite3.Connection:
        db = sqlite3.connect(path, check_same_thread=False)
        db.execute("PRAGMA secure_delete = ON")   # overwrite deleted rows
        db.execute("PRAGMA journal_mode = DELETE")
        return db

    def close(self) -> None:
        self._db.close()
        self._key = None  # type: ignore[assignment]

    def change_passphrase(self, old: str, new: str) -> None:
        if len(new) < MIN_PASSPHRASE:
            raise VaultError(f"the passphrase needs at least {MIN_PASSPHRASE} characters")
        meta = dict(self._db.execute("SELECT key, value FROM meta"))
        n = int(meta["scrypt_n"])
        try:
            key = AESGCM(_kek(old, meta["salt"], n)).decrypt(meta["key_nonce"], meta["key"], b"ledgerline-data-key")
        except InvalidTag:
            raise WrongPassphrase("wrong passphrase") from None
        salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
        wrapped = AESGCM(_kek(new, salt, n)).encrypt(nonce, key, b"ledgerline-data-key")
        with self._db:
            self._db.executemany("UPDATE meta SET value = ? WHERE key = ?",
                                 [(salt, "salt"), (nonce, "key_nonce"), (wrapped, "key")])

    # -- records: {"kind": ..., "data": ...}; the kind is inside the ciphertext

    def put(self, kind: str, data: Any, record_id: str | None = None) -> str:
        record_id = record_id or secrets.token_hex(16)
        nonce = secrets.token_bytes(12)
        body = self._key.encrypt(nonce, json.dumps({"kind": kind, "data": data}).encode(), record_id.encode())
        now = time.time()
        with self._db:
            self._db.execute(
                "INSERT INTO records VALUES (?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET"
                " nonce = excluded.nonce, body = excluded.body, updated = excluded.updated",
                (record_id, nonce, body, now, now))
        return record_id

    def _open_row(self, record_id: str, nonce: bytes, body: bytes) -> dict:
        try:
            return json.loads(self._key.decrypt(nonce, body, record_id.encode()))
        except InvalidTag:
            raise VaultError(f"record {record_id} is damaged or was tampered with") from None

    def get(self, record_id: str, kind: str | None = None) -> Any:
        row = self._db.execute("SELECT nonce, body FROM records WHERE id = ?", (record_id,)).fetchone()
        if row is None:
            raise KeyError(record_id)
        record = self._open_row(record_id, *row)
        if kind is not None and record["kind"] != kind:
            raise KeyError(record_id)
        return record["data"]

    def all(self, kind: str) -> dict[str, Any]:
        """Every record of a kind, by id. Decrypts the whole file; fine for a small practice."""
        out = {}
        for record_id, nonce, body in self._db.execute("SELECT id, nonce, body FROM records ORDER BY created"):
            record = self._open_row(record_id, nonce, body)
            if record["kind"] == kind:
                out[record_id] = record["data"]
        return out

    def delete(self, record_id: str) -> None:
        with self._db:
            self._db.execute("DELETE FROM records WHERE id = ?", (record_id,))
