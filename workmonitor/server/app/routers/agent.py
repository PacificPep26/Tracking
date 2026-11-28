"""API dành cho agent cài trên máy nhân viên."""
import hmac
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from .. import alerts, settings_store
from ..config import ENROLL_KEY, MAX_SCREENSHOT_BYTES, SCREENSHOT_DIR
from ..db import get_db
import json

from ..models import ActivityEvent, Employee, ProcessSnapshot, Screenshot, utcnow
from ..schemas import EventsIn, ProcessesIn, RegisterIn
from ..security import hash_token, new_agent_token, require_agent

router = APIRouter(prefix="/api/agent", tags=["agent"])


def _naive_utc(dt: datetime) -> datetime:
    if dt.tzinfo:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


@router.post("/register")
def register(body: RegisterIn, db: Session = Depends(get_db)):
    if not hmac.compare_digest(body.enroll_key, ENROLL_KEY):
        raise HTTPException(403, "Sai enroll key")
    token = new_agent_token()
    emp = (db.query(Employee)
           .filter(Employee.hostname == body.hostname, Employee.os_user == body.os_user).first())
    if emp:  # cài lại agent trên cùng máy -> cấp token mới, giữ lịch sử
        emp.token_hash = hash_token(token)
        emp.agent_version = body.agent_version
    else:
        emp = Employee(hostname=body.hostname, os_user=body.os_user,
                       display_name=f"{body.os_user}@{body.hostname}",
                       token_hash=hash_token(token), agent_version=body.agent_version)
        db.add(emp)
    db.commit()
    return {"token": token, "employee_id": emp.id, "config": settings_store.agent_config(db)}


@router.get("/config")
def config(emp: Employee = Depends(require_agent), db: Session = Depends(get_db)):
    db.commit()  # lưu last_seen
    return settings_store.agent_config(db)


@router.post("/events")
def ingest_events(body: EventsIn, emp: Employee = Depends(require_agent), db: Session = Depends(get_db)):
    now = utcnow()
    accepted = 0
    new_events: list[ActivityEvent] = []
    for ev in body.events:
        start, end = _naive_utc(ev.start), _naive_utc(ev.end)
        # chặn dữ liệu rác: thời gian âm, tương lai, hoặc 1 đoạn > 12h
        if end <= start or end > now + timedelta(minutes=5) or (end - start) > timedelta(hours=12):
            continue
        obj = ActivityEvent(
            employee_id=emp.id, start=start, end=end,
            duration=int((end - start).total_seconds()),
            app=ev.app[:256], title=ev.title[:2000], domain=ev.domain.lower()[:256], idle=ev.idle,
        )
        db.add(obj)
        new_events.append(obj)
        accepted += 1
    emp.current_app = body.current_app[:256]
    emp.current_idle = body.current_idle
    dispatches = []
    if new_events:
        dispatches = alerts.check_and_create_alerts(db, emp, new_events)
    db.commit()
    if dispatches:
        alerts.dispatch_alerts_async(settings_store.get_all(db), dispatches)
    return {"accepted": accepted, "config": settings_store.agent_config(db)}


@router.post("/screenshot")
async def upload_screenshot(
    taken_at: datetime = Form(...),
    app: str = Form(""),
    title: str = Form(""),
    image: UploadFile = File(...),
    emp: Employee = Depends(require_agent),
    db: Session = Depends(get_db),
):
    data = await image.read(MAX_SCREENSHOT_BYTES + 1)
    if len(data) > MAX_SCREENSHOT_BYTES:
        raise HTTPException(413, "Ảnh quá lớn")
    if not data.startswith(b"\xff\xd8"):
        raise HTTPException(400, "Chỉ nhận ảnh JPEG")
    taken = _naive_utc(taken_at)
    folder = SCREENSHOT_DIR / str(emp.id) / taken.strftime("%Y-%m-%d")
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{taken.strftime('%H%M%S')}_{uuid.uuid4().hex[:8]}.jpg"
    path.write_bytes(data)
    db.add(Screenshot(employee_id=emp.id, taken_at=taken,
                      path=str(path.relative_to(SCREENSHOT_DIR)), app=app[:256], title=title[:2000]))
    db.commit()
    return {"ok": True}


@router.post("/processes")
def upload_processes(body: ProcessesIn, emp: Employee = Depends(require_agent), db: Session = Depends(get_db)):
    """Agent gửi danh sách tiến trình đang chạy (ghi đè bản cũ — chỉ giữ trạng thái mới nhất)."""
    payload = json.dumps({
        "cpu_total": body.cpu_total, "memory_total": body.memory_total, "memory_used": body.memory_used,
        "processes": [p.model_dump(mode="json") for p in body.processes],
    }, ensure_ascii=False)
    snap = db.get(ProcessSnapshot, emp.id)
    if snap:
        snap.taken_at, snap.data = _naive_utc(body.taken_at), payload
    else:
        db.add(ProcessSnapshot(employee_id=emp.id, taken_at=_naive_utc(body.taken_at), data=payload))
    db.commit()
    return {"ok": True, "count": len(body.processes)}
