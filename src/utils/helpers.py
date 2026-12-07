from datetime import date, datetime, timedelta

from src.utils.exceptions import ValidationError


def parse_date(value, field="Date"):
    """Accepts a date, datetime or 'YYYY-MM-DD' string and returns a date."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            pass
    raise ValidationError(f"{field} must be a valid date in YYYY-MM-DD format.")


def resolve_today(today=None):
    """Tests 'today' pass karte hain taake results hamesha ek jaise rahein."""
    return parse_date(today, "Today") if today is not None else date.today()


def week_start(day):
    """Us hafte ka Monday."""
    day = parse_date(day)
    return day - timedelta(days=day.weekday())


def remaining_effort(task):
    """Baqi bacha hua kaam (hours) = estimated - spent, kabhi negative nahi."""
    estimated = float(task["estimated_effort"])
    spent = float(task.get("hours_spent") or 0)
    return max(estimated - spent, 0.0)