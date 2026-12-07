from src.db.connection import get_connection


def create_course(user_id, name, code, db_path=None):
    conn = get_connection(db_path)
    try:
        cur = conn.execute(
            "INSERT INTO courses (user_id, name, code) VALUES (?, ?, ?)",
            (user_id, name, code),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def get_course(course_id, user_id, db_path=None):
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT * FROM courses WHERE id = ? AND user_id = ?", (course_id, user_id)
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def list_courses(user_id, db_path=None):
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM courses WHERE user_id = ? ORDER BY code", (user_id,)
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def update_course(course_id, user_id, name, code, db_path=None):
    conn = get_connection(db_path)
    try:
        cur = conn.execute(
            "UPDATE courses SET name = ?, code = ? WHERE id = ? AND user_id = ?",
            (name, code, course_id, user_id),
        )
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


def delete_course(course_id, user_id, db_path=None):
    conn = get_connection(db_path)
    try:
        cur = conn.execute(
            "DELETE FROM courses WHERE id = ? AND user_id = ?", (course_id, user_id)
        )
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()