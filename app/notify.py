"""Notifications that arrive even when the app is closed (the Web Push standard).

The browser gives each device a private address. We sign messages with our own key pair, which is
made the first time and kept in the data folder.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from py_vapid import Vapid02
from pywebpush import WebPushException, webpush

from app import db

log = logging.getLogger("career.notify")
# Only the real push services. Anything else could make our server call a private address.
HOSTS = re.compile(r"(fcm\.googleapis\.com|[\w.-]+\.push\.services\.mozilla\.com|"
                   r"web\.push\.apple\.com|[\w.-]+\.push\.apple\.com|"
                   r"[\w.-]+\.notify\.windows\.com)", re.I)


def _key() -> Vapid02:
    place = Path(db.path()).with_name("push_key.pem")
    if not place.exists():
        key = Vapid02()
        key.generate_keys()
        handle = os.open(place, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(handle, "wb") as out:
            out.write(key.private_pem())
    return Vapid02.from_file(str(place))


def public_key() -> str:
    raw = _key().public_key.public_bytes(serialization.Encoding.X962,
                                         serialization.PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def add_device(user_id: int, endpoint: str, keys: dict) -> None:
    parts = urlsplit(endpoint)
    if parts.scheme != "https" or not HOSTS.fullmatch(parts.hostname or "") or parts.port:
        raise ValueError("This browser's notifications aren't supported.")
    with db.connect() as conn:
        conn.execute("INSERT OR REPLACE INTO devices VALUES (?,?,?)",
                     (endpoint, user_id, json.dumps(keys)))


def send(user_id: int, title: str, body: str) -> int:
    """Send to every device the person turned on. Forget devices that no longer exist."""
    with db.connect() as conn:
        devices = conn.execute("SELECT * FROM devices WHERE user_id=?", (user_id,)).fetchall()
    sent = 0
    for device in devices:
        try:
            webpush({"endpoint": device["endpoint"], "keys": json.loads(device["keys"])},
                    json.dumps({"title": title, "body": body}), vapid_private_key=_key(),
                    vapid_claims={"sub": os.getenv("CAREER_CONTACT",
                                                   "mailto:notifications@example.com")},
                    ttl=6 * 60 * 60, timeout=15)
            sent += 1
        except WebPushException as exc:
            gone = exc.response is not None and exc.response.status_code in (404, 410)
            if gone:
                with db.connect() as conn:
                    conn.execute("DELETE FROM devices WHERE endpoint=?", (device["endpoint"],))
            else:
                log.warning("A notification failed: %s", getattr(exc.response, "status_code", "?"))
        except OSError as exc:
            log.warning("A notification failed: %s", type(exc).__name__)
    return sent
