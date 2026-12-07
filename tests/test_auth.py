import jwt
import pytest

from src.db import user_repository as users
from src.services import auth_service as auth
from src.utils import config
from src.utils.exceptions import AuthenticationError, ConflictError, ValidationError


def register(db_path, username="alice", email="alice@example.com", password="Secret123"):
    return auth.register_user(username, email, password, db_path)


# ---------- Registration ----------

def test_register_success(db_path):
    user = register(db_path)
    assert user["username"] == "alice"
    assert user["role"] == "student"


def test_password_is_stored_hashed(db_path):
    register(db_path)
    stored = users.get_by_username("alice", db_path)["password_hash"]
    assert stored != "Secret123"
    assert stored.startswith("$2")


def test_duplicate_username_rejected(db_path):
    register(db_path)
    with pytest.raises(ConflictError):
        register(db_path, email="other@example.com")


def test_duplicate_email_rejected(db_path):
    register(db_path)
    with pytest.raises(ConflictError):
        register(db_path, username="bob")


@pytest.mark.parametrize("username,email,password", [
    ("ab", "a@example.com", "Secret123"),            # username chhota
    ("bad name!", "a@example.com", "Secret123"),     # invalid characters
    ("alice", "not-an-email", "Secret123"),          # invalid email
    ("alice", "alice@example.com", "short"),         # password chhota
    ("alice", "alice@example.com", "x" * 100),       # password bohot lamba
])
def test_invalid_registration_rejected(db_path, username, email, password):
    with pytest.raises(ValidationError):
        auth.register_user(username, email, password, db_path)


# ---------- Password hashing ----------

def test_verify_password():
    hashed = auth.hash_password("Secret123")
    assert auth.verify_password("Secret123", hashed)
    assert not auth.verify_password("wrong", hashed)


# ---------- Login ----------

def test_login_success_returns_token(db_path):
    register(db_path)
    token = auth.login_user("alice", "Secret123", db_path)
    assert isinstance(token, str) and token


def test_login_wrong_password_fails(db_path):
    register(db_path)
    with pytest.raises(AuthenticationError):
        auth.login_user("alice", "WrongPass1", db_path)


def test_login_unknown_user_fails(db_path):
    with pytest.raises(AuthenticationError):
        auth.login_user("nobody", "Secret123", db_path)


# ---------- JWT claims ----------

def test_token_claims_and_expiry():
    token = auth.create_token(7, "student")
    claims = auth.decode_token(token)
    assert claims["sub"] == "7"
    assert claims["role"] == "student"
    assert claims["exp"] - claims["iat"] == config.JWT_EXPIRY_MINUTES * 60


# ---------- Token validation ----------

@pytest.mark.parametrize("bad", [None, "", "abc", "abc.def.ghi", "not-a-token"])
def test_missing_or_malformed_token_rejected(bad):
    with pytest.raises(AuthenticationError):
        auth.decode_token(bad)


def test_expired_token_rejected():
    token = auth.create_token(1, "student", expires_minutes=-1)
    with pytest.raises(AuthenticationError, match="expired"):
        auth.decode_token(token)


def test_wrong_signature_rejected():
    forged = jwt.encode({"sub": "1", "role": "student", "iat": 1, "exp": 9999999999},
                        "some-other-secret-0123456789abcdef", algorithm="HS256")
    with pytest.raises(AuthenticationError):
        auth.decode_token(forged)


def test_tampered_payload_rejected():
    t1 = auth.create_token(1, "student")
    t2 = auth.create_token(2, "admin")
    h1, _, s1 = t1.split(".")
    _, p2, _ = t2.split(".")
    tampered = f"{h1}.{p2}.{s1}"   # user 1 ka signature, user 2 ka payload
    with pytest.raises(AuthenticationError):
        auth.decode_token(tampered)


def test_unsigned_none_algorithm_rejected():
    unsigned = jwt.encode({"sub": "1", "role": "admin", "iat": 1, "exp": 9999999999},
                          None, algorithm="none")
    with pytest.raises(AuthenticationError):
        auth.decode_token(unsigned)


# ---------- Integration: register -> login -> protected access ----------

def test_register_login_and_access_protected_workflow(db_path):
    register(db_path)
    token = auth.login_user("alice", "Secret123", db_path)
    user = auth.get_current_user(token, db_path)
    assert user["username"] == "alice"


def test_protected_access_denied_without_valid_token(db_path):
    register(db_path)
    with pytest.raises(AuthenticationError):
        auth.get_current_user(None, db_path)
    with pytest.raises(AuthenticationError):
        auth.get_current_user(auth.create_token(1, "student", expires_minutes=-1), db_path)