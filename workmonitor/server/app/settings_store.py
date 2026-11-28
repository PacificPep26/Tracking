"""Cài đặt hệ thống lưu trong DB (admin đổi được trên dashboard, agent tự đồng bộ)."""
from sqlalchemy.orm import Session

from .models import Setting

DEFAULTS: dict[str, str] = {
    "screenshots_enabled": "true",
    "screenshot_interval_min": "3",
    "idle_threshold_sec": "300",
    "upload_interval_sec": "60",
    "retention_days": "90",
    "work_start_hour": "8",
    "work_end_hour": "18",
    "monitoring_notice": (
        "Máy tính này thuộc sở hữu công ty và đang được giám sát hoạt động "
        "(ứng dụng, website, thời gian rảnh, ảnh chụp màn hình định kỳ) "
        "theo chính sách sử dụng thiết bị. Liên hệ phòng IT/HR nếu có thắc mắc."
    ),
    # Cài đặt cảnh báo vi phạm
    "alerts_enabled": "true",
    "alert_cooldown_min": "15",
    "telegram_enabled": "false",
    "telegram_bot_token": "",
    "telegram_chat_id": "",
    "email_enabled": "false",
    "smtp_host": "",
    "smtp_port": "587",
    "smtp_user": "",
    "smtp_password": "",
    "email_from": "",
    "email_to": "",
}

INT_KEYS = {"screenshot_interval_min", "idle_threshold_sec", "upload_interval_sec",
            "retention_days", "work_start_hour", "work_end_hour", "alert_cooldown_min", "smtp_port"}
BOOL_KEYS = {"screenshots_enabled", "alerts_enabled", "telegram_enabled", "email_enabled"}
SECRET_KEYS = {"telegram_bot_token", "smtp_password"}


def get_all(db: Session) -> dict:
    stored = {s.key: s.value for s in db.query(Setting).all()}
    out: dict = {}
    for k, default in DEFAULTS.items():
        v = stored.get(k, default)
        if k in INT_KEYS:
            try:
                out[k] = int(v)
            except (ValueError, TypeError):
                out[k] = int(default)
        elif k in BOOL_KEYS:
            out[k] = str(v).lower() == "true"
        else:
            out[k] = v
    return out


def get_masked(db: Session) -> dict:
    """Trả về cài đặt cho dashboard, che các trường bí mật (token/mật khẩu)."""
    cfg = get_all(db)
    for k in SECRET_KEYS:
        if cfg.get(k):
            cfg[k] = "********"
    return cfg


def update(db: Session, values: dict) -> dict:
    for k, v in values.items():
        if k not in DEFAULTS or v is None:
            continue
        # Bỏ qua nếu client gửi lại chuỗi đã che (vd: ********)
        if k in SECRET_KEYS and isinstance(v, str) and v.startswith("***"):
            continue
        if k in BOOL_KEYS:
            v = "true" if (v is True or str(v).lower() in ("true", "1")) else "false"
        elif k in INT_KEYS:
            try:
                v = str(int(v))
            except (ValueError, TypeError):
                continue
        else:
            v = str(v)
        row = db.get(Setting, k)
        if row:
            row.value = v
        else:
            db.add(Setting(key=k, value=v))
    db.commit()
    return get_all(db)


def agent_config(db: Session) -> dict:
    s = get_all(db)
    return {k: s[k] for k in ("screenshots_enabled", "screenshot_interval_min",
                              "idle_threshold_sec", "upload_interval_sec", "monitoring_notice")}
