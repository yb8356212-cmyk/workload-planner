import jwt
import pytest

from src.db import user_repository as users
from src.services import auth_service as auth
from src.services import course_service as courses
from src.services import task_service as tasks
from src.utils.exceptions import (
    AuthenticationError, ConflictError, NotFoundError, ValidationError,
)


def _make_user(db_path, name):
    uid = users.create_user(name, f"{name}@example.com", "not-a-real-hash", db_path=db_path)
    return {"id": uid, "token": auth.create_token(uid, "student")}


@pytest.fixture
def alice(db_path):
    return _make_user(db_path, "alice")


@pytest.fixture
def bob(db_path):
    return _make_user(db_path, "bob")


def new_course(db_path, user, code="CS101", name="Databases"):
    return courses.create_course(user["token"], name, code, db_path)


def new_task(db_path, user, course_id, **overrides):
    data = dict(title="Assignment 1", due_date="2026-12-20",
                importance=4, estimated_effort=3.5)
    data.update(overrides)
    return tasks.create_task(user["token"], course_id, db_path=db_path, **data)


# ---------- Courses ----------

def test_create_and_list_course(db_path, alice):
    c = new_course(db_path, alice)
    assert c["code"] == "CS101"
    listed = courses.list_courses(alice["token"], db_path)
    assert [x["id"] for x in listed] == [c["id"]]


def test_course_code_is_normalised(db_path, alice):
    assert new_course(db_path, alice, code="  cs101 ")["code"] == "CS101"


def test_duplicate_course_code_rejected_for_same_user(db_path, alice):
    new_course(db_path, alice)
    with pytest.raises(ConflictError):
        new_course(db_path, alice, name="Other")


def test_same_course_code_allowed_for_different_users(db_path, alice, bob):
    new_course(db_path, alice)
    assert new_course(db_path, bob)["code"] == "CS101"


@pytest.mark.parametrize("name,code", [("", "CS1"), ("DB", ""), ("   ", "CS1"), (None, "CS1")])
def test_invalid_course_rejected(db_path, alice, name, code):
    with pytest.raises(ValidationError):
        courses.create_course(alice["token"], name, code, db_path)


def test_update_and_delete_course(db_path, alice):
    c = new_course(db_path, alice)
    updated = courses.update_course(alice["token"], c["id"], name="Advanced DB", db_path=db_path)
    assert updated["name"] == "Advanced DB"
    assert updated["code"] == "CS101"
    courses.delete_course(alice["token"], c["id"], db_path)
    with pytest.raises(NotFoundError):
        courses.get_course(alice["token"], c["id"], db_path)


# ---------- Tasks: create / retrieve / persist ----------

def test_create_task_persists_values(db_path, alice):
    c = new_course(db_path, alice)
    t = new_task(db_path, alice, c["id"])
    fetched = tasks.get_task(alice["token"], t["id"], db_path)
    assert fetched["title"] == "Assignment 1"
    assert fetched["due_date"] == "2026-12-20"
    assert fetched["importance"] == 4
    assert fetched["estimated_effort"] == 3.5
    assert fetched["status"] == "pending"
    assert fetched["course_id"] == c["id"]
    assert fetched["completed_at"] is None
    assert [x["id"] for x in tasks.list_tasks(alice["token"], db_path=db_path)] == [t["id"]]


@pytest.mark.parametrize("field,value", [
    ("title", ""), ("title", "   "),
    ("due_date", "20-12-2026"), ("due_date", "not-a-date"),
    ("importance", 0), ("importance", 6), ("importance", "3"),
    ("importance", True), ("importance", 3.5),
    ("estimated_effort", 0), ("estimated_effort", -2),
    ("estimated_effort", float("nan")), ("estimated_effort", float("inf")),
    ("estimated_effort", "5"), ("estimated_effort", 1000),
    ("status", "done"),
])
def test_invalid_task_input_rejected(db_path, alice, field, value):
    c = new_course(db_path, alice)
    with pytest.raises(ValidationError):
        new_task(db_path, alice, c["id"], **{field: value})
    assert tasks.list_tasks(alice["token"], db_path=db_path) == []


def test_boundary_importance_and_effort_accepted(db_path, alice):
    c = new_course(db_path, alice)
    assert new_task(db_path, alice, c["id"], importance=1, estimated_effort=0.5)["importance"] == 1
    assert new_task(db_path, alice, c["id"], importance=5, estimated_effort=200)["importance"] == 5


def test_update_task(db_path, alice):
    c = new_course(db_path, alice)
    t = new_task(db_path, alice, c["id"])
    updated = tasks.update_task(alice["token"], t["id"], db_path=db_path,
                                title="Renamed", importance=5)
    assert updated["title"] == "Renamed"
    assert updated["importance"] == 5
    assert updated["estimated_effort"] == 3.5


def test_update_unknown_field_rejected(db_path, alice):
    c = new_course(db_path, alice)
    t = new_task(db_path, alice, c["id"])
    with pytest.raises(ValidationError):
        tasks.update_task(alice["token"], t["id"], db_path=db_path, user_id=999)


