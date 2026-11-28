# AGENTS.md — Bàn giao dự án WorkMonitor

> File này dành cho agent/lập trình viên tiếp quản. Đọc hết trước khi sửa code.
> Hướng dẫn cài đặt cho người dùng cuối nằm ở `README.md`.

## 1. Mục tiêu dự án
Hệ thống giám sát hoạt động nhân viên **kiểu Teramind**, dành cho doanh nghiệp giám sát **máy tính của công ty**.
Người dùng (chủ dự án) nói tiếng Việt → toàn bộ giao diện, thông báo và comment viết **tiếng Việt**.

Các lựa chọn đã chốt với người dùng:
- Phạm vi: **MVP giám sát** (app/web, thời gian rảnh, ảnh màn hình, năng suất, dashboard), sau đó thêm
  **xem màn hình trực tiếp** và **danh sách tiến trình kiểu Task Manager**.
- Hệ điều hành của agent: **chỉ Windows** (10/11).
- Công nghệ: **Python (agent) + FastAPI (server) + React/Vite (dashboard)**.

## 2. Nguyên tắc thiết kế — GIỮ NGUYÊN khi mở rộng
1. **Giám sát công khai, không chạy ẩn.** Agent hiện thông báo giám sát ở lần chạy đầu, luôn có icon ở khay hệ thống,
   icon **chuyển đỏ và hiện thông báo Windows khi admin đang xem trực tiếp**. Không thêm chế độ ẩn
   (ẩn tiến trình, giấu icon, tắt thông báo, né antivirus…).
2. **Thu thập tối thiểu:** website chỉ lưu **tên miền** (không lưu đường dẫn hay tham số). **Không ghi lại phím gõ**
   (không keylogger), không đọc nội dung clipboard, không chặn bắt mật khẩu.
3. Dữ liệu có **thời hạn lưu** (`retention_days`, mặc định 90) và được tự xoá.
4. Khung hình xem trực tiếp **chỉ giữ trong RAM**, không ghi ra đĩa.

## 3. Cấu trúc thư mục
```
workmonitor/
├── AGENTS.md / CLAUDE.md     ← file bàn giao này
├── README.md                 hướng dẫn cài & chạy (cho người dùng)
├── Dockerfile, docker-compose.yml   build dashboard + chạy server trong 1 image
├── server/                   FastAPI + SQLAlchemy 2 (SQLite mặc định)
│   ├── app/main.py           tạo app, init_db (seed admin + ~35 quy tắc phân loại), vòng lặp xoá dữ liệu cũ (6 giờ/lần),
│   │                         phục vụ dashboard/dist ở cùng cổng (SPA fallback)
│   ├── app/config.py         biến môi trường TM_* (xem README)
│   ├── app/db.py             engine, SessionLocal, SQLite WAL + foreign_keys
│   ├── app/models.py         Admin, Employee, ActivityEvent, Screenshot, CategoryRule, Setting, ProcessSnapshot
│   ├── app/schemas.py        Pydantic: RegisterIn, EventsIn, ProcessesIn, RuleIn, …
│   ├── app/security.py       mật khẩu PBKDF2, JWT admin (HS256), token agent (lưu sha256 trong DB)
│   ├── app/settings_store.py cài đặt key/value trong DB + DEFAULTS; agent_config() = phần gửi xuống agent
│   ├── app/reports.py        Classifier (quy tắc domain ưu tiên hơn app) + summary() + employee_report()
│   ├── app/routers/agent.py  /api/agent/register | events | screenshot | processes | config
│   ├── app/routers/admin.py  /api/auth/*, /api/reports/*, /api/employees*, /api/screenshots*, /api/rules*, /api/settings
│   ├── app/routers/live.py   xem trực tiếp (giải thích ở mục 5)
│   ├── seed_demo.py          tạo dữ liệu mẫu: 5 nhân viên × 7 ngày + ảnh giả
│   └── requirements.txt
├── agent/                    Agent Windows (Python, đóng gói bằng PyInstaller)
│   ├── agent.py              main + các luồng: Tracker, Uploader, Screenshotter, LiveStreamer, ProcessReporter, tray
│   ├── collector_win.py      ctypes: GetForegroundWindow, GetLastInputInfo, EnumWindows; psutil; uiautomation (URL)
│   ├── collector_sim.py      bộ giả lập để chạy agent trên Linux/macOS (--simulate)
│   ├── store.py              hàng đợi offline SQLite (events, shots, kv: token/config/notice_shown)
│   ├── config.json           server_url, enroll_key, allow_exit, no_tray, no_notice
│   ├── build.bat             PyInstaller → dist/WorkMonitorAgent.exe (+ copy config.json, install.ps1)
│   └── install.ps1           copy vào %LOCALAPPDATA%\WorkMonitor\bin, bật autostart (HKCU Run), hỗ trợ tham số -Silent
└── dashboard/                React 18 + Vite 5 + Recharts; dist/ đã build sẵn
    └── src/
        ├── App.jsx           router bằng hash (#/, #/employee/:id, #/rules, #/settings), thanh chọn khoảng thời gian
        ├── api.js            fetch có kèm Bearer token (localStorage 'wm_token'); 401 → về trang đăng nhập
        ├── util.js           định dạng thời lượng/giờ, preset khoảng thời gian, CAT (màu và nhãn phân loại)
        ├── components.jsx    useAsync, Kpi, SplitBar, Legend, CatTag, Loading
        ├── LiveView.jsx      xem trực tiếp (hiện sẵn trong trang nhân viên) + hook useLiveFrame dùng chung
        ├── Processes.jsx     bảng tiến trình kiểu Task Manager
        └── pages/            Login, Overview (có dải dòng thời gian), Employee, LiveGrid (#/live), Rules, Settings
   Bố cục: menu dọc bên trái trên máy tính, thanh menu dưới đáy trên điện thoại (≤720px).
```

