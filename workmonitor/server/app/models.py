from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Admin(Base):
    __tablename__ = "admins"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String(256))


class Employee(Base):
    """Mỗi máy/agent đã đăng ký (hostname + tài khoản Windows)."""
    __tablename__ = "employees"
    id: Mapped[int] = mapped_column(primary_key=True)
    hostname: Mapped[str] = mapped_column(String(128))
    os_user: Mapped[str] = mapped_column(String(128))
    display_name: Mapped[str] = mapped_column(String(128))
    department: Mapped[str] = mapped_column(String(128), default="")
    token_hash: Mapped[str] = mapped_column(String(128), unique=True)
    agent_version: Mapped[str] = mapped_column(String(32), default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_seen: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    current_app: Mapped[str] = mapped_column(String(256), default="")
    current_idle: Mapped[bool] = mapped_column(Boolean, default=False)

    events = relationship("ActivityEvent", back_populates="employee", cascade="all, delete-orphan")
    screenshots = relationship("Screenshot", back_populates="employee", cascade="all, delete-orphan")
    alerts = relationship("AlertEvent", back_populates="employee", cascade="all, delete-orphan")


class ActivityEvent(Base):
    """Một đoạn thời gian liên tục người dùng ở cùng 1 cửa sổ (hoặc đang rảnh)."""
    __tablename__ = "activity_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"))
    start: Mapped[datetime] = mapped_column(DateTime)
    end: Mapped[datetime] = mapped_column(DateTime)
    duration: Mapped[int] = mapped_column(Integer)  # giây
    app: Mapped[str] = mapped_column(String(256), default="")
    title: Mapped[str] = mapped_column(Text, default="")
    domain: Mapped[str] = mapped_column(String(256), default="")
    idle: Mapped[bool] = mapped_column(Boolean, default=False)

    employee = relationship("Employee", back_populates="events")
    __table_args__ = (Index("ix_events_emp_start", "employee_id", "start"),)


class Screenshot(Base):
    __tablename__ = "screenshots"
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"))
    taken_at: Mapped[datetime] = mapped_column(DateTime)
    path: Mapped[str] = mapped_column(String(512))
    app: Mapped[str] = mapped_column(String(256), default="")
    title: Mapped[str] = mapped_column(Text, default="")

    employee = relationship("Employee", back_populates="screenshots")
    __table_args__ = (Index("ix_shots_emp_taken", "employee_id", "taken_at"),)


class CategoryRule(Base):
    """Phân loại app/domain: productive | unproductive | neutral."""
    __tablename__ = "category_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    match_type: Mapped[str] = mapped_column(String(16))  # app | domain
    pattern: Mapped[str] = mapped_column(String(256))
    category: Mapped[str] = mapped_column(String(16))


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(String(1024))


class ProcessSnapshot(Base):
    """Ảnh chụp gần nhất danh sách tiến trình đang chạy trên máy (giống Task Manager)."""
    __tablename__ = "process_snapshots"
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), primary_key=True)
    taken_at: Mapped[datetime] = mapped_column(DateTime)
    data: Mapped[str] = mapped_column(Text)  # JSON list


class AlertRule(Base):
    """Quy tắc cảnh báo vi phạm (vào web cấm, mở app cấm, thời gian rảnh quá lâu)."""
    __tablename__ = "alert_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    rule_type: Mapped[str] = mapped_column(String(16))  # domain | app | idle
    pattern: Mapped[str] = mapped_column(String(256))   # hỗ trợ phân tách bằng dấu phẩy
    severity: Mapped[str] = mapped_column(String(16), default="medium")  # low | medium | high
    notify_telegram: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_email: Mapped[bool] = mapped_column(Boolean, default=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AlertEvent(Base):
    """Lịch sử cảnh báo đã được kích hoạt."""
    __tablename__ = "alert_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"))
    rule_id: Mapped[int | None] = mapped_column(ForeignKey("alert_rules.id", ondelete="SET NULL"), nullable=True)
    rule_name: Mapped[str] = mapped_column(String(128), default="")
    severity: Mapped[str] = mapped_column(String(16), default="medium")
    alert_type: Mapped[str] = mapped_column(String(16))  # domain | app | idle
    target: Mapped[str] = mapped_column(String(256))     # vd facebook.com, steam.exe, 35 phút
    detail: Mapped[str] = mapped_column(Text, default="")
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    sent_telegram: Mapped[bool] = mapped_column(Boolean, default=False)
    sent_email: Mapped[bool] = mapped_column(Boolean, default=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)

    employee = relationship("Employee", back_populates="alerts")
    __table_args__ = (Index("ix_alerts_emp_time", "employee_id", "occurred_at"),)


class AuditLog(Base):
    """Ghi vết kiểm toán (Audit Trail): Ai đã xem màn hình của ai, tải ảnh nào, xuất báo cáo nào."""
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    username: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(64))  # view_live | view_screenshot | export_excel | update_settings | change_password
    target_emp_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    target_name: Mapped[str] = mapped_column(String(128), default="")
    ip_address: Mapped[str] = mapped_column(String(64), default="")
    detail: Mapped[str] = mapped_column(Text, default="")

    __table_args__ = (Index("ix_audit_time", "created_at"),)