def test_completing_sets_completed_at_and_reopening_clears_it(db_path, alice):
    c = new_course(db_path, alice)
    t = new_task(db_path, alice, c["id"])
    done = tasks.update_task(alice["token"], t["id"], db_path=db_path, status="completed")
    assert done["status"] == "completed"
    assert done["completed_at"] is not None
    reopened = tasks.update_task(alice["token"], t["id"], db_path=db_path, status="pending")
    assert reopened["completed_at"] is None


def test_delete_task(db_path, alice):
    c = new_course(db_path, alice)
    t = new_task(db_path, alice, c["id"])
    tasks.delete_task(alice["token"], t["id"], db_path)
    with pytest.raises(NotFoundError):
        tasks.get_task(alice["token"], t["id"], db_path)


def test_list_tasks_ordered_by_due_date_and_filtered_by_course(db_path, alice):
    c1 = new_course(db_path, alice, code="CS101")
    c2 = new_course(db_path, alice, code="CS202", name="Networks")
    late = new_task(db_path, alice, c1["id"], title="Late", due_date="2026-12-30")
    early = new_task(db_path, alice, c1["id"], title="Early", due_date="2026-12-10")
    other = new_task(db_path, alice, c2["id"], title="Other course", due_date="2026-12-15")
    all_ids = [t["id"] for t in tasks.list_tasks(alice["token"], db_path=db_path)]
    assert all_ids == [early["id"], other["id"], late["id"]]
    c1_ids = [t["id"] for t in tasks.list_tasks(alice["token"], c1["id"], db_path)]
    assert c1_ids == [early["id"], late["id"]]


def test_deleting_course_removes_its_tasks(db_path, alice):
    c = new_course(db_path, alice)
    new_task(db_path, alice, c["id"])
    courses.delete_course(alice["token"], c["id"], db_path)
    assert tasks.list_tasks(alice["token"], db_path=db_path) == []


# ---------- Data isolation (User A vs User B) ----------

def test_other_user_cannot_access_course(db_path, alice, bob):
    c = new_course(db_path, alice)
    assert courses.list_courses(bob["token"], db_path) == []
    with pytest.raises(NotFoundError):
        courses.get_course(bob["token"], c["id"], db_path)
    with pytest.raises(NotFoundError):
        courses.update_course(bob["token"], c["id"], name="Hacked", db_path=db_path)
    with pytest.raises(NotFoundError):
        courses.delete_course(bob["token"], c["id"], db_path)
    assert courses.get_course(alice["token"], c["id"], db_path)["name"] == "Databases"


def test_other_user_cannot_access_task(db_path, alice, bob):
    c = new_course(db_path, alice)
    t = new_task(db_path, alice, c["id"])
    assert tasks.list_tasks(bob["token"], db_path=db_path) == []
    with pytest.raises(NotFoundError):
        tasks.get_task(bob["token"], t["id"], db_path)
    with pytest.raises(NotFoundError):
        tasks.update_task(bob["token"], t["id"], db_path=db_path, title="Hacked")
    with pytest.raises(NotFoundError):
        tasks.delete_task(bob["token"], t["id"], db_path)
    untouched = tasks.get_task(alice["token"], t["id"], db_path)
    assert untouched["title"] == "Assignment 1"


def test_cannot_create_task_in_another_users_course(db_path, alice, bob):
    c = new_course(db_path, alice)
    with pytest.raises(NotFoundError):
        new_task(db_path, bob, c["id"])


def test_cannot_move_task_into_another_users_course(db_path, alice, bob):
    alice_course = new_course(db_path, alice)
    bob_course = new_course(db_path, bob)
    t = new_task(db_path, bob, bob_course["id"])
    with pytest.raises(NotFoundError):
        tasks.update_task(bob["token"], t["id"], db_path=db_path, course_id=alice_course["id"])


# ---------- Protected operations need a valid token ----------

@pytest.mark.parametrize("bad_token", [None, "", "garbage"])
def test_operations_denied_without_valid_token(db_path, bad_token):
    with pytest.raises(AuthenticationError):
        courses.list_courses(bad_token, db_path)
    with pytest.raises(AuthenticationError):
        courses.create_course(bad_token, "DB", "CS1", db_path)
    with pytest.raises(AuthenticationError):
        tasks.list_tasks(bad_token, db_path=db_path)
    with pytest.raises(AuthenticationError):
        tasks.delete_task(bad_token, 1, db_path)


def test_expired_token_denied(db_path, alice):
    expired = auth.create_token(alice["id"], "student", expires_minutes=-1)
    with pytest.raises(AuthenticationError):
        tasks.list_tasks(expired, db_path=db_path)


def test_tampered_token_denied(db_path, alice):
    forged = jwt.encode(
        {"sub": str(alice["id"]), "role": "admin", "iat": 1, "exp": 9999999999},
        "attacker-secret-0123456789abcdef", algorithm="HS256")
    with pytest.raises(AuthenticationError):
        courses.list_courses(forged, db_path)