## 4. Luồng dữ liệu
**Agent** (mỗi tài khoản Windows chạy 1 agent, tự khởi động qua `HKCU\...\Run`):
- `Tracker` lấy mẫu mỗi **1 giây**: (app .exe, tiêu đề cửa sổ, domain, rảnh?). Mỗi khi thay đổi, hoặc đủ 5 phút,
  agent đóng **segment** lại và ghi vào SQLite cục bộ. Khi chuyển sang rảnh, mốc bắt đầu rảnh được lùi về lần thao tác cuối.
  Màn hình khoá (lockapp.exe / logonui.exe) cũng tính là rảnh.
- `Uploader` gửi mỗi `upload_interval_sec` (mặc định 60 giây): events theo lô 500 → ảnh chụp đang chờ → snapshot tiến trình.
  Phản hồi của `/events` kèm `config` để agent tự cập nhật cài đặt. Nếu nhận 401, agent đăng ký lại
  (có `_reg_lock` để tránh 2 luồng cùng đăng ký và tạo nhân viên trùng — **lỗi này đã gặp và đã sửa**).
- `Screenshotter`: chụp mỗi `screenshot_interval_min` phút nếu không rảnh; mss chụp `monitors[0]` (gộp tất cả màn hình),
  thu nhỏ còn 1920×1080, JPEG chất lượng 60.
- `LiveStreamer`: gọi `GET /api/agent/live` mỗi 3 giây. Khi có phiên xem, gửi `POST /api/agent/live/frame`
  (body là JPEG thô, 1600×900, chất lượng 50) khoảng 1 hình/giây, cho tới khi server trả `active:false`.
- `ProcessReporter`: psutil, %CPU chia cho số nhân CPU, RSS, EnumWindows để tách nhóm "Ứng dụng" và "Tiến trình nền",
  đánh dấu PID đang ở cửa sổ trước. Tối đa 1500 tiến trình.

**Server:** lưu thời gian dạng **UTC naive** (agent gửi ISO kèm múi giờ → `_naive_utc`). Báo cáo được tính bằng Python
mỗi lần gọi (cắt các segment theo khoảng thời gian), không có bảng tổng hợp sẵn. `tz_offset` (phút) chỉ dùng cho biểu đồ theo giờ.
Ảnh lưu ở `TM_DATA_DIR/screenshots/<emp_id>/<YYYY-MM-DD>/*.jpg`.

