from src.db.connection import get_connection

DEFAULT_DAILY_HOURS = 4.0


def upsert_availability(user_id, day, hours, db_path=None):
    conn = get_connection(db_path)
    try:
        conn.execute(
            "INSERT INTO availability (user_id, day, hours) VALUES (?, ?, ?) "
            "ON CONFLICT(user_id, day) DO UPDATE SET hours = excluded.hours",
            (user_id, day, hours),
        )
        conn.commit()
    finally:
        conn.close()


def delete_availability(user_id, day, db_path=None):
    conn = get_connection(db_path)
    try:
        cur = conn.execute(
            "DELETE FROM availability WHERE user_id = ? AND day = ?", (user_id, day)
        )
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()


def list_availability(user_id, db_path=None):
    """{'2026-12-10': 3.0, ...} sirf is user ke."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            "SELECT day, hours FROM availability WHERE user_id = ? ORDER BY day", (user_id,)
        ).fetchall()
        return {r["day"]: r["hours"] for r in rows}
    finally:
        conn.close()


def get_default_hours(user_id, db_path=None):
    conn = get_connection(db_path)
    try:
        row = conn.execute(
            "SELECT default_daily_hours FROM user_preferences WHERE user_id = ?", (user_id,)
        ).fetchone()
        return float(row["default_daily_hours"]) if row else DEFAULT_DAILY_HOURS
    finally:
        conn.close()


def set_default_hours(user_id, hours, db_path=None):
    conn = get_connection(db_path)
    try:
        conn.execute(
            "INSERT INTO user_preferences (user_id, default_daily_hours) VALUES (?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET default_daily_hours = excluded.default_daily_hours",
            (user_id, hours),
        )
        conn.commit()
    finally:
        conn.close()