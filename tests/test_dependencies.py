import pytest

from src.db import user_repository as users
from src.services import auth_service as auth
from src.services import course_service as courses
from src.services import dependency_service as deps
from src.services import task_service as tasks
from src.utils.exceptions import (
    AuthenticationError, ConflictError, DependencyError, NotFoundError,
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


@pytest.fixture
def course(db_path, alice):
    return courses.create_course(alice["token"], "Databases", "CS101", db_path)


def mk(db_path, user, course_id, title):
    return tasks.create_task(user["token"], course_id, title, "2026-12-20", 3, 2, db_path=db_path)


def complete(db_path, user, task):
    return tasks.update_task(user["token"], task["id"], db_path=db_path, status="completed")


# ---------- Adding dependencies ----------

def test_add_and_list_dependency(db_path, alice, course):
    a = mk(db_path, alice, course["id"], "Write report")
    b = mk(db_path, alice, course["id"], "Collect data")
    result = deps.add_dependency(alice["token"], a["id"], b["id"], db_path)
    assert [t["id"] for t in result] == [b["id"]]
    assert [t["id"] for t in deps.list_prerequisites(alice["token"], a["id"], db_path)] == [b["id"]]
    assert [t["id"] for t in deps.list_dependents(alice["token"], b["id"], db_path)] == [a["id"]]


def test_self_dependency_rejected(db_path, alice, course):
    a = mk(db_path, alice, course["id"], "A")
    with pytest.raises(DependencyError):
        deps.add_dependency(alice["token"], a["id"], a["id"], db_path)


def test_duplicate_dependency_rejected(db_path, alice, course):
    a = mk(db_path, alice, course["id"], "A")
    b = mk(db_path, alice, course["id"], "B")
    deps.add_dependency(alice["token"], a["id"], b["id"], db_path)
    with pytest.raises(ConflictError):
        deps.add_dependency(alice["token"], a["id"], b["id"], db_path)


def test_direct_circular_dependency_rejected(db_path, alice, course):
    a = mk(db_path, alice, course["id"], "A")
    b = mk(db_path, alice, course["id"], "B")
    deps.add_dependency(alice["token"], a["id"], b["id"], db_path)
    with pytest.raises(DependencyError):
        deps.add_dependency(alice["token"], b["id"], a["id"], db_path)


def test_indirect_circular_dependency_rejected(db_path, alice, course):
    a = mk(db_path, alice, course["id"], "A")
    b = mk(db_path, alice, course["id"], "B")
    c = mk(db_path, alice, course["id"], "C")
    deps.add_dependency(alice["token"], a["id"], b["id"], db_path)
    deps.add_dependency(alice["token"], b["id"], c["id"], db_path)
    with pytest.raises(DependencyError):
        deps.add_dependency(alice["token"], c["id"], a["id"], db_path)


def test_diamond_shaped_dependencies_are_allowed(db_path, alice, course):
    a = mk(db_path, alice, course["id"], "A")
    b = mk(db_path, alice, course["id"], "B")
    c = mk(db_path, alice, course["id"], "C")
    d = mk(db_path, alice, course["id"], "D")
    deps.add_dependency(alice["token"], a["id"], b["id"], db_path)
    deps.add_dependency(alice["token"], a["id"], c["id"], db_path)
    deps.add_dependency(alice["token"], b["id"], d["id"], db_path)
    deps.add_dependency(alice["token"], c["id"], d["id"], db_path)  # cycle nahi hai


def test_would_create_cycle_pure_function():
    edges = [(1, 2), (2, 3)]  # 1 depends on 2, 2 depends on 3
    assert deps.would_create_cycle(edges, 3, 1)
    assert deps.would_create_cycle(edges, 2, 1)
    assert not deps.would_create_cycle(edges, 1, 3)
    assert not deps.would_create_cycle([], 1, 2)


def test_cannot_add_incomplete_prerequisite_to_completed_task(db_path, alice, course):
    done = mk(db_path, alice, course["id"], "Done task")
    pending = mk(db_path, alice, course["id"], "Pending task")
    complete(db_path, alice, done)
    with pytest.raises(DependencyError):
        deps.add_dependency(alice["token"], done["id"], pending["id"], db_path)


def test_can_add_completed_prerequisite_to_completed_task(db_path, alice, course):
    done = mk(db_path, alice, course["id"], "Done task")
    prereq = mk(db_path, alice, course["id"], "Prereq")
    complete(db_path, alice, prereq)
    complete(db_path, alice, done)
    assert deps.add_dependency(alice["token"], done["id"], prereq["id"], db_path)


# ---------- Completion rules ----------

def test_incomplete_prerequisite_blocks_completion(db_path, alice, course):
    dependent = mk(db_path, alice, course["id"], "Final report")
    prereq = mk(db_path, alice, course["id"], "Research")
    deps.add_dependency(alice["token"], dependent["id"], prereq["id"], db_path)
    with pytest.raises(DependencyError, match="Research"):
        complete(db_path, alice, dependent)
    assert tasks.get_task(alice["token"], dependent["id"], db_path)["status"] == "pending"


def test_completed_prerequisite_permits_completion(db_path, alice, course):
    dependent = mk(db_path, alice, course["id"], "Final report")
    prereq = mk(db_path, alice, course["id"], "Research")
    deps.add_dependency(alice["token"], dependent["id"], prereq["id"], db_path)
    complete(db_path, alice, prereq)
    done = complete(db_path, alice, dependent)
    assert done["status"] == "completed"
    assert done["completed_at"] is not None


def test_all_prerequisites_must_be_completed(db_path, alice, course):
    dependent = mk(db_path, alice, course["id"], "Final")
    p1 = mk(db_path, alice, course["id"], "P1")
    p2 = mk(db_path, alice, course["id"], "P2")
    deps.add_dependency(alice["token"], dependent["id"], p1["id"], db_path)
    deps.add_dependency(alice["token"], dependent["id"], p2["id"], db_path)
    complete(db_path, alice, p1)
    with pytest.raises(DependencyError):
        complete(db_path, alice, dependent)
    complete(db_path, alice, p2)
    assert complete(db_path, alice, dependent)["status"] == "completed"


def test_task_without_prerequisites_can_be_completed(db_path, alice, course):
    a = mk(db_path, alice, course["id"], "Standalone")
    assert complete(db_path, alice, a)["status"] == "completed"


def test_in_progress_is_allowed_while_prerequisite_pending(db_path, alice, course):
    dependent = mk(db_path, alice, course["id"], "Final")
    prereq = mk(db_path, alice, course["id"], "Research")
    deps.add_dependency(alice["token"], dependent["id"], prereq["id"], db_path)
    updated = tasks.update_task(alice["token"], dependent["id"], db_path=db_path,
                                status="in_progress")
    assert updated["status"] == "in_progress"


def test_removing_dependency_unblocks_completion(db_path, alice, course):
    dependent = mk(db_path, alice, course["id"], "Final")
    prereq = mk(db_path, alice, course["id"], "Research")
    deps.add_dependency(alice["token"], dependent["id"], prereq["id"], db_path)
    deps.remove_dependency(alice["token"], dependent["id"], prereq["id"], db_path)
    assert complete(db_path, alice, dependent)["status"] == "completed"


def test_deleting_prerequisite_unblocks_dependent(db_path, alice, course):
    dependent = mk(db_path, alice, course["id"], "Final")
    prereq = mk(db_path, alice, course["id"], "Research")
    deps.add_dependency(alice["token"], dependent["id"], prereq["id"], db_path)
    tasks.delete_task(alice["token"], prereq["id"], db_path)
    assert complete(db_path, alice, dependent)["status"] == "completed"


def test_cannot_reopen_prerequisite_with_completed_dependent(db_path, alice, course):
    dependent = mk(db_path, alice, course["id"], "Final")
    prereq = mk(db_path, alice, course["id"], "Research")
    deps.add_dependency(alice["token"], dependent["id"], prereq["id"], db_path)
    complete(db_path, alice, prereq)
    complete(db_path, alice, dependent)
    with pytest.raises(DependencyError):
        tasks.update_task(alice["token"], prereq["id"], db_path=db_path, status="pending")
    # Pehle dependent ko reopen karo, phir prerequisite ko
    tasks.update_task(alice["token"], dependent["id"], db_path=db_path, status="pending")
    assert tasks.update_task(alice["token"], prereq["id"], db_path=db_path,
                             status="pending")["status"] == "pending"


# ---------- Isolation aur authentication ----------

def test_other_user_cannot_use_my_tasks_in_dependencies(db_path, alice, bob, course):
    a = mk(db_path, alice, course["id"], "A")
    b = mk(db_path, alice, course["id"], "B")
    with pytest.raises(NotFoundError):
        deps.add_dependency(bob["token"], a["id"], b["id"], db_path)
    deps.add_dependency(alice["token"], a["id"], b["id"], db_path)
    with pytest.raises(NotFoundError):
        deps.list_prerequisites(bob["token"], a["id"], db_path)
    with pytest.raises(NotFoundError):
        deps.remove_dependency(bob["token"], a["id"], b["id"], db_path)
    assert len(deps.list_prerequisites(alice["token"], a["id"], db_path)) == 1


def test_cannot_depend_on_another_users_task(db_path, alice, bob, course):
    mine = mk(db_path, alice, course["id"], "Mine")
    bob_course = courses.create_course(bob["token"], "Networks", "CS202", db_path)
    theirs = mk(db_path, bob, bob_course["id"], "Theirs")
    with pytest.raises(NotFoundError):
        deps.add_dependency(alice["token"], mine["id"], theirs["id"], db_path)


@pytest.mark.parametrize("bad_token", [None, "", "garbage"])
def test_dependency_operations_denied_without_valid_token(db_path, bad_token):
    with pytest.raises(AuthenticationError):
        deps.add_dependency(bad_token, 1, 2, db_path)
    with pytest.raises(AuthenticationError):
        deps.list_prerequisites(bad_token, 1, db_path)