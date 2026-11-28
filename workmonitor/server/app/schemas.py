from datetime import datetime

from pydantic import BaseModel, Field


class RegisterIn(BaseModel):
    enroll_key: str
    hostname: str = Field(max_length=128)
    os_user: str = Field(max_length=128)
    agent_version: str = Field("", max_length=32)


class EventIn(BaseModel):
    start: datetime
    end: datetime
    app: str = Field("", max_length=256)
    title: str = Field("", max_length=2000)
    domain: str = Field("", max_length=256)
    idle: bool = False


class EventsIn(BaseModel):
    events: list[EventIn] = Field(default_factory=list, max_length=2000)
    current_app: str = ""
    current_idle: bool = False


class LoginIn(BaseModel):
    username: str
    password: str


class EmployeeUpdate(BaseModel):
    display_name: str | None = None
    department: str | None = None
    enabled: bool | None = None


class RuleIn(BaseModel):
    match_type: str = Field(pattern="^(app|domain)$")
    pattern: str = Field(min_length=1, max_length=256)
    category: str = Field(pattern="^(productive|unproductive|neutral)$")


class PasswordIn(BaseModel):
    old_password: str
    new_password: str = Field(min_length=8)


class ProcessIn(BaseModel):
    pid: int
    name: str = Field("", max_length=256)
    exe: str = Field("", max_length=512)
    cpu: float = 0.0          # % CPU (tổng các nhân = 100%)
    memory: int = 0           # bytes (RSS)
    user: str = Field("", max_length=128)
    started: datetime | None = None
    windows: list[str] = Field(default_factory=list, max_length=20)  # tiêu đề cửa sổ hiển thị
    foreground: bool = False


class ProcessesIn(BaseModel):
    taken_at: datetime
    cpu_total: float = 0.0
    memory_total: int = 0
    memory_used: int = 0
    processes: list[ProcessIn] = Field(default_factory=list, max_length=1500)


class AlertRuleIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    rule_type: str = Field(pattern="^(app|domain|idle)$")
    pattern: str = Field(min_length=1, max_length=256)
    severity: str = Field(pattern="^(low|medium|high)$", default="medium")
    notify_telegram: bool = True
    notify_email: bool = False
    enabled: bool = True


class TestNotificationIn(BaseModel):
    channel: str = Field(pattern="^(telegram|email)$")
