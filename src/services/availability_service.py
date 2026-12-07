import math

from src.db import availability_repository as repo
from src.services import auth_service as auth
from src.utils.exceptions import NotFoundError, ValidationError
from src.utils.helpers import parse_date


def _validate_hours(hours):
    if (isinstance(hours, bool) or not isinstance(hours, (int, float))
            or not math.isfinite(hours) or not 0 <= hours <= 24):
        raise ValidationError("Available hours must be a number between 0 and 24.")
    return float(hours)


def set_availability(token, day, hours, db_path=None):
    """Kisi ek din ke liye study hours set karo (default se zyada ya kam)."""
    user = auth.get_current_user(token, db_path)
    day = parse_date(day, "Day").isoformat()
    hours = _validate_hours(hours)
    repo.upsert_availability(user["id"], day, hours, db_path)
    return {"day": day, "hours": hours}


def clear_availability(token, day, db_path=None):
    user = auth.get_current_user(token, db_path)
    day = parse_date(day, "Day").isoformat()
    if not repo.delete_availability(user["id"], day, db_path):
        raise NotFoundError("No availability is set for that day.")


def set_default_hours(token, hours, db_path=None):
    """Jin dinon ke liye kuch set nahi, un par roz kitne ghante milenge."""
    user = auth.get_current_user(token, db_path)
    hours = _validate_hours(hours)
    repo.set_default_hours(user["id"], hours, db_path)
    return hours


def get_default_hours(token, db_path=None):
    user = auth.get_current_user(token, db_path)
    return repo.get_default_hours(user["id"], db_path)


def list_availability(token, db_path=None):
    user = auth.get_current_user(token, db_path)
    return repo.list_availability(user["id"], db_path)


def capacity_function(user_id, db_path=None):
    """Ek function banata hai: din -> available hours.

    Dusre services (workload, conflicts, scheduler) isse istemal karte hain.
    Isko sirf wahi call kare jo pehle token se user authenticate kar chuka ho.
    """
    overrides = repo.list_availability(user_id, db_path)
    default = repo.get_default_hours(user_id, db_path)

    def capacity_for(day):
        return overrides.get(parse_date(day).isoformat(), default)

    return capacity_for


def get_capacity(token, day, db_path=None):
    user = auth.get_current_user(token, db_path)
    return capacity_function(user["id"], db_path)(day)