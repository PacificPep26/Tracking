"""Cấu hình server, đọc từ biến môi trường (có giá trị mặc định cho môi trường dev)."""
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("TM_DATA_DIR", BASE_DIR / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
SCREENSHOT_DIR = DATA_DIR / "screenshots"
SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_URL = os.getenv("TM_DATABASE_URL", f"sqlite:///{DATA_DIR / 'monitor.db'}")


def _load_secret() -> str:
    env = os.getenv("TM_JWT_SECRET")
    if env:
        return env
    f = DATA_DIR / ".jwt_secret"
    if not f.exists():
        f.write_text(secrets.token_urlsafe(48))
    return f.read_text().strip()


JWT_SECRET = _load_secret()
JWT_HOURS = int(os.getenv("TM_JWT_HOURS", "12"))

# Khoá dùng để agent đăng ký lần đầu. BẮT BUỘC đổi khi triển khai thật.
ENROLL_KEY = os.getenv("TM_ENROLL_KEY", "change-me-enroll-key")

ADMIN_USER = os.getenv("TM_ADMIN_USER", "admin")
ADMIN_PASSWORD = os.getenv("TM_ADMIN_PASSWORD", "admin123")

DASHBOARD_DIST = Path(os.getenv("TM_DASHBOARD_DIST", BASE_DIR.parent / "dashboard" / "dist"))

MAX_SCREENSHOT_BYTES = 5 * 1024 * 1024
