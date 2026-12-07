import re
import sqlite3
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from src.db import user_repository as users
from src.utils import config
from src.utils.exceptions import AuthenticationError, ConflictError, ValidationError

USERNAME_RE = re.compile(r"^[a-z0-9_]{3,30}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_BYTES = 72  # bcrypt ki limit


# ---------- Password hashing ----------

def hash_password(password):
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password, password_hash):
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


# ---------- Registration ----------

def _validate_registration(username, email, password):
    if not USERNAME_RE.match(username):
        raise ValidationError(
            "Username must be 3-30 characters: lowercase letters, digits or underscore."
        )
    if not EMAIL_RE.match(email):
        raise ValidationError("Invalid email address.")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValidationError(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise ValidationError("Password is too long.")


def register_user(username, email, password, db_path=None):
    username = (username or "").strip().lower()
    email = (email or "").strip().lower()
    password = password or ""
    _validate_registration(username, email, password)

    if users.get_by_username(username, db_path):
        raise ConflictError("Username is already taken.")
    if users.get_by_email(email, db_path):
        raise ConflictError("Email is already registered.")

    try:
        user_id = users.create_user(username, email, hash_password(password), "student", db_path)
    except sqlite3.IntegrityError:
        raise ConflictError("Username or email is already registered.")
    return {"id": user_id, "username": username, "email": email, "role": "student"}


# ---------- JWT ----------

def create_token(user_id, role, expires_minutes=None):
    now = datetime.now(timezone.utc)
    minutes = config.JWT_EXPIRY_MINUTES if expires_minutes is None else expires_minutes
    payload = {
        "sub": str(user_id),
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=minutes),
    }
    return jwt.encode(payload, config.get_jwt_secret(), algorithm=config.JWT_ALGORITHM)


def decode_token(token):
    if not token or not isinstance(token, str):
        raise AuthenticationError("Authentication token is missing.")
    try:
        return jwt.decode(
            token,
            config.get_jwt_secret(),
            algorithms=[config.JWT_ALGORITHM],
            options={"require": ["exp", "iat", "sub"]},
        )
    except jwt.ExpiredSignatureError:
        raise AuthenticationError("Token has expired. Please log in again.")
    except jwt.InvalidTokenError:
        raise AuthenticationError("Invalid authentication token.")


# ---------- Login ----------

def login_user(username, password, db_path=None):
    username = (username or "").strip().lower()
    user = users.get_by_username(username, db_path)
    # Same message for unknown user aur wrong password (user enumeration se bachne ke liye)
    if not user or not verify_password(password or "", user["password_hash"]):
        raise AuthenticationError("Invalid username or password.")
    return create_token(user["id"], user["role"])


def get_current_user(token, db_path=None):
    """Token validate karke logged-in user wapas deta hai. Har protected kaam isse shuru hoga."""
    claims = decode_token(token)
    try:
        user_id = int(claims["sub"])
    except (ValueError, TypeError):
        raise AuthenticationError("Invalid authentication token.")
    user = users.get_by_id(user_id, db_path)
    if not user:
        raise AuthenticationError("User no longer exists.")
    return {
        "id": user["id"],
        "username": user["username"],
        "email": user["email"],
        "role": user["role"],
    }