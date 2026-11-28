# WorkMonitor — hệ thống giám sát hoạt động nhân viên (kiểu Teramind, bản MVP)

```
 Máy nhân viên (Windows)                 Server                         Quản lý
┌──────────────────────┐   HTTPS   ┌──────────────────────┐   HTTPS   ┌───────────────┐
│ WorkMonitorAgent.exe │ ────────▶ │ FastAPI + SQLite      │ ◀──────── │ Dashboard     │
│ • cửa sổ/app đang mở │  events   │ • nhận dữ liệu agent  │   REST    │ (React)       │
│ • domain trình duyệt │  ảnh JPEG │ • phân loại năng suất │           │ • tổng quan   │
│ • thời gian rảnh     │           │ • báo cáo, lưu ảnh    │           │ • từng NV     │
│ • ảnh màn hình       │ ◀──────── │ • tự xoá dữ liệu cũ   │           │ • quy tắc     │
│ • hàng đợi offline   │  config   └──────────────────────┘           │ • cài đặt     │
│ • icon khay + thông báo                                              └───────────────┘
└──────────────────────┘
```

## Tính năng
- **Theo dõi ứng dụng & cửa sổ**: tên tiến trình (`excel.exe`…) + tiêu đề cửa sổ, lấy mẫu mỗi giây, gộp thành đoạn thời gian.
- **Website / web app** (Gmail, Facebook, Jira, Google Docs…): đọc thanh địa chỉ Chrome/Edge/Cốc Cốc/Brave/Firefox, **chỉ lưu tên miền** (không lưu đường dẫn).
- **Thời gian rảnh**: không có thao tác chuột/phím quá ngưỡng (mặc định 5 phút) hoặc màn hình khoá.
- **Xem màn hình trực tiếp** (~1 hình/giây, trễ < 1 giây): bấm "● Xem" ở bảng nhân viên hoặc trang chi tiết.
  Khi đang bị xem, icon khay của nhân viên chuyển **đỏ** và Windows hiện thông báo. Khung hình chỉ giữ trong RAM, không lưu.
- **Tiến trình kiểu Task Manager**: toàn bộ tiến trình đang chạy (tên, PID, người chạy, %CPU, RAM, giờ khởi động),
  tách nhóm *Ứng dụng* (có cửa sổ, kèm tiêu đề) và *Tiến trình nền*, đánh dấu app đang dùng; cập nhật mỗi chu kỳ gửi dữ liệu.
- **Ảnh màn hình định kỳ** (mặc định 10 phút, bỏ qua khi đang rảnh), nén JPEG ≤1920px.
- **Phân loại năng suất** theo quy tắc app/domain (có sẵn ~35 quy tắc mẫu, sửa được trên dashboard).
- **Báo cáo**: % năng suất, giờ bắt đầu/kết thúc, phân bổ theo giờ, top app/website, dòng thời gian, xem ảnh.
- **Trạng thái trực tuyến** theo thời gian thực (app đang dùng / đang rảnh).
- **Hoạt động offline**: agent lưu tạm vào SQLite cục bộ, tự gửi lại khi có mạng.
- **Cấu hình tập trung**: đổi chu kỳ chụp, ngưỡng rảnh… trên dashboard, agent tự nhận.
- **Lưu trữ có thời hạn**: tự xoá sự kiện + ảnh cũ hơn `retention_days` (mặc định 90 ngày).
- **Minh bạch**: agent hiện thông báo giám sát lần đầu chạy và luôn có icon ở khay hệ thống.

## 1. Chạy server

### Cách nhanh (Docker)
```bash
# sửa TM_ENROLL_KEY và TM_ADMIN_PASSWORD trong docker-compose.yml trước
docker compose up -d --build
# mở http://<ip-server>:8000
```

### Chạy trực tiếp
```bash
cd dashboard && npm install && npm run build && cd ..     # dist/ đã có sẵn trong gói này, có thể bỏ qua
cd server
pip install -r requirements.txt
export TM_ENROLL_KEY="chuoi-ngau-nhien-dai"   # Windows: set TM_ENROLL_KEY=...
export TM_ADMIN_PASSWORD="mat-khau-manh"
uvicorn app.main:app --host 0.0.0.0 --port 8000
```
Đăng nhập: `admin` / mật khẩu đã đặt (mặc định `admin123` — đổi ngay trong **Cài đặt**).

Muốn xem thử với dữ liệu mẫu (5 nhân viên, 7 ngày): `python seed_demo.py` trong thư mục `server`.

| Biến môi trường | Ý nghĩa | Mặc định |
|---|---|---|
| `TM_ENROLL_KEY` | Khoá để agent đăng ký | `change-me-enroll-key` |
| `TM_ADMIN_USER` / `TM_ADMIN_PASSWORD` | Tài khoản admin tạo lần đầu | `admin` / `admin123` |
| `TM_DATA_DIR` | Nơi lưu DB + ảnh | `server/data` |
| `TM_DATABASE_URL` | Đổi sang PostgreSQL: `postgresql+psycopg://user:pass@host/db` | SQLite |
| `TM_JWT_SECRET` | Khoá ký token đăng nhập | tự sinh |

