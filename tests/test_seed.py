from datetime import date

import pytest

from seed.seed_data import DEMO_PASSWORD, DEMO_USERS, main, seed_database
from src.db import user_repository as users
from src.db.connection import DEFAULT_DB_PATH
from src.services import auth_service as auth
from src.services import analytics_service as analytics
from src.services import course_service as courses
from src.services import dependency_service as deps
from src.services import task_service as tasks
from src.utils.exceptions import ConflictError, NotFoundError

TODAY = date(2026, 12, 6)


def seeded(tmp_path, seed=2026):
    path = str(tmp_path / "demo.db")
    summary = seed_database(path, today=TODAY, seed=seed)
    return path, summary


def login(path, username):
    return auth.login_user(username, DEMO_PASSWORD, path)


def test_two_users_with_six_or_seven_courses_and_eight_to_twelve_tasks_each(tmp_path):
    path, summary = seeded(tmp_path)
    assert [s["username"] for s in summary] == [u["username"] for u in DEMO_USERS]
    assert len(summary) == 2
    for item in summary:
        token = login(path, item["username"])
        user_courses = courses.list_courses(token, path)
        assert 6 <= len(user_courses) <= 7
        assert item["courses"] == len(user_courses)
        total = 0
        for course in user_courses:
            count = len(tasks.list_tasks(token, course["id"], path))
            assert 8 <= count <= 12
            total += count
        assert item["tasks"] == total


def test_demo_passwords_are_hashed_and_login_works(tmp_path):
    path, _ = seeded(tmp_path)
    for spec in DEMO_USERS:
        stored = users.get_by_username(spec["username"], path)["password_hash"]
        assert stored != DEMO_PASSWORD and stored.startswith("$2")
        assert auth.get_current_user(login(path, spec["username"]), path)["role"] == "student"


def test_each_demo_user_only_sees_their_own_data(tmp_path):
    path, _ = seeded(tmp_path)
    first = login(path, DEMO_USERS[0]["username"])
    second = login(path, DEMO_USERS[1]["username"])
    first_codes = {c["code"] for c in courses.list_courses(first, path)}
    second_codes = {c["code"] for c in courses.list_courses(second, path)}
    assert first_codes.isdisjoint(second_codes)
    other_task = tasks.list_tasks(second, db_path=path)[0]
    with pytest.raises(NotFoundError):
        tasks.get_task(first, other_task["id"], path)


def test_seed_data_is_valid_and_dependencies_respect_the_rules(tmp_path):
    path, _ = seeded(tmp_path)
    for spec in DEMO_USERS:
        token = login(path, spec["username"])
        all_tasks = {t["id"]: t for t in tasks.list_tasks(token, db_path=path)}
        for task in all_tasks.values():
            assert 1 <= task["importance"] <= 5 and task["estimated_effort"] > 0
            for prerequisite in deps.list_prerequisites(token, task["id"], path):
                assert prerequisite["due_date"] <= task["due_date"]
                if task["status"] == "completed":
                    assert prerequisite["status"] == "completed"


def test_seed_data_has_a_realistic_mix_of_statuses(tmp_path):
    path, _ = seeded(tmp_path)
    for spec in DEMO_USERS:
        progress = analytics.get_progress(login(path, spec["username"]), TODAY, path)
        assert progress["completed_tasks"] > 0
        assert progress["pending_tasks"] > 0
        assert 0 < progress["completion_percentage"] < 100


def test_same_seed_gives_same_data(tmp_path):
    first_dir = tmp_path / "a"
    second_dir = tmp_path / "b"
    first_dir.mkdir()
    second_dir.mkdir()
    path_a, _ = seeded(first_dir)
    path_b, _ = seeded(second_dir)
    token_a = login(path_a, DEMO_USERS[0]["username"])
    token_b = login(path_b, DEMO_USERS[0]["username"])
    key = lambda t: (t["course_code"], t["title"], t["due_date"], t["status"])
    assert [key(t) for t in tasks.list_tasks(token_a, db_path=path_a)] == \
           [key(t) for t in tasks.list_tasks(token_b, db_path=path_b)]


def test_seeding_twice_is_refused_and_changes_nothing(tmp_path):
    path, _ = seeded(tmp_path)
    token = login(path, DEMO_USERS[0]["username"])
    before = len(tasks.list_tasks(token, db_path=path))
    with pytest.raises(ConflictError):
        seed_database(path, today=TODAY)
    assert len(tasks.list_tasks(token, db_path=path)) == before


def test_seeding_into_a_test_database_leaves_the_default_database_alone(tmp_path):
    existed = DEFAULT_DB_PATH.exists()
    modified = DEFAULT_DB_PATH.stat().st_mtime if existed else None
    seeded(tmp_path)
    assert DEFAULT_DB_PATH.exists() == existed
    if existed:
        assert DEFAULT_DB_PATH.stat().st_mtime == modified


def test_command_line_runs_refuses_duplicates_and_can_reset(tmp_path):
    path = str(tmp_path / "cli.db")
    assert main(["--db", path]) == 0
    assert main(["--db", path]) == 1
    assert main(["--db", path, "--reset"]) == 0