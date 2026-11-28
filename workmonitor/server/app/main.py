"""WorkMonitor server — chạy: uvicorn app.main:app --host 0.0.0.0 --port 8000  (1 worker, vì phiên xem trực tiếp giữ trong RAM)"""
import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import settings_store
from .config import ADMIN_PASSWORD, ADMIN_USER, DASHBOARD_DIST, SCREENSHOT_DIR
from .db import Base, SessionLocal, engine
from .models import ActivityEvent, Admin, AlertEvent, AlertRule, CategoryRule, Screenshot, utcnow
from .routers import admin, agent, live
from .security import hash_password

log = logging.getLogger("workmonitor")

DEFAULT_RULES = [
    # app (tên tiến trình .exe)
    ("app", "code.exe", "productive"), ("app", "devenv.exe", "productive"),
    ("app", "pycharm64.exe", "productive"), ("app", "idea64.exe", "productive"),
    ("app", "excel.exe", "productive"), ("app", "winword.exe", "productive"),
    ("app", "powerpnt.exe", "productive"), ("app", "outlook.exe", "productive"),
    ("app", "teams.exe", "productive"), ("app", "ms-teams.exe", "productive"),
    ("app", "slack.exe", "productive"), ("app", "zoom.exe", "productive"),
    ("app", "windowsterminal.exe", "productive"), ("app", "figma.exe", "productive"),
    ("app", "steam.exe", "unproductive"), ("app", "spotify.exe", "neutral"),
    ("app", "explorer.exe", "neutral"),
    # domain
    ("domain", "github.com", "productive"), ("domain", "gitlab.com", "productive"),
    ("domain", "stackoverflow.com", "productive"), ("domain", "docs.google.com", "productive"),
    ("domain", "mail.google.com", "productive"), ("domain", "jira.com", "productive"),
    ("domain", "atlassian.net", "productive"), ("domain", "notion.so", "productive"),
    ("domain", "claude.ai", "productive"),
    ("domain", "facebook.com", "unproductive"), ("domain", "youtube.com", "unproductive"),
    ("domain", "tiktok.com", "unproductive"), ("domain", "instagram.com", "unproductive"),
    ("domain", "netflix.com", "unproductive"), ("domain", "shopee.vn", "unproductive"),
    ("domain", "lazada.vn", "unproductive"),
]

DEFAULT_ALERT_RULES = [
    ("Mạng xã hội & Video giải trí", "domain", "facebook.com,youtube.com,tiktok.com,netflix.com", "medium"),
    ("Sàn thương mại điện tử", "domain", "shopee.vn,lazada.vn", "low"),
    ("Game & Torrent trong giờ làm", "app", "steam.exe,epicgameslauncher.exe,bittorrent.exe,utorrent.exe", "high"),
    ("Treo máy không hoạt động > 30 phút", "idle", "30", "low"),
]


def init_db():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if not db.query(Admin).first():
            db.add(Admin(username=ADMIN_USER, password_hash=hash_password(ADMIN_PASSWORD)))
            log.warning("Đã tạo tài khoản admin mặc định '%s' — hãy đổi mật khẩu ngay.", ADMIN_USER)
        if not db.query(CategoryRule).first():
            db.add_all(CategoryRule(match_type=t, pattern=p, category=c) for t, p, c in DEFAULT_RULES)
        if not db.query(AlertRule).first():
            db.add_all(AlertRule(name=n, rule_type=t, pattern=p, severity=s, notify_telegram=True, notify_email=False)
                       for n, t, p, s in DEFAULT_ALERT_RULES)
        db.commit()


def purge_old_data():
    """Xoá dữ liệu quá hạn lưu trữ (retention_days)."""
    with SessionLocal() as db:
        days = settings_store.get_all(db)["retention_days"]
        cutoff = utcnow() - timedelta(days=days)
        old_shots = db.query(Screenshot).filter(Screenshot.taken_at < cutoff).all()
        for s in old_shots:
            (SCREENSHOT_DIR / s.path).unlink(missing_ok=True)
            db.delete(s)
        n = db.query(ActivityEvent).filter(ActivityEvent.end < cutoff).delete()
        db.query(AlertEvent).filter(AlertEvent.occurred_at < cutoff).delete()
        db.commit()
        if n or old_shots:
            log.info("Đã xoá %d sự kiện, %d ảnh cũ hơn %d ngày", n, len(old_shots), days)


async def _retention_loop():
    while True:
        try:
            await asyncio.to_thread(purge_old_data)
        except Exception:  # noqa: BLE001
            log.exception("Lỗi khi dọn dữ liệu cũ")
        await asyncio.sleep(6 * 3600)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    task = asyncio.create_task(_retention_loop())
    yield
    task.cancel()


app = FastAPI(title="WorkMonitor", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],  # Vite dev server
    allow_methods=["*"], allow_headers=["*"],
)
app.include_router(agent.router)
app.include_router(admin.router)
app.include_router(live.router)


@app.get("/api/health")
def health():
    return {"ok": True}


# Phục vụ dashboard đã build (dashboard/dist) ở cùng cổng
if DASHBOARD_DIST.exists():
    app.mount("/assets", StaticFiles(directory=DASHBOARD_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        f = (DASHBOARD_DIST / full_path).resolve()
        if full_path and f.is_file() and DASHBOARD_DIST.resolve() in f.parents:
            return FileResponse(f)
        return FileResponse(DASHBOARD_DIST / "index.html")
