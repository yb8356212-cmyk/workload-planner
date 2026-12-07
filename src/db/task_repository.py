from src.db.connection import get_connection

UPDATABLE_COLUMNS = {
    "course_id", "title", "due_date", "importance",
    "estimated_effort", "hours_spent", "status", "completed_at",
}

_SELECT = (
    "SELECT t.*, c.name AS course_name, c.code AS course_code "
    "FROM tasks t JOIN courses c ON c.id = t.course_id "
)


def create_task(user_id, course_id, title, due_date, importance,
                estimated_effort, status, db_path=None):
    conn = get_connection(db_path)
    try:
        cur = conn.execute(
            "INSERT INTO tasks (user_id, course_id, title, due_date, importance, "
            "estimated_effort, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, course_id, title, due_date, importance, estimated_effort, status),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def get_task(task_id, user_id, db_path=None):
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            _SELECT + "WHERE t.id = ? AND t.user_id = ?", (task_id, user_id)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def list_tasks(user_id, course_id=None, db_path=None):
    query = _SELECT + "WHERE t.user_id = ?"
    params = [user_id]
    if course_id is not None:
        query += " AND t.course_id = ?"
        params.append(course_id)
    query += " ORDER BY t.due_date, t.id"
    conn = get_connection(db_path)
    try:
        return [dict(r) for r in conn.execute(query, params).fetchall()]
    finally:
        conn.close()


def update_task(task_id, user_id, fields, db_path=None):
    if not fields:
        return 0
    unknown = set(fields) - UPDATABLE_COLUMNS
    if unknown:
        raise ValueError(f"Cannot update columns: {sorted(unknown)}")
    assignments = ", ".join(f"{column} = ?" for column in fields)
    params = list(fields.values()) + [task_id, user_id]
    conn = get_connection(db_path)
    try:
        cur = conn.execute(
            f"UPDATE tasks SET {assignments} WHERE id = ? AND user_id = ?", params
        )
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


def delete_task(task_id, user_id, db_path=None):
    conn = get_connection(db_path)
    try:
        cur = conn.execute(
            "DELETE FROM tasks WHERE id = ? AND user_id = ?", (task_id, user_id)
        )
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()