**Phân loại:** quy tắc domain khớp cả tên miền con (`google.com` khớp `mail.google.com`), quy tắc app khớp
bằng nhau hoặc chuỗi con của tên tiến trình. Không khớp quy tắc nào → neutral. Thời gian rảnh → "idle".
`productivity_pct` = productive / (productive + unproductive + neutral).

## 5. Xem trực tiếp (`server/app/routers/live.py`)
- `_sessions[emp_id] = {expires, viewers}` và `_frames[emp_id] = (ts, jpeg)` nằm **trong RAM của process**
  → **bắt buộc chạy uvicorn 1 worker**. Muốn scale thì chuyển phần này sang Redis (pub/sub hoặc key có TTL).
- Dashboard: `POST /start` → `GET /frame` mỗi 1 giây (mỗi lần gọi gia hạn phiên `LIVE_TTL` = 15 giây; trả 204 nếu chưa có hình;
  header `X-Frame-Age`) → `POST /stop` khi đóng. Bấm tạm dừng = gọi stop, tiếp tục = gọi start lại.
- Agent nhận biết phiên trong ≤ 3 giây → độ trễ khởi động khoảng 3 giây, sau đó trễ dưới 1 giây.
- Hướng nâng cấp: chuyển sang WebSocket/WebRTC để mượt hơn; ghi nhật ký kiểm toán (audit log: ai xem ai, lúc nào) vào DB
  (hiện mới ghi vào log của server).

## 6. Trạng thái kiểm thử
**Đã chạy thử trên Linux (agent ở chế độ `--simulate`, Chrome headless):**
- Agent đăng ký → gửi events, heartbeat, tiến trình → server lưu → báo cáo tổng quan và chi tiết đúng.
- Upload ảnh (từ chối file không phải JPEG, bắt buộc có token), xem ảnh qua blob có xác thực (không token → 401).
- Xem trực tiếp: frame 200, trễ 0,4–0,9 giây, stop thì agent ngừng gửi. Danh sách tiến trình hiển thị đúng.
- Dashboard: đăng nhập, Tổng quan, Nhân viên, Phân loại, Cài đặt, Tiến trình, Xem trực tiếp — không có lỗi trên console.

**Đã chạy thử trên Windows 11 thật (26/11/2026, 1 màn hình 1920×1080, scale 125%) — cả `python agent.py` lẫn file exe:**
- ctypes (GetLastInputInfo, GetForegroundWindow, EnumWindows) chạy đúng.
- Lấy tên miền: Edge, Chrome, Cốc Cốc. Chromium tìm thanh địa chỉ theo `ClassName="OmniboxViewViews"` (không phụ thuộc
  ngôn ngữ), không thấy mới quay về `foundIndex=1`. Cốc Cốc có tên tiến trình là `browser.exe`.
- mss tự bật DPI-aware → ảnh chụp đủ độ phân giải vật lý. Xem trực tiếp: trễ 0,5–1 giây.
- Exe build bằng `build.bat` (venv riêng, `--collect-all uiautomation`) nặng khoảng 19 MB.
- Hỗ trợ chế độ ẩn hoàn toàn (`no_tray: true`, `no_notice: true` trong `config.json` hoặc tham số `-Silent` khi cài `install.ps1`): không hiện console, không icon khay, không popup/thông báo Windows khi xem màn hình.
- Lỗi đã sửa khi test: (1) UIAutomation báo `CoInitialize has not been called` trong luồng Tracker → domain luôn rỗng;
  phải khởi tạo COM cho từng luồng (`UIAutomationInitializerInThread`). (2) `install.ps1` ghi `config.json` có BOM
  → agent đọc bằng `utf-8-sig`. (3) Thoát ở chế độ tray không gửi nốt dữ liệu; 2 luồng cùng flush → events bị trùng
  (đã thêm lock trong `Uploader.flush`). (4) Build bằng Python chung kéo theo torch → exe 330 MB.

