"""Xem màn hình trực tiếp.

Luồng hoạt động:
  1. Admin mở cửa sổ "Xem trực tiếp" -> POST /api/live/{id}/start (phiên sống LIVE_TTL giây).
  2. Agent hỏi GET /api/agent/live mỗi vài giây; khi có phiên -> gửi khung hình JPEG ~1 hình/giây.
  3. Dashboard lấy khung mới nhất GET /api/live/{id}/frame (mỗi lần lấy sẽ gia hạn phiên).
  4. Đóng cửa sổ (hoặc dashboard ngừng hỏi) -> phiên hết hạn, agent tự dừng gửi.

Khung hình chỉ giữ trong RAM (không lưu đĩa). Chạy server với 1 worker uvicorn.
"""
import logging
import threading
import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Admin, AuditLog, Employee
from ..reports import is_online
from ..security import require_admin, require_agent

log = logging.getLogger("workmonitor.live")
router = APIRouter(tags=["live"])

LIVE_TTL = 15            # giây — phiên tự hết nếu dashboard ngừng hỏi
FRAME_INTERVAL_MS = 1000  # agent gửi ~1 khung/giây
MAX_FRAME_BYTES = 3 * 1024 * 1024

_lock = threading.Lock()
_sessions: dict[int, dict] = {}            # emp_id -> {"expires": ts, "viewers": {admin}}
_frames: dict[int, tuple[float, bytes]] = {}  # emp_id -> (thời điểm nhận, jpeg)


def _active(emp_id: int) -> bool:
    s = _sessions.get(emp_id)
    if s and s["expires"] > time.time():
        return True
    _sessions.pop(emp_id, None)
    _frames.pop(emp_id, None)
    return False


# ---------------- phía agent ----------------
@router.get("/api/agent/live")
def agent_live_status(emp: Employee = Depends(require_agent), db: Session = Depends(get_db)):
    db.commit()  # lưu last_seen
    with _lock:
        active = _active(emp.id)
        viewers = sorted(_sessions[emp.id]["viewers"]) if active else []
    return {"active": active, "interval_ms": FRAME_INTERVAL_MS, "viewers": viewers}


@router.post("/api/agent/live/frame")
async def agent_live_frame(request: Request, emp: Employee = Depends(require_agent)):
    if int(request.headers.get("content-length") or 0) > MAX_FRAME_BYTES:
        raise HTTPException(413, "Khung hình quá lớn")
    data = await request.body()
    if len(data) > MAX_FRAME_BYTES or not data.startswith(b"\xff\xd8"):
        raise HTTPException(400, "Chỉ nhận ảnh JPEG")
    with _lock:
        if not _active(emp.id):
            return {"active": False}
        _frames[emp.id] = (time.time(), data)
    return {"active": True}


# ---------------- phía dashboard ----------------
def _get_emp(db: Session, emp_id: int) -> Employee:
    emp = db.get(Employee, emp_id)
    if not emp:
        raise HTTPException(404, "Không tìm thấy nhân viên")
    if not emp.enabled:
        raise HTTPException(400, "Agent của nhân viên này đang bị tắt")
    return emp


@router.post("/api/live/{emp_id}/start")
def live_start(request: Request, emp_id: int, admin: Admin = Depends(require_admin), db: Session = Depends(get_db)):
    emp = _get_emp(db, emp_id)
    with _lock:
        s = _sessions.setdefault(emp_id, {"expires": 0, "viewers": set()})
        s["expires"] = time.time() + LIVE_TTL
        s["viewers"].add(admin.username)
    log.info("Admin '%s' bắt đầu xem trực tiếp màn hình %s", admin.username, emp.display_name)
    try:
        ip = request.client.host if request.client else ""
        db.add(AuditLog(
            username=admin.username,
            action="view_live",
            target_emp_id=emp.id,
            target_name=emp.display_name,
            ip_address=ip,
            detail=f"Bắt đầu xem trực tiếp màn hình nhân viên {emp.display_name} ({emp.os_user}@{emp.hostname})"
        ))
        db.commit()
    except Exception:
        pass
    return {"ok": True, "online": is_online(emp)}


@router.post("/api/live/{emp_id}/stop")
def live_stop(emp_id: int, admin: Admin = Depends(require_admin)):
    with _lock:
        s = _sessions.get(emp_id)
        if s:
            s["viewers"].discard(admin.username)
            if not s["viewers"]:
                _sessions.pop(emp_id, None)
                _frames.pop(emp_id, None)
    log.info("Admin '%s' dừng xem màn hình employee_id=%s", admin.username, emp_id)
    return {"ok": True}


@router.get("/api/live/{emp_id}/frame")
def live_frame(emp_id: int, admin: Admin = Depends(require_admin)):
    with _lock:
        s = _sessions.setdefault(emp_id, {"expires": 0, "viewers": set()})
        s["expires"] = time.time() + LIVE_TTL  # dashboard còn hỏi = phiên còn sống
        s["viewers"].add(admin.username)
        frame = _frames.get(emp_id)
    if not frame:
        return Response(status_code=204)
    ts, data = frame
    return Response(content=data, media_type="image/jpeg", headers={
        "Cache-Control": "no-store",
        "X-Frame-Age": f"{time.time() - ts:.1f}",
        "Access-Control-Expose-Headers": "X-Frame-Age",
    })
