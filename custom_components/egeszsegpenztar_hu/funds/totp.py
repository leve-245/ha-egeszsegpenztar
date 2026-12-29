"""Hitelesítő alkalmazás kódja (RFC 6238): 6 számjegy, 30 másodperc, SHA-1."""
from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import hmac
import time
from urllib.parse import parse_qs, urlsplit


def clean_secret(text: str) -> str | None:
    """A kulcs egységes alakja; otpauth:// címből is kiveszi. None, ha hibás."""
    text = text.strip()
    if text.lower().startswith("otpauth://"):
        text = parse_qs(urlsplit(text).query).get("secret", [""])[0]
    secret = "".join(text.split()).replace("-", "").rstrip("=").upper()
    try:
        return secret if len(_key(secret)) >= 10 else None
    except (binascii.Error, ValueError):
        return None


def _key(secret: str) -> bytes:
    return base64.b32decode(secret + "=" * (-len(secret) % 8))


def code(secret: str, now: float | None = None) -> str:
    """A most érvényes kód."""
    counter = int((time.time() if now is None else now) // 30)
    digest = hmac.new(_key(secret), counter.to_bytes(8, "big"), hashlib.sha1).digest()
    start = digest[-1] & 15
    return f"{(int.from_bytes(digest[start:start + 4], 'big') & 0x7FFFFFFF) % 1_000_000:06d}"


class AutoCode:
    """Belépésenként új kódot ad: ugyanazt a kódot a portálok másodszor nem fogadják el."""

    def __init__(self, secret: str) -> None:
        self._secret = secret
        self._used = 0

    async def __call__(self) -> str:
        """Ha a mostani kód már elment, megvárja a következőt."""
        if int(time.time() // 30) <= self._used:
            await asyncio.sleep((self._used + 1) * 30 - time.time() + 1)
        self._used = int(time.time() // 30)
        return code(self._secret, self._used * 30)
