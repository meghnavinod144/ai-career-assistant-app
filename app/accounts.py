"""User accounts: create an account with name, email and password, then sign in.

Passwords are never stored. Only a scrypt "hash" is kept: a scrambled fingerprint that
can check a password but can't be turned back into it. Each password gets its own random
"salt", so two people with the same password still get different hashes.

"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3

from app import db

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD = 10
SCRYPT = {"n": 2**14, "r": 8, "p": 1}


class AccountError(ValueError):
    """The details can't be used. The message is safe to show to the person."""


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, dklen=32, **SCRYPT)
    return f"scrypt${SCRYPT['n']}${SCRYPT['r']}${SCRYPT['p']}${salt.hex()}${digest.hex()}"


def password_matches(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt, expected = stored.split("$")
        digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), dklen=32,
                                n=int(n), r=int(r), p=int(p))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest.hex(), expected)


# Checked against when an email isn't registered, so a wrong email takes as long as a wrong
# password. Otherwise the timing would reveal which emails have accounts.
_DECOY = hash_password(secrets.token_hex(16))


def clean_email(email: str) -> str:
    cleaned = str(email or "").strip().lower()
    if len(cleaned) > 254 or not EMAIL.match(cleaned):
        raise AccountError("Enter a valid email address.")
    return cleaned


def clean_name(name: str) -> str:
    cleaned = " ".join(str(name or "").split())
    if not 2 <= len(cleaned) <= 60 or not cleaned.isprintable():
        raise AccountError("Enter your name (2 to 60 characters).")
    return cleaned


def check_password_rules(password: str, email: str) -> None:
    if len(password or "") < MIN_PASSWORD:
        raise AccountError(f"Use at least {MIN_PASSWORD} characters for your password.")
    if len(password) > 200:
        raise AccountError("That password is too long.")
    if password.lower() == email.lower() or len(set(password)) < 4:
        raise AccountError("Choose a password that's harder to guess.")


def _public(row: sqlite3.Row) -> dict:
    return {"id": row["id"], "email": row["email"], "name": row["full_name"]}


def create_account(name: str, email: str, password: str) -> dict:
    full_name, address = clean_name(name), clean_email(email)
    check_password_rules(password, address)
    with db.connect() as conn:
        try:
            conn.execute("INSERT INTO users (email,full_name,password_hash,created_at) "
                         "VALUES (?,?,?,?)",
                         (address, full_name, hash_password(password), db.now()))
        except sqlite3.IntegrityError as exc:
            raise AccountError("An account with that email already exists. Sign in instead.") \
                from exc
    return find(address)


def sign_in(email: str, password: str) -> dict | None:
    """Return the account if the email and password match, otherwise None."""
    address = str(email or "").strip().lower()
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE email=?", (address,)).fetchone()
    matches = password_matches(str(password or ""), row["password_hash"] if row else _DECOY)
    return _public(row) if row and matches else None


def find(email: str) -> dict | None:
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    return _public(row) if row else None


def delete_account(user_id: int) -> None:
    """Delete the account. The database removes everything that belongs to it."""
    with db.connect() as conn:
        conn.execute("DELETE FROM users WHERE id=?", (user_id,))
