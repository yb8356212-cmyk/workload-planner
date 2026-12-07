from src.db.connection import get_connection


def add_dependency(task_id, prerequisite_id, db_path=None):
    conn = get_connection(db_path)
    try:
        conn.execute(
            "INSERT INTO task_dependencies (task_id, prerequisite_id) VALUES (?, ?)",
            (task_id, prerequisite_id),
        )
        conn.commit()
    finally:
        conn.close()


def remove_dependency(task_id, prerequisite_id, db_path=None):
    conn = get_connection(db_path)
    try:
        cur = conn.execute(
            "DELETE FROM task_dependencies WHERE task_id = ? AND prerequisite_id = ?",
            (task_id, prerequisite_id),
        )
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


def dependency_exists(task_id, prerequisite_id, db_path=None):
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT 1 FROM task_dependencies WHERE task_id = ? AND prerequisite_id = ?",
            (task_id, prerequisite_id),
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def list_edges(user_id, db_path=None):
    """Is user ke saare (task_id, prerequisite_id) jode."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            "SELECT d.task_id, d.prerequisite_id FROM task_dependencies d "
            "JOIN tasks t ON t.id = d.task_id WHERE t.user_id = ?",
            (user_id,),
        ).fetchall()
        return [(r["task_id"], r["prerequisite_id"]) for r in rows]
    finally:
        conn.close()


def _prerequisites(task_id, user_id, extra, db_path):
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            "SELECT p.* FROM task_dependencies d "
            "JOIN tasks p ON p.id = d.prerequisite_id "
            "WHERE d.task_id = ? AND p.user_id = ?" + extra + " ORDER BY p.due_date, p.id",
            (task_id, user_id),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def _dependents(task_id, user_id, extra, db_path):
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            "SELECT t.* FROM task_dependencies d "
            "JOIN tasks t ON t.id = d.task_id "
            "WHERE d.prerequisite_id = ? AND t.user_id = ?" + extra + " ORDER BY t.due_date, t.id",
            (task_id, user_id),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def list_prerequisites(task_id, user_id, db_path=None):
    return _prerequisites(task_id, user_id, "", db_path)


def incomplete_prerequisites(task_id, user_id, db_path=None):
    return _prerequisites(task_id, user_id, " AND p.status != 'completed'", db_path)


def list_dependents(task_id, user_id, db_path=None):
    return _dependents(task_id, user_id, "", db_path)


def completed_dependents(task_id, user_id, db_path=None):
    return _dependents(task_id, user_id, " AND t.status = 'completed'", db_path)