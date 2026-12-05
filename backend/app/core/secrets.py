"""At-rest encryption for provider credentials.

Uses Fernet (AES-128-CBC + HMAC-SHA256) from ``cryptography``. The data key is
either supplied through ``KEY_ENCRYPTION_KEY`` (any high-entropy string) or
generated once and stored next to the database with 0600 permissions. Values
written before this module existed are transparently migrated on startup.
"""

from __future__ import annotations

import base64
import hashlib
import logging
import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from app.config import settings

_PREFIX = "enc:v1:"
logger = logging.getLogger(__name__)


def _key_path() -> Path:
    return settings.db_path.parent / ".key"


def _make_fernet() -> Fernet:
    if settings.key_encryption_key:
        raw = hashlib.sha256(settings.key_encryption_key.encode("utf-8")).digest()
    else:
        path = _key_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            raw = path.read_bytes().strip()
        else:
            raw = Fernet.generate_key()
            path.write_bytes(raw)
        try:
            os.chmod(path, 0o600)
        except OSError:  # Windows ignores POSIX mode bits; ACLs are the OS concern
            pass
    try:
        return Fernet(base64.urlsafe_b64encode(raw) if len(raw) != 44 else raw)
    except Exception as exc:  # pragma: no cover - configuration error
        raise RuntimeError("KEY_ENCRYPTION_KEY is not a valid Fernet key") from exc


_fernet: Fernet | None = None


def _cipher() -> Fernet:
    global _fernet
    if _fernet is None:
        _fernet = _make_fernet()
    return _fernet


def encrypt_secret(value: str | None) -> str | None:
    if not value or value.startswith(_PREFIX):
        return value
    return _PREFIX + _cipher().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_secret(value: str | None) -> str | None:
    if not value or not value.startswith(_PREFIX):
        return value
    try:
        return _cipher().decrypt(value[len(_PREFIX) :].encode("ascii")).decode("utf-8")
    except InvalidToken:
        logger.warning("Stored provider credential could not be decrypted")
        return None


async def migrate_plaintext_keys() -> None:
    """Encrypt legacy plaintext keys and tighten the database file mode."""
    from app.db.database import connection

    db_path = settings.db_path
    try:
        os.chmod(db_path, 0o600)
    except OSError:
        pass
    if not db_path.exists():
        return
    async with connection() as db:
        async with db.execute("SELECT id, api_key FROM providers") as cur:
            rows = await cur.fetchall()
        pending = [
            (encrypt_secret(row["api_key"]), row["id"])
            for row in rows
            if row["api_key"] and not row["api_key"].startswith(_PREFIX)
        ]
        if pending:
            await db.executemany("UPDATE providers SET api_key=? WHERE id=?", pending)
            await db.commit()
            logger.info("Encrypted %d legacy provider credentials", len(pending))