**CHƯA kiểm thử:**
- Firefox (`AutomationId="urlbar-input"`), Opera/Brave/Vivaldi; nhiều màn hình; `pystray` notify (chưa kiểm tra bằng mắt).
- `install.ps1` + autostart (chưa chạy để tránh sửa registry của máy dev), nhiều tài khoản người dùng trên một máy.

## 7. Hạn chế đã biết / nợ kỹ thuật
- **Chưa có migration:** `create_all` chỉ tạo bảng mới, không sửa bảng đã có. Đổi cột → thêm Alembic.
- SQLite và báo cáo tính bằng Python: ổn cho khoảng < 50 máy. Lớn hơn thì dùng PostgreSQL (`TM_DATABASE_URL`)
  + bảng tổng hợp theo ngày.
- Chỉ có 1 vai trò admin (chưa có UI tạo admin hay phân quyền theo phòng ban), chưa có audit log trong DB.
- Agent chạy dưới quyền người dùng: người dùng có thể tắt bằng Task Manager. Chưa có cơ chế watchdog/service.
  (Nếu làm: Windows Service + giám sát tiến trình, **vẫn phải giữ icon và thông báo công khai**.)
- Token agent lưu dạng thô trong `%LOCALAPPDATA%\WorkMonitor\queue.db`. Có thể bảo vệ bằng DPAPI.
- Snapshot tiến trình chỉ giữ **bản mới nhất** (không có lịch sử).
- Server không tự làm HTTPS → đặt sau Nginx/Caddy. CORS chỉ mở cho `http://localhost:5173` (Vite dev).
- Bundle dashboard khoảng 600 KB (Recharts) → có thể tách code (code-split) sau.

## 8. Lộ trình đề xuất
1. ~~Kiểm thử và sửa agent trên Windows thật~~ (đã xong, chạy mượt mà trên Windows 11).
2. ~~Cảnh báo theo quy tắc (web cấm, rảnh quá lâu, app bị cấm) → email/Telegram; trang lịch sử cảnh báo~~ (Đã xong: engine `alerts.py`, DB-based cooldown chống spam, Telegram Bot API, SMTP, giao diện `#/alerts` và cấu hình test trong Cài đặt).
3. ~~Xuất báo cáo Excel/PDF; Báo cáo chấm công (giờ đến/về, đi muộn/về sớm) theo `work_start_hour` / `work_end_hour`~~ (Đã xong: module `attendance.py`, xuất Excel openpyxl 2 sheet chuẩn format, bảng chấm công và nút tải 1-click trên Overview & Employee page).
4. ~~Lưới xem trực tiếp nhiều màn hình~~ (đã có, `#/live`); audit log trong DB (chưa làm).
5. Phân quyền (trưởng phòng chỉ xem phòng mình), SSO/AD.
6. DLP: theo dõi copy file ra USB, in ấn, upload; chặn website.
7. Alembic, PostgreSQL, Redis cho live view, agent dạng Windows Service.

## 9. Lệnh hay dùng
```bash
# Server (dev)
cd server && pip install -r requirements.txt
TM_DATA_DIR=/tmp/wmdata uvicorn app.main:app --port 8000      # admin/admin123
TM_DATA_DIR=/tmp/wmdata python seed_demo.py                    # dữ liệu mẫu
python -m pytest tests                                         # test (hiện có: chia dải dòng thời gian)

# Agent giả lập (Linux/macOS)
cd agent && pip install httpx psutil pillow mss
LOCALAPPDATA=/tmp/wmagent python agent.py --server http://localhost:8000 \
  --enroll-key change-me-enroll-key --simulate --no-tray --run-seconds 60

# Dashboard
cd dashboard && npm install && npm run dev      # http://localhost:5173 (proxy /api → :8000)
npm run build                                   # server tự phục vụ dashboard/dist

# API docs: http://localhost:8000/docs
```
Đăng nhập API nhanh:
`curl -X POST localhost:8000/api/auth/login -H 'content-type: application/json' -d '{"username":"admin","password":"admin123"}'`
