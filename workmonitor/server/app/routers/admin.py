"""API cho dashboard quản trị."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, joinedload

from .. import attendance, reports, settings_store
from ..config import ENROLL_KEY, SCREENSHOT_DIR
from ..db import get_db
import json

from ..models import Admin, AlertEvent, AlertRule, AuditLog, CategoryRule, Employee, ProcessSnapshot, Screenshot, utcnow
from ..schemas import AlertRuleIn, EmployeeUpdate, LoginIn, PasswordIn, RuleIn, TestNotificationIn
from ..security import create_admin_jwt, hash_password, require_admin, verify_password

router = APIRouter(prefix="/api", tags=["admin"])


def log_audit(db: Session, username: str, action: str, target_emp_id: int | None = None,
              target_name: str = "", ip_address: str = "", detail: str = ""):
    try:
        entry = AuditLog(
            username=username,
            action=action,
            target_emp_id=target_emp_id,
            target_name=target_name,
            ip_address=ip_address,
            detail=detail
        )
        db.add(entry)
        db.commit()
    except Exception:
        pass



def _range(start: datetime | None, end: datetime | None) -> tuple[datetime, datetime]:
    def norm(d: datetime) -> datetime:
        return d.astimezone(timezone.utc).replace(tzinfo=None) if d.tzinfo else d
    e = norm(end) if end else utcnow()
    s = norm(start) if start else e - timedelta(days=1)
    if s >= e:
        raise HTTPException(400, "Khoảng thời gian không hợp lệ")
    if e - s > timedelta(days=93):
        raise HTTPException(400, "Tối đa 93 ngày mỗi báo cáo")
    return s, e


# ---------- auth ----------
@router.post("/auth/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    admin = db.query(Admin).filter(Admin.username == body.username).first()
    if not admin or not verify_password(body.password, admin.password_hash):
        raise HTTPException(401, "Sai tên đăng nhập hoặc mật khẩu")
    return {"token": create_admin_jwt(admin), "username": admin.username}


@router.get("/auth/me")
def me(admin: Admin = Depends(require_admin)):
    return {"username": admin.username}


@router.post("/auth/password")
def change_password(request: Request, body: PasswordIn, admin: Admin = Depends(require_admin), db: Session = Depends(get_db)):
    if not verify_password(body.old_password, admin.password_hash):
        raise HTTPException(400, "Mật khẩu cũ không đúng")
    admin.password_hash = hash_password(body.new_password)
    db.merge(admin)
    db.commit()
    log_audit(db, admin.username, "change_password", ip_address=request.client.host if request.client else "", detail="Đã đổi mật khẩu quản trị thành công")
    return {"ok": True}


# ---------- reports ----------
@router.get("/reports/summary")
def report_summary(start: datetime | None = None, end: datetime | None = None,
                   _: Admin = Depends(require_admin), db: Session = Depends(get_db)):
    s, e = _range(start, end)
    return reports.summary(db, s, e)


@router.get("/reports/employee/{emp_id}")
def report_employee(emp_id: int, start: datetime | None = None, end: datetime | None = None,
                    tz_offset: int = Query(0, description="Phút lệch so với UTC, VD +420 cho GMT+7"),
                    _: Admin = Depends(require_admin), db: Session = Depends(get_db)):
    emp = db.get(Employee, emp_id)
    if not emp:
        raise HTTPException(404, "Không tìm thấy nhân viên")
    s, e = _range(start, end)
    return reports.employee_report(db, emp, s, e, tz_offset)


@router.get("/reports/attendance")
def report_attendance(
    start: datetime | None = None,
    end: datetime | None = None,
    tz_offset: int = Query(420, ge=-840, le=840, description="Phút lệch so với UTC, VD +420 cho GMT+7"),
    employee_id: int | None = None,
    _: Admin = Depends(require_admin),
    db: Session = Depends(get_db),
):
    s, e = _range(start, end)
    return attendance.calculate_attendance(db, s, e, tz_offset, employee_id)


@router.get("/reports/export/attendance")
def export_attendance(
    request: Request,
    start: datetime | None = None,
    end: datetime | None = None,
    tz_offset: int = Query(420, ge=-840, le=840, description="Phút lệch so với UTC, VD +420 cho GMT+7"),
    employee_id: int | None = None,
    admin: Admin = Depends(require_admin),
    db: Session = Depends(get_db),
):
    s, e = _range(start, end)
    excel_bytes = attendance.export_attendance_excel(db, s, e, tz_offset, employee_id)
    now_str = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"Bao_cao_cham_cong_{now_str}.xlsx"
    ip = request.client.host if request.client else ""
    log_audit(db, admin.username, "export_attendance", target_emp_id=employee_id, ip_address=ip, detail=f"Xuất file Excel báo cáo chấm công (khoảng: {s.date()} -> {e.date()})")
    return Response(
        content=excel_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------- employees ----------
@router.get("/employees")
def list_employees(_: Admin = Depends(require_admin), db: Session = Depends(get_db)):
    return [reports.employee_dict(e) for e in db.query(Employee).order_by(Employee.display_name).all()]


@router.patch("/employees/{emp_id}")
def update_employee(request: Request, emp_id: int, body: EmployeeUpdate, admin: Admin = Depends(require_admin),
                    db: Session = Depends(get_db)):
    emp = db.get(Employee, emp_id)
    if not emp:
        raise HTTPException(404)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(emp, k, v)
    db.commit()
    ip = request.client.host if request.client else ""
    log_audit(db, admin.username, "update_employee", target_emp_id=emp_id, target_name=emp.display_name, ip_address=ip, detail=f"Cập nhật thông tin nhân viên {emp.display_name}")
    return reports.employee_dict(emp)


@router.delete("/employees/{emp_id}")
def delete_employee(request: Request, emp_id: int, admin: Admin = Depends(require_admin), db: Session = Depends(get_db)):
    emp = db.get(Employee, emp_id)
    if not emp:
        raise HTTPException(404)
    name = emp.display_name
    for shot in emp.screenshots:
        (SCREENSHOT_DIR / shot.path).unlink(missing_ok=True)
    db.delete(emp)
    db.commit()
    ip = request.client.host if request.client else ""
    log_audit(db, admin.username, "delete_employee", target_emp_id=emp_id, target_name=name, ip_address=ip, detail=f"Xoá nhân viên {name} khỏi hệ thống")
    return {"ok": True}


@router.get("/employees/{emp_id}/processes")
def employee_processes(emp_id: int, _: Admin = Depends(require_admin), db: Session = Depends(get_db)):
    snap = db.get(ProcessSnapshot, emp_id)
    if not snap:
        return {"taken_at": None, "processes": [], "cpu_total": 0, "memory_total": 0, "memory_used": 0}
    return {"taken_at": snap.taken_at, **json.loads(snap.data)}


# ---------- screenshots ----------
@router.get("/screenshots")
def list_screenshots(employee_id: int, start: datetime | None = None, end: datetime | None = None,
                     _: Admin = Depends(require_admin), db: Session = Depends(get_db)):
    s, e = _range(start, end)
    shots = (db.query(Screenshot)
             .filter(Screenshot.employee_id == employee_id, Screenshot.taken_at >= s, Screenshot.taken_at < e)
             .order_by(Screenshot.taken_at.desc()).limit(500).all())
    return [{"id": x.id, "taken_at": x.taken_at, "app": x.app, "title": x.title} for x in shots]


@router.get("/screenshots/{shot_id}/image")
def screenshot_image(request: Request, shot_id: int, admin: Admin = Depends(require_admin), db: Session = Depends(get_db)):
    shot = db.get(Screenshot, shot_id)
    if not shot:
        raise HTTPException(404)
    emp = db.get(Employee, shot.employee_id)
    emp_name = emp.display_name if emp else f"ID {shot.employee_id}"
    ip = request.client.host if request.client else ""
    log_audit(
        db, admin.username, "view_screenshot",
        target_emp_id=shot.employee_id, target_name=emp_name,
        ip_address=ip,
        detail=f"Xem ảnh màn hình nhân viên {emp_name} lúc {shot.taken_at.strftime('%Y-%m-%d %H:%M:%S')} (Ứng dụng: {shot.app})"
    )
    path = (SCREENSHOT_DIR / shot.path).resolve()
    if SCREENSHOT_DIR.resolve() not in path.parents or not path.exists():
        raise HTTPException(404)
    return FileResponse(path, media_type="image/jpeg")


# ---------- category rules ----------
def _rule(r: CategoryRule) -> dict:
    return {"id": r.id, "match_type": r.match_type, "pattern": r.pattern, "category": r.category}


@router.get("/rules")
def list_rules(_: Admin = Depends(require_admin), db: Session = Depends(get_db)):
    return [_rule(r) for r in db.query(CategoryRule).order_by(CategoryRule.match_type, CategoryRule.pattern)]


@router.post("/rules")
def create_rule(body: RuleIn, _: Admin = Depends(require_admin), db: Session = Depends(get_db)):
    r = CategoryRule(match_type=body.match_type, pattern=body.pattern.strip().lower(), category=body.category)
    db.add(r)
    db.commit()
    return _rule(r)


@router.put("/rules/{rule_id}")
def update_rule(rule_id: int, body: RuleIn, _: Admin = Depends(require_admin), db: Session = Depends(get_db)):
    r = db.get(CategoryRule, rule_id)
    if not r:
        raise HTTPException(404)
    r.match_type, r.pattern, r.category = body.match_type, body.pattern.strip().lower(), body.category
    db.commit()
    return _rule(r)


@router.delete("/rules/{rule_id}")
def delete_rule(rule_id: int, _: Admin = Depends(require_admin), db: Session = Depends(get_db)):
    r = db.get(CategoryRule, rule_id)
    if r:
        db.delete(r)
        db.commit()
    return {"ok": True}


# ---------- settings ----------
@router.get("/settings")
def get_settings(_: Admin = Depends(require_admin), db: Session = Depends(get_db)):
    return {**settings_store.get_masked(db), "enroll_key": ENROLL_KEY}


@router.put("/settings")
def put_settings(request: Request, body: dict, admin: Admin = Depends(require_admin), db: Session = Depends(get_db)):
    settings_store.update(db, body)
    ip = request.client.host if request.client else ""
    log_audit(db, admin.username, "update_settings", ip_address=ip, detail="Cập nhật cài đặt hệ thống")
    return {**settings_store.get_masked(db), "enroll_key": ENROLL_KEY}


# ---------- alert rules ----------
def _alert_rule_dict(r: AlertRule) -> dict:
    return {
        "id": r.id,
        "name": r.name,
        "rule_type": r.rule_type,
        "pattern": r.pattern,
        "severity": r.severity,
        "notify_telegram": r.notify_telegram,
        "notify_email": r.notify_email,
        "enabled": r.enabled,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


@router.get("/alert-rules")
def list_alert_rules(_: Admin = Depends(require_admin), db: Session = Depends(get_db)):
    rules = db.query(AlertRule).order_by(AlertRule.id.desc()).all()
    return [_alert_rule_dict(r) for r in rules]


@router.post("/alert-rules")
def create_alert_rule(body: AlertRuleIn, _: Admin = Depends(require_admin), db: Session = Depends(get_db)):
    r = AlertRule(
        name=body.name.strip(),
        rule_type=body.rule_type,
        pattern=body.pattern.strip(),
        severity=body.severity,
        notify_telegram=body.notify_telegram,
        notify_email=body.notify_email,
        enabled=body.enabled,
    )
    db.add(r)
    db.commit()
    return _alert_rule_dict(r)


@router.put("/alert-rules/{rule_id}")
def update_alert_rule(rule_id: int, body: AlertRuleIn, _: Admin = Depends(require_admin), db: Session = Depends(get_db)):
    r = db.get(AlertRule, rule_id)
    if not r:
        raise HTTPException(404, "Không tìm thấy quy tắc")
    r.name = body.name.strip()
    r.rule_type = body.rule_type
    r.pattern = body.pattern.strip()
    r.severity = body.severity
    r.notify_telegram = body.notify_telegram
    r.notify_email = body.notify_email
    r.enabled = body.enabled
    db.commit()
    return _alert_rule_dict(r)


@router.delete("/alert-rules/{rule_id}")
def delete_alert_rule(rule_id: int, _: Admin = Depends(require_admin), db: Session = Depends(get_db)):
    r = db.get(AlertRule, rule_id)
    if r:
        db.delete(r)
        db.commit()
    return {"ok": True}


# ---------- alerts history ----------
def _alert_event_dict(a: AlertEvent) -> dict:
    return {
        "id": a.id,
        "employee_id": a.employee_id,
        "employee_name": a.employee.display_name if a.employee else f"ID {a.employee_id}",
        "employee_dept": a.employee.department if a.employee else "",
        "rule_id": a.rule_id,
        "rule_name": a.rule_name,
        "severity": a.severity,
        "alert_type": a.alert_type,
        "target": a.target,
        "detail": a.detail,
        "occurred_at": a.occurred_at.isoformat() if a.occurred_at else None,
        "sent_telegram": a.sent_telegram,
        "sent_email": a.sent_email,
        "is_read": a.is_read,
    }


@router.get("/alerts")
def list_alerts(
    emp_id: int | None = None,
    severity: str | None = None,
    is_read: bool | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    _: Admin = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(AlertEvent).options(joinedload(AlertEvent.employee))
    if emp_id:
        q = q.filter(AlertEvent.employee_id == emp_id)
    if severity:
        q = q.filter(AlertEvent.severity == severity)
    if is_read is not None:
        q = q.filter(AlertEvent.is_read == is_read)
    total = q.count()
    items = q.order_by(AlertEvent.occurred_at.desc()).offset(offset).limit(limit).all()
    return {"total": total, "items": [_alert_event_dict(a) for a in items]}


@router.get("/alerts/unread-count")
def get_unread_count(_: Admin = Depends(require_admin), db: Session = Depends(get_db)):
    count = db.query(AlertEvent).filter(AlertEvent.is_read == False).count()  # noqa: E712
    return {"unread": count}


@router.post("/alerts/{alert_id}/read")
def mark_alert_read(alert_id: int, _: Admin = Depends(require_admin), db: Session = Depends(get_db)):
    a = db.get(AlertEvent, alert_id)
    if not a:
        raise HTTPException(404, "Không tìm thấy cảnh báo")
    a.is_read = True
    db.commit()
    return {"ok": True}


@router.post("/alerts/mark-all-read")
def mark_all_alerts_read(_: Admin = Depends(require_admin), db: Session = Depends(get_db)):
    db.query(AlertEvent).filter(AlertEvent.is_read == False).update({"is_read": True})  # noqa: E712
    db.commit()
    return {"ok": True}


# ---------- test notifications ----------
@router.post("/settings/test-notification")
def test_notification(body: TestNotificationIn, _: Admin = Depends(require_admin), db: Session = Depends(get_db)):
    from ..alerts import send_email_sync, send_telegram_sync
    cfg = settings_store.get_all(db)
    now_str = datetime.now().strftime("%H:%M:%S %d/%m/%Y")

    if body.channel == "telegram":
        token = cfg.get("telegram_bot_token", "")
        chat_id = cfg.get("telegram_chat_id", "")
        if not token or not chat_id:
            raise HTTPException(400, "Vui lòng nhập Telegram Bot Token và Chat ID trước khi test")
        msg = (
            f"🔔 <b>KIỂM TRA THÔNG BÁO TỪ WORKMONITOR</b>\n"
            f"━━━━━━━━━━━━━━━━━━━\n"
            f"✅ Kênh thông báo Telegram hoạt động chính xác!\n"
            f"⏰ Thời gian: {now_str}"
        )
        ok = send_telegram_sync(token, chat_id, msg)
        if not ok:
            raise HTTPException(502, "Gửi tin nhắn Telegram thất bại. Kiểm tra lại Bot Token và Chat ID.")
        return {"ok": True, "message": "Đã gửi tin nhắn test qua Telegram thành công"}

    elif body.channel == "email":
        host = cfg.get("smtp_host", "")
        to_addr = cfg.get("email_to", "")
        if not host or not to_addr:
            raise HTTPException(400, "Vui lòng cấu hình SMTP Host và Email người nhận trước khi test")
        subj = "[WorkMonitor] Thử nghiệm kênh thông báo email"
        body_text = f"Xin chào,\n\nĐây là email kiểm tra kênh thông báo từ hệ thống WorkMonitor.\nThời gian: {now_str}\n\nHệ thống đã kết nối SMTP thành công!"
        ok = send_email_sync(
            host=host,
            port=int(cfg.get("smtp_port", 587)),
            user=cfg.get("smtp_user", ""),
            password=cfg.get("smtp_password", ""),
            from_addr=cfg.get("email_from", ""),
            to_addr=to_addr,
            subject=subj,
            content=body_text,
        )
        if not ok:
            raise HTTPException(502, "Gửi email thất bại. Vui lòng kiểm tra lại cấu hình SMTP.")
        return {"ok": True, "message": f"Đã gửi email test tới {to_addr} thành công"}


# ---------- audit logs ----------
@router.get("/audit-logs")
def list_audit_logs(
    limit: int = Query(100, ge=1, le=500),
    action: str | None = None,
    username: str | None = None,
    admin: Admin = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog)
    if action and action != "all":
        q = q.filter(AuditLog.action == action)
    if username and username != "all":
        q = q.filter(AuditLog.username == username)
    logs = q.order_by(AuditLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": l.id,
            "created_at": l.created_at.isoformat(),
            "username": l.username,
            "action": l.action,
            "target_emp_id": l.target_emp_id,
            "target_name": l.target_name,
            "ip_address": l.ip_address,
            "detail": l.detail,
        }
        for l in logs
    ]

