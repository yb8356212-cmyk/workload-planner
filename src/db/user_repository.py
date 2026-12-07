from src.db.connection import get_connection


def create_user(username, email, password_hash, role="student", db_path=None):
    conn = get_connection(db_path)
    try:
        cur = conn.execute(
            "INSERT INTO users (username, email, password_hash, role) VALUES (?, ?, ?, ?)",
            (username, email, password_hash, role),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def _fetch_one(query, params, db_path):
    conn = get_connection(db_path)
    try:
        row = conn.execute(query, params).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_by_username(username, db_path=None):
    return _fetch_one("SELECT * FROM users WHERE username = ?", (username,), db_path)


def get_by_email(email, db_path=None):
    return _fetch_one("SELECT * FROM users WHERE email = ?", (email,), db_path)


def get_by_id(user_id, db_path=None):
    return _fetch_one("SELECT * FROM users WHERE id = ?", (user_id,), db_path)