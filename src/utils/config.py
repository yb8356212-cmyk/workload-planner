import os

JWT_ALGORITHM = "HS256"
JWT_EXPIRY_MINUTES = 60

# Sirf local development ke liye. CI mein WORKLOAD_JWT_SECRET environment variable se aayega.
_DEV_SECRET = "dev-only-secret-change-me-0123456789abcdef"


def get_jwt_secret():
    return os.environ.get("WORKLOAD_JWT_SECRET", _DEV_SECRET)