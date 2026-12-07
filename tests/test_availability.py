import pytest

from src.db import user_repository as users
from src.services import auth_service as auth
from src.services import availability_service as availability
from src.utils.exceptions import AuthenticationError, NotFoundError, ValidationError


def _make_user(db_path, name):
    uid = users.create_user(name, f"{name}@example.com", "not-a-real-hash", db_path=db_path)
    return {"id": uid, "token": auth.create_token(uid, "student")}


@pytest.fixture
def alice(db_path):
    return _make_user(db_path, "alice")


@pytest.fixture
def bob(db_path):
    return _make_user(db_path, "bob")


def test_default_capacity_is_four_hours(db_path, alice):
    assert availability.get_default_hours(alice["token"], db_path) == 4.0
    assert availability.get_capacity(alice["token"], "2026-12-10", db_path) == 4.0


def test_set_and_get_day_availability(db_path, alice):
    availability.set_availability(alice["token"], "2026-12-10", 2.5, db_path)
    assert availability.get_capacity(alice["token"], "2026-12-10", db_path) == 2.5
    assert availability.get_capacity(alice["token"], "2026-12-11", db_path) == 4.0


def test_setting_same_day_again_overwrites(db_path, alice):
    availability.set_availability(alice["token"], "2026-12-10", 2, db_path)
    availability.set_availability(alice["token"], "2026-12-10", 6, db_path)
    assert availability.get_capacity(alice["token"], "2026-12-10", db_path) == 6.0
    assert availability.list_availability(alice["token"], db_path) == {"2026-12-10": 6.0}


def test_zero_hours_is_valid(db_path, alice):
    availability.set_availability(alice["token"], "2026-12-10", 0, db_path)
    assert availability.get_capacity(alice["token"], "2026-12-10", db_path) == 0.0


def test_default_hours_can_be_changed(db_path, alice):
    availability.set_default_hours(alice["token"], 6, db_path)
    assert availability.get_default_hours(alice["token"], db_path) == 6.0
    assert availability.get_capacity(alice["token"], "2026-12-20", db_path) == 6.0
    availability.set_default_hours(alice["token"], 3, db_path)
    assert availability.get_default_hours(alice["token"], db_path) == 3.0


@pytest.mark.parametrize("hours", [-1, 25, 24.5, "3", None, True, float("nan"), float("inf")])
def test_invalid_hours_rejected(db_path, alice, hours):
    with pytest.raises(ValidationError):
        availability.set_availability(alice["token"], "2026-12-10", hours, db_path)
    with pytest.raises(ValidationError):
        availability.set_default_hours(alice["token"], hours, db_path)


def test_boundary_hours_accepted(db_path, alice):
    availability.set_availability(alice["token"], "2026-12-10", 0, db_path)
    availability.set_availability(alice["token"], "2026-12-11", 24, db_path)


def test_invalid_day_rejected(db_path, alice):
    with pytest.raises(ValidationError):
        availability.set_availability(alice["token"], "10-12-2026", 3, db_path)


def test_clear_availability(db_path, alice):
    availability.set_availability(alice["token"], "2026-12-10", 1, db_path)
    availability.clear_availability(alice["token"], "2026-12-10", db_path)
    assert availability.get_capacity(alice["token"], "2026-12-10", db_path) == 4.0
    with pytest.raises(NotFoundError):
        availability.clear_availability(alice["token"], "2026-12-10", db_path)


def test_availability_is_private_to_each_user(db_path, alice, bob):
    availability.set_availability(alice["token"], "2026-12-10", 1, db_path)
    availability.set_default_hours(alice["token"], 8, db_path)
    assert availability.get_capacity(bob["token"], "2026-12-10", db_path) == 4.0
    assert availability.get_default_hours(bob["token"], db_path) == 4.0
    assert availability.list_availability(bob["token"], db_path) == {}


@pytest.mark.parametrize("bad_token", [None, "", "garbage"])
def test_availability_requires_valid_token(db_path, bad_token):
    with pytest.raises(AuthenticationError):
        availability.set_availability(bad_token, "2026-12-10", 2, db_path)
    with pytest.raises(AuthenticationError):
        availability.get_capacity(bad_token, "2026-12-10", db_path)
    with pytest.raises(AuthenticationError):
        availability.list_availability(bad_token, db_path)