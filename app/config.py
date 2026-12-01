"""Configuration, read from environment variables or a .env file."""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_env_file(path=None):
    """Tiny .env reader (KEY=value per line) so no extra package is needed."""
    path = path or os.path.join(BASE_DIR, ".env")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env_file()


def local_utc_offset():
    """This computer's UTC offset as MySQL wants it, e.g. '+01:00'. Each
    connection sets it, so NOW() in SQL and datetime.now() in Python always
    agree, whatever time zone the MySQL server itself is configured for."""
    from datetime import datetime
    minutes = int(datetime.now().astimezone().utcoffset().total_seconds() // 60)
    sign = "+" if minutes >= 0 else "-"
    return "%s%02d:%02d" % (sign, abs(minutes) // 60, abs(minutes) % 60)


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "change-me-in-.env")

    DB_HOST = os.environ.get("DB_HOST", "127.0.0.1")
    DB_PORT = int(os.environ.get("DB_PORT", "3306"))
    DB_USER = os.environ.get("DB_USER", "root")
    DB_PASSWORD = os.environ.get("DB_PASSWORD", "")
    DB_NAME = os.environ.get("DB_NAME", "medical_center")

    # Attachments live outside the static folder: they are only served
    # through a route that checks the user's permissions.
    UPLOAD_DIR = os.environ.get("UPLOAD_DIR", os.path.join(BASE_DIR, "uploads"))
    OUTBOX_DIR = os.environ.get("OUTBOX_DIR", os.path.join(BASE_DIR, "outbox"))
    ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp", "pdf", "txt", "doc", "docx"}
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024          # 10 MB per upload

    # Seconds between automatic reminder runs (0 switches the background job off)
    REMINDER_INTERVAL_SECONDS = int(os.environ.get("REMINDER_INTERVAL_SECONDS", "60"))

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    TESTING = False
