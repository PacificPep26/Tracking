import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from .config import JWT_HOURS, JWT_SECRET
from .db import get_db
from .models import Admin, Employee, utcnow

_ITER = 200_000


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITER)
    return f"pbkdf2${_ITER}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, it, salt, dk = stored.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(it))
        return hmac.compare_digest(calc.hex(), dk)
    except ValueError:
        return False


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_agent_token() -> str:
    return secrets.token_urlsafe(32)


def create_admin_jwt(admin: Admin) -> str:
    payload = {
        "sub": str(admin.id),
        "usr": admin.username,
        "exp": datetime.now(timezone.utc) + timedelta(hours=JWT_HOURS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


def _bearer(authorization: str | None) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Thiếu token")
    return authorization[7:].strip()


def require_admin(authorization: str | None = Header(None), db: Session = Depends(get_db)) -> Admin:
    token = _bearer(authorization)
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Token không hợp lệ hoặc đã hết hạn")
    admin = db.get(Admin, int(payload["sub"]))
    if not admin:
        raise HTTPException(401, "Tài khoản không tồn tại")
    return admin


def require_agent(authorization: str | None = Header(None), db: Session = Depends(get_db)) -> Employee:
    token = _bearer(authorization)
    emp = db.query(Employee).filter(Employee.token_hash == hash_token(token)).first()
    if not emp:
        raise HTTPException(401, "Agent chưa đăng ký")
    if not emp.enabled:
        raise HTTPException(403, "Agent đã bị vô hiệu hoá")
    emp.last_seen = utcnow()
    return emp