## 2. Build & cài agent (Windows 10/11)
### Bước 1: Đóng gói (chỉ làm trên máy dev/build)
Trên 1 máy Windows có Python 3.10+:
```bat
cd agent
build.bat
```
→ Sinh ra thư mục `agent\dist\` gồm đúng 3 file độc lập (không cần cài Python hay phần mềm phụ trợ nào trên máy đích):
1. `WorkMonitorAgent.exe` (~19 MB, đã nén mã nguồn + thư viện, không bật màn hình console).
2. `config.json` (cấu hình địa chỉ server, khoá kết nối, chế độ ẩn/hiện).
3. `install.ps1` (script 1-click cài đặt và kích hoạt tự khởi động cùng Windows).

### Bước 2: Cài lên máy khác (mỗi lần mở máy tự chạy, không cần bấm gì)
Copy cả thư mục `dist` sang máy đích (USB, mạng nội bộ, GPO, PDQ...), mở PowerShell tại thư mục đó và chạy:

**Cách 1: Cài đặt ẩn hoàn toàn (chạy ngầm, không icon khay, không thông báo, tự bật khi mở máy)**
```powershell
powershell -ExecutionPolicy Bypass -File install.ps1 -Server http://<ip-server>:8000 -EnrollKey <TM_ENROLL_KEY> -Silent
```
*(Hoặc sửa sẵn `"no_tray": true, "no_notice": true` trong `config.json` rồi chỉ cần chạy `powershell -ExecutionPolicy Bypass -File install.ps1`)*

**Cách 2: Cài đặt công khai (có icon khay hệ thống, thông báo theo chuẩn giám sát)**
```powershell
powershell -ExecutionPolicy Bypass -File install.ps1 -Server http://<ip-server>:8000 -EnrollKey <TM_ENROLL_KEY>
```

> **Cơ chế hoạt động:** Script tự động copy agent vào `%LOCALAPPDATA%\WorkMonitor\bin` và đăng ký vào Windows Registry (`HKCU\Software\Microsoft\Windows\CurrentVersion\Run`). Mỗi khi người dùng bật máy và đăng nhập Windows, hệ thống sẽ tự động khởi chạy agent mà **người dùng không cần thao tác hay bấm bất cứ nút nào**.

- **Gỡ bỏ:** Chạy `%LOCALAPPDATA%\WorkMonitor\bin\WorkMonitorAgent.exe --uninstall` rồi xoá thư mục `%LOCALAPPDATA%\WorkMonitor`.
- **Dừng nhanh khi đang chạy ẩn:** `Stop-Process -Name WorkMonitorAgent -Force`.

Triển khai hàng loạt: đẩy thư mục `dist\` + lệnh PowerShell trên qua GPO / Intune / PDQ Deploy.

Chạy thử agent không cần Windows (dữ liệu giả lập):
```bash
cd agent && pip install httpx psutil pillow mss
python agent.py --server http://localhost:8000 --enroll-key change-me-enroll-key --simulate --no-tray
```

## 3. Cấu trúc mã
```
server/app/
  main.py            khởi tạo app, seed admin + quy tắc, dọn dữ liệu cũ, phục vụ dashboard
  models.py          Employee, ActivityEvent, Screenshot, CategoryRule, Setting, Admin
  reports.py         phân loại + tính báo cáo (tổng quan, theo giờ, top app, timeline)
  routers/agent.py   /api/agent/register | events | screenshot | config
  routers/live.py    xem trực tiếp: /api/live/{id}/start|frame|stop, /api/agent/live[/frame]
  routers/admin.py   /api/auth, /api/reports, /api/employees, /api/screenshots, /api/rules, /api/settings
agent/
  agent.py           tracker (1s) → hàng đợi SQLite → uploader; screenshotter; tray; autostart
  collector_win.py   GetForegroundWindow, GetLastInputInfo, UI Automation (domain trình duyệt)
  collector_sim.py   bộ giả lập để test
dashboard/src/       React + Recharts: Overview, Employee, Rules, Settings
```
API docs tự sinh: `http://<server>:8000/docs`.

## 4. Trước khi dùng thật
- **Bắt buộc HTTPS**: đặt server sau Nginx/Caddy có chứng chỉ, agent trỏ `https://…`.
- Đổi `TM_ENROLL_KEY`, mật khẩu admin; giới hạn truy cập dashboard trong mạng nội bộ/VPN.
- Chạy uvicorn **1 worker** (phiên xem trực tiếp giữ trong RAM). Nếu cần nhiều worker, chuyển phần live sang Redis.
- > ~50 nhân viên: chuyển sang PostgreSQL, lưu ảnh lên ổ riêng/S3.
- **Pháp lý**: giám sát thiết bị là xử lý dữ liệu cá nhân. Ở Việt Nam cần có quy định nội bộ rõ ràng,
  thông báo và có sự đồng ý của nhân viên (đưa vào hợp đồng/nội quy), chỉ giám sát thiết bị công ty,
  giới hạn người được xem dữ liệu. Nên tham khảo bộ phận pháp chế trước khi triển khai.

## 5. Hướng mở rộng (giống Teramind bản đầy đủ)
| Giai đoạn | Tính năng |
|---|---|
| 2 | Cảnh báo theo quy tắc (vào web cấm, rảnh quá lâu) qua email/Telegram; xuất báo cáo Excel/PDF |
| 3 | DLP: theo dõi copy file ra USB, upload file, in ấn; chặn website |
| 4 | Phân quyền nhiều cấp (trưởng phòng chỉ xem phòng mình), SSO/AD, nhật ký truy cập dashboard |
| 5 | Agent macOS; quay video màn hình; chấm điểm rủi ro hành vi |
