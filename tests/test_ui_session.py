import jwt
import pytest

from src.services import auth_service as auth
from src.utils.exceptions import AuthenticationError
from ui import session


@pytest.fixture
def user(db_path):
    return auth.register_user("alice", "alice@example.com", "Secret123", db_path)


def test_login_stores_a_valid_token(db_path, user):
    state = {}
    token = session.login(state, "alice", "Secret123", db_path)
    assert session.get_token(state) == token
    claims = auth.decode_token(token)
    assert claims["sub"] == str(user["id"])
    assert session.current_user(state, db_path)["username"] == "alice"


def test_wrong_password_does_not_log_in(db_path, user):
    state = {}
    with pytest.raises(AuthenticationError):
        session.login(state, "alice", "WrongPass1", db_path)
    assert session.get_token(state) is None
    assert session.current_user(state, db_path) is None


def test_no_token_means_not_logged_in_and_no_message(db_path):
    state = {}
    assert session.current_user(state, db_path) is None
    assert session.FLASH_KEY not in state


def test_logout_clears_token_and_all_session_data(db_path, user):
    state = {}
    session.login(state, "alice", "Secret123", db_path)
    state["selected_course"] = 3
    state["draft"] = "unsaved text"
    session.logout(state, "You have been logged out.")
    assert session.get_token(state) is None
    assert "selected_course" not in state and "draft" not in state
    assert state == {session.FLASH_KEY: "You have been logged out."}
    assert session.current_user(state, db_path) is None


def test_logout_without_message_leaves_empty_state(db_path, user):
    state = {}
    session.login(state, "alice", "Secret123", db_path)
    session.logout(state)
    assert state == {}


def test_expired_token_logs_the_user_out_with_a_message(db_path, user):
    state = {session.TOKEN_KEY: auth.create_token(user["id"], "student", expires_minutes=-1),
             "other": 1}
    assert session.current_user(state, db_path) is None
    assert session.get_token(state) is None
    assert "other" not in state
    assert "expired" in state[session.FLASH_KEY]


def test_tampered_token_logs_the_user_out(db_path, user):
    forged = jwt.encode({"sub": str(user["id"]), "role": "student", "iat": 1, "exp": 9999999999},
                        "attacker-secret-0123456789abcdef", algorithm="HS256")
    state = {session.TOKEN_KEY: forged}
    assert session.current_user(state, db_path) is None
    assert session.get_token(state) is None
    assert session.FLASH_KEY in state


def test_garbage_token_logs_the_user_out(db_path):
    state = {session.TOKEN_KEY: "not-a-token"}
    assert session.current_user(state, db_path) is None
    assert session.get_token(state) is None


def test_token_of_deleted_user_is_rejected(db_path):
    state = {session.TOKEN_KEY: auth.create_token(999, "student")}
    assert session.current_user(state, db_path) is None
    assert session.get_token(state) is None


def test_two_sessions_are_independent(db_path, user):
    auth.register_user("bob", "bob@example.com", "Secret123", db_path)
    first, second = {}, {}
    session.login(first, "alice", "Secret123", db_path)
    session.login(second, "bob", "Secret123", db_path)
    session.logout(first)
    assert session.current_user(first, db_path) is None
    assert session.current_user(second, db_path)["username"] == "bob"