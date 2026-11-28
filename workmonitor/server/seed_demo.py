"""Tạo dữ liệu mẫu (5 nhân viên, 7 ngày) để xem thử dashboard.
Chạy:  python seed_demo.py   (trong thư mục server, khi server đã khởi tạo DB ít nhất 1 lần)"""
import io
import random
from datetime import datetime, timedelta, timezone

from PIL import Image, ImageDraw

from app.config import SCREENSHOT_DIR
from app.db import SessionLocal
from app.main import init_db
from app.models import ActivityEvent, AlertEvent, AlertRule, Employee, Screenshot
from app.security import hash_token, new_agent_token

PEOPLE = [("Nguyễn Văn An", "Kỹ thuật", 0.8), ("Trần Thị Bình", "Kế toán", 0.7),
          ("Lê Minh Châu", "Kinh doanh", 0.55), ("Phạm Quốc Dũng", "Kỹ thuật", 0.65),
          ("Hoàng Thu Hà", "Nhân sự", 0.6)]
GOOD = [("code.exe", "api.py - backend - Visual Studio Code", ""),
        ("chrome.exe", "Pull request #142 · GitHub - Google Chrome", "github.com"),
        ("excel.exe", "Bao_cao_thang_11.xlsx - Excel", ""),
        ("outlook.exe", "Hộp thư đến - Outlook", ""),
        ("teams.exe", "Họp giao ban | Microsoft Teams", ""),
        ("msedge.exe", "Stack Overflow - Microsoft Edge", "stackoverflow.com"),
        ("chrome.exe", "Tài liệu dự án - Google Docs", "docs.google.com")]
BAD = [("chrome.exe", "Facebook - Google Chrome", "facebook.com"),
       ("chrome.exe", "YouTube - Google Chrome", "youtube.com"),
       ("chrome.exe", "Shopee Việt Nam - Google Chrome", "shopee.vn")]
NEUTRAL = [("explorer.exe", "File Explorer", ""), ("spotify.exe", "Spotify", ""),
           ("chrome.exe", "VnExpress - Google Chrome", "vnexpress.net")]
TZ = timedelta(hours=7)


def fake_shot(app: str, title: str) -> bytes:
    img = Image.new("RGB", (960, 540), (random.randint(30, 60),) * 3)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 960, 36), fill=(45, 90, 160))
    d.text((12, 12), f"{title}", fill="white")
    for y in range(70, 520, 26):
        d.rectangle((40, y, 40 + random.randint(200, 860), y + 12), fill=(90, 90, 100))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=55)
    return buf.getvalue()


def main():
    init_db()
    rnd = random.Random(7)
    with SessionLocal() as db:
        today_local = (datetime.now(timezone.utc) + TZ).date()
        for i, (name, dept, focus) in enumerate(PEOPLE):
            emp = Employee(hostname=f"PC-{i + 1:02d}", os_user=f"user{i + 1}", display_name=name,
                           department=dept, token_hash=hash_token(new_agent_token()), agent_version="1.0.0")
            db.add(emp)
            db.flush()
            for day in range(7):
                d = today_local - timedelta(days=day)
                if d.weekday() >= 5:
                    continue
                t = datetime(d.year, d.month, d.day, 8, rnd.randint(0, 40)) - TZ  # giờ VN -> UTC
                end_day = datetime(d.year, d.month, d.day, 17, rnd.randint(15, 59)) - TZ
                now = datetime.now(timezone.utc).replace(tzinfo=None)
                end_day = min(end_day, now)
                next_shot = t
                while t < end_day:
                    local_h = (t + TZ).hour
                    if local_h == 12:
                        dur = rnd.randint(1800, 3600)
                        app, title, dom, idle = "", "", "", True
                    else:
                        r = rnd.random()
                        if r < 0.08:
                            app, title, dom, idle = "", "", "", True
                            dur = rnd.randint(300, 1200)
                        else:
                            pool = GOOD if r < focus else (BAD if r < focus + (1 - focus) * 0.6 else NEUTRAL)
                            app, title, dom = rnd.choice(pool)
                            idle = False
                            dur = rnd.randint(60, 900)
                    e = min(t + timedelta(seconds=dur), end_day)
                    db.add(ActivityEvent(employee_id=emp.id, start=t, end=e, duration=int((e - t).total_seconds()),
                                         app=app, title=title, domain=dom, idle=idle))
                    if not idle and t >= next_shot and day < 2:
                        folder = SCREENSHOT_DIR / str(emp.id) / t.strftime("%Y-%m-%d")
                        folder.mkdir(parents=True, exist_ok=True)
                        p = folder / f"{t.strftime('%H%M%S')}.jpg"
                        p.write_bytes(fake_shot(app, title))
                        db.add(Screenshot(employee_id=emp.id, taken_at=t, app=app, title=title,
                                          path=str(p.relative_to(SCREENSHOT_DIR))))
                        next_shot = t + timedelta(minutes=30)
                    t = e
            emp.last_seen = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(seconds=30 if i < 3 else 7200)
            emp.current_app = rnd.choice(GOOD)[0]
        db.commit()

        # Thêm một vài cảnh báo mẫu
        employees = db.query(Employee).all()
        if len(employees) >= 3:
            now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
            sample_alerts = [
                AlertEvent(employee_id=employees[2].id, rule_name="Mạng xã hội & Video giải trí",
                           severity="medium", alert_type="domain", target="facebook.com",
                           detail="Facebook - Bảng tin", occurred_at=now_utc - timedelta(hours=2),
                           sent_telegram=True, is_read=False),
                AlertEvent(employee_id=employees[3].id, rule_name="Game & Torrent trong giờ làm",
                           severity="high", alert_type="app", target="steam.exe",
                           detail="Steam.exe - Playing Game", occurred_at=now_utc - timedelta(hours=5),
                           sent_telegram=True, sent_email=True, is_read=False),
                AlertEvent(employee_id=employees[4].id, rule_name="Treo máy không hoạt động > 30 phút",
                           severity="low", alert_type="idle", target="Không hoạt động 45 phút",
                           detail="Thời gian rảnh liên tục 45 phút", occurred_at=now_utc - timedelta(hours=8),
                           sent_telegram=False, is_read=True),
                AlertEvent(employee_id=employees[2].id, rule_name="Sàn thương mại điện tử",
                           severity="low", alert_type="domain", target="shopee.vn",
                           detail="Shopee Việt Nam - Mua sắm online", occurred_at=now_utc - timedelta(days=1),
                           sent_telegram=True, is_read=True),
            ]
            db.add_all(sample_alerts)
            db.commit()
    print("Đã tạo dữ liệu mẫu cho", len(PEOPLE), "nhân viên (kèm cảnh báo mẫu)")


if __name__ == "__main__":
    main()
