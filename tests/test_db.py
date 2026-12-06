import sqlite3

import pytest

from src.db.connection import get_connection, init_db

EXPECTED_TABLES = {
    "users", "courses", "tasks",
    "task_dependencies", "availability", "user_preferences",
}


def make_db(tmp_path):
    path = str(tmp_path / "test.db")
    init_db(path)
    return path


def test_init_db_creates_all_tables(tmp_path):
    conn = get_connection(make_db(tmp_path))
    names = {r["name"] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    assert EXPECTED_TABLES.issubset(names)


def test_foreign_keys_are_enforced(tmp_path):
    conn = get_connection(make_db(tmp_path))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO tasks (user_id, course_id, title, due_date, importance, estimated_effort) "
            "VALUES (999, 999, 'x', '2026-12-20', 3, 2)")
    conn.close()


def test_self_dependency_is_rejected(tmp_path):
    conn = get_connection(make_db(tmp_path))
    conn.execute("INSERT INTO users (username, email, password_hash) VALUES ('a', 'a@x.com', 'h')")
    conn.execute("INSERT INTO courses (user_id, name, code) VALUES (1, 'DB', 'CS1')")
    conn.execute(
        "INSERT INTO tasks (user_id, course_id, title, due_date, importance, estimated_effort) "
        "VALUES (1, 1, 'T1', '2026-12-20', 3, 2)")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO task_dependencies (task_id, prerequisite_id) VALUES (1, 1)")
    conn.close()