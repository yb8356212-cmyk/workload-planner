from datetime import date, datetime

from src.utils.exceptions import ValidationError

VALID_STATUSES = ("pending", "in_progress", "completed")
MAX_EFFORT_HOURS = 200


def validate_text(value, field, max_len=100):
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field} is required.")
    value = value.strip()
    if len(value) > max_len:
        raise ValidationError(f"{field} must be at most {max_len} characters.")
    return value


def validate_due_date(value):
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip()).isoformat()
        except ValueError:
            pass
    raise ValidationError("Due date must be a valid date in YYYY-MM-DD format.")


def validate_importance(value):
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 5:
        raise ValidationError("Importance must be a whole number from 1 to 5.")
    return value


def validate_effort(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError("Estimated effort must be a number of hours.")
    if not 0 < value <= MAX_EFFORT_HOURS:
        raise ValidationError(
            f"Estimated effort must be greater than 0 and at most {MAX_EFFORT_HOURS} hours."
        )
    return float(value)


def validate_hours_spent(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValidationError("Hours spent must be a number.")
    if not 0 <= value <= MAX_EFFORT_HOURS:
        raise ValidationError(f"Hours spent must be between 0 and {MAX_EFFORT_HOURS}.")
    return float(value)


def validate_status(value):
    if value not in VALID_STATUSES:
        raise ValidationError(f"Status must be one of: {', '.join(VALID_STATUSES)}.")
    return value