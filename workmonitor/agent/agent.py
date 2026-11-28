"""WorkMonitor Agent — chạy công khai trên máy nhân viên (có icon khay hệ thống + thông báo giám sát).

Cách chạy:
    python agent.py                       # đọc config.json cạnh file
    python agent.py --server http://10.0.0.5:8000 --enroll-key XXX
    python agent.py --simulate --no-tray  # chạy thử trên Linux/macOS với dữ liệu giả lập
    agent.exe --install / --uninstall     # bật/tắt tự khởi động cùng Windows (HKCU\\...\\Run)
"""
import argparse
import getpass
import io
import json
import logging
import os
import socket
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

import httpx

from store import LocalStore

VERSION = "1.0.0"
IS_WIN = sys.platform == "win32"
APP_NAME = "WorkMonitor"

if getattr(sys, "frozen", False):
    APP_DIR = Path(sys.executable).parent
else:
    APP_DIR = Path(__file__).resolve().parent

DATA_DIR = Path(os.getenv("LOCALAPPDATA") or Path.home() / ".local" / "share") / APP_NAME
DATA_DIR.mkdir(parents=True, exist_ok=True)

log = logging.getLogger("agent")

DEFAULT_CONFIG = {
    "screenshots_enabled": True,
    "screenshot_interval_min": 3,
    "idle_threshold_sec": 300,
    "upload_interval_sec": 60,
    "monitoring_notice": "Máy tính này đang được công ty giám sát hoạt động theo chính sách sử dụng thiết bị.",
}

SIMULATE = False  # True khi chạy --simulate hoặc không phải Windows
MAX_SEGMENT = timedelta(minutes=5)  # cắt đoạn dài để dữ liệu lên server gần thời gian thực


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def setup_logging(verbose: bool):
    handlers = [RotatingFileHandler(DATA_DIR / "agent.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")]
    if sys.stderr:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s", handlers=handlers)


def message_box(text: str, title: str = APP_NAME):
    if IS_WIN:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, title, 0x40 | 0x40000)  # INFO | TOPMOST
    else:
        log.info("[THÔNG BÁO] %s", text)


# ---------------------------------------------------------------- API client
class Api:
    def __init__(self, server: str, enroll_key: str, store: LocalStore):
        self.server = server.rstrip("/")
        self.enroll_key = enroll_key
        self.store = store
        self.client = httpx.Client(timeout=20)
        self.config = {**DEFAULT_CONFIG, **(store.get("config") or {})}
        self._reg_lock = threading.Lock()

    @property
    def token(self):
        return self.store.get("token")

    def _headers(self):
        return {"Authorization": f"Bearer {self.token}"}

    def register(self):
        r = self.client.post(f"{self.server}/api/agent/register", json={
            "enroll_key": self.enroll_key, "hostname": socket.gethostname(),
            "os_user": getpass.getuser(), "agent_version": VERSION,
        })
        r.raise_for_status()
        data = r.json()
        self.store.set("token", data["token"])
        self._apply_config(data["config"])
        log.info("Đăng ký thành công, employee_id=%s", data["employee_id"])

    def ensure_registered(self):
        with self._reg_lock:  # nhiều luồng cùng gọi -> chỉ đăng ký 1 lần
            self._ensure_registered()

    def _ensure_registered(self):
        while not self.token:
            try:
                self.register()
            except Exception as e:  # noqa: BLE001
                log.warning("Chưa đăng ký được với server (%s), thử lại sau 30s", e)
                time.sleep(30)

    def _apply_config(self, cfg: dict):
        if cfg:
            self.config.update(cfg)
            self.store.set("config", self.config)

    def _request(self, method, path, extra_headers=None, **kw):
        def send():
            return self.client.request(method, f"{self.server}{path}",
                                       headers={**self._headers(), **(extra_headers or {})}, **kw)
        r = send()  # httpx.Client an toàn khi dùng chung giữa các luồng
        if r.status_code == 401:  # token bị thu hồi / server reset -> đăng ký lại
            self.store.set("token", None)
            self.ensure_registered()
            r = send()
        r.raise_for_status()
        return r.json()

    def send_events(self, events: list[dict], current_app: str, current_idle: bool):
        data = self._request("POST", "/api/agent/events",
                             json={"events": events, "current_app": current_app, "current_idle": current_idle})
        self._apply_config(data.get("config"))
        return data

    def live_status(self) -> dict:
        return self._request("GET", "/api/agent/live")

    def send_frame(self, jpeg: bytes) -> dict:
        return self._request("POST", "/api/agent/live/frame", content=jpeg,
                             extra_headers={"Content-Type": "image/jpeg"})

    def send_processes(self, snapshot: dict):
        return self._request("POST", "/api/agent/processes", json=snapshot)

    def send_screenshot(self, path: Path, taken_at: str, app: str, title: str):
        with open(path, "rb") as f:
            self._request("POST", "/api/agent/screenshot",
                          data={"taken_at": taken_at, "app": app, "title": title},
                          files={"image": (path.name, f, "image/jpeg")})


# ---------------------------------------------------------------- Tracker
class Tracker(threading.Thread):
    """Lấy mẫu mỗi giây, gom thành các đoạn (segment) liên tục cùng cửa sổ / trạng thái rảnh."""

    def __init__(self, collector, api: Api, store: LocalStore, stop: threading.Event):
        super().__init__(daemon=True, name="tracker")
        self.collector, self.api, self.store, self.stop = collector, api, store, stop
        self.seg = None  # dict: start, app, title, domain, idle
        self.current = ("", "", "", False)
        self.screenshotter = None

    def _close(self, end: datetime):
        s = self.seg
        if s and end > s["start"] + timedelta(seconds=1):
            self.store.add_event({"start": s["start"].isoformat(), "end": end.isoformat(),
                                  "app": s["app"], "title": s["title"][:2000],
                                  "domain": s["domain"], "idle": s["idle"]})
        self.seg = None

    def _open(self, start, app, title, domain, idle):
        self.seg = {"start": start, "app": app, "title": title, "domain": domain, "idle": idle}

    def run(self):
        if IS_WIN:
            try:
                from collector_win import ensure_default_desktop
                ensure_default_desktop()
            except Exception:
                pass
        while not self.stop.is_set():
            try:
                self.tick()
            except Exception:  # noqa: BLE001
                log.exception("Lỗi tracker")
            self.stop.wait(1.0)
        self._close(utcnow())

    def tick(self):
        now = utcnow()
        threshold = int(self.api.config.get("idle_threshold_sec", 300))
        idle_for = self.collector.idle_seconds()
        idle = idle_for >= threshold or self.collector.is_locked()
        if idle:
            app, title, domain = "", "", ""
        else:
            app, title, domain = self.collector.foreground()
        self.current = (app, title, domain, idle)

        s = self.seg
        if s is None:
            self._open(now, app, title, domain, idle)
            return
        if idle and not s["idle"]:
            # chuyển sang rảnh: lùi thời điểm bắt đầu rảnh về lần thao tác cuối
            idle_start = max(s["start"], now - timedelta(seconds=min(idle_for, 86400)))
            self._close(idle_start)
            self._open(idle_start, "", "", "", True)
            return
        changed = (app, title, domain, idle) != (s["app"], s["title"], s["domain"], s["idle"])
        if changed or now - s["start"] >= MAX_SEGMENT:
            self._close(now)
            self._open(now, app, title, domain, idle)
            if not idle and self.screenshotter and domain in ("youtube.com", "facebook.com", "tiktok.com", "shopee.vn"):
                self.screenshotter.trigger_capture(app, title)


# ---------------------------------------------------------------- Screenshots
class Screenshotter(threading.Thread):
    def __init__(self, api: Api, store: LocalStore, tracker: Tracker, stop: threading.Event):
        super().__init__(daemon=True, name="screenshots")
        self.api, self.store, self.tracker, self.stop = api, store, tracker, stop
        self.dir = DATA_DIR / "pending_shots"
        self.dir.mkdir(exist_ok=True)

    def run(self):
        if IS_WIN:
            try:
                from collector_win import ensure_default_desktop
                ensure_default_desktop()
            except Exception:
                pass
        self.stop.wait(5)
        cfg = self.api.config
        app, title, _, idle = self.tracker.current
        if cfg.get("screenshots_enabled") and not idle:
            try:
                self.capture(app, title)
            except Exception:
                log.exception("Không chụp được ảnh khởi đầu")
        while not self.stop.is_set():
            cfg = self.api.config
            interval = max(1, int(cfg.get("screenshot_interval_min", 10))) * 60
            self.stop.wait(interval)
            app, title, _, idle = self.tracker.current
            if cfg.get("screenshots_enabled") and not idle:
                try:
                    self.capture(app, title)
                except Exception:  # noqa: BLE001
                    log.exception("Không chụp được màn hình")

    def capture(self, app: str, title: str):
        data = grab_jpeg((1920, 1080), 60, simulated=SIMULATE, caption=title)
        ts = utcnow()
        path = self.dir / f"{ts.strftime('%Y%m%d_%H%M%S')}.jpg"
        path.write_bytes(data)
        self.store.add_shot(str(path), ts.isoformat(), app, title[:2000])
        log.debug("Đã chụp %s (%d KB)", path.name, len(data) // 1024)

    def trigger_capture(self, app: str, title: str):
        """Chụp ngay lập tức khi phát hiện hành vi cần ghi nhận (ví dụ: mở web cấm)."""
        now = time.time()
        if now - getattr(self, "_last_trigger", 0) >= 30:
            self._last_trigger = now
            try:
                self.capture(app, title)
            except Exception:  # noqa: BLE001
                log.exception("Lỗi chụp trigger màn hình")


def grab_jpeg(max_size: tuple[int, int], quality: int, simulated: bool = False, caption: str = "") -> bytes:
    """Chụp toàn bộ các màn hình, thu nhỏ và nén JPEG."""
    from PIL import Image, ImageDraw

    if not simulated and IS_WIN:
        try:
            from collector_win import ensure_default_desktop
            ensure_default_desktop()
        except Exception:
            pass

    if simulated:  # không có màn hình thật (test trên server Linux)
        img = Image.new("RGB", (1280, 720), (32, 36, 44))
        d = ImageDraw.Draw(img)
        d.rectangle((0, 0, 1280, 40), fill=(40, 90, 170))
        d.text((14, 14), caption or "Simulated desktop", fill="white")
        d.text((14, 680), utcnow().astimezone().strftime("%H:%M:%S"), fill=(200, 200, 200))
    else:
        import mss
        with getattr(mss, "MSS", mss.mss)() as sct:  # mss>=10 đổi tên mss.mss -> mss.MSS
            raw = sct.grab(sct.monitors[0])  # monitors[0] = gộp tất cả màn hình
        img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
    img.thumbnail(max_size)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality, optimize=True)
    return buf.getvalue()


# ---------------------------------------------------------------- Live view
class LiveStreamer(threading.Thread):
    """Hỏi server mỗi 3 giây xem quản trị viên có đang mở "Xem trực tiếp" không;
    nếu có thì gửi khung hình ~1 hình/giây và báo cho nhân viên biết qua icon khay."""

    def __init__(self, api: "Api", stop: threading.Event, tracker: "Tracker"):
        super().__init__(daemon=True, name="live")
        self.api, self.stop, self.tracker = api, stop, tracker
        self.active = False
        self.on_change = lambda active, viewers: None

    def _set(self, active: bool, viewers=()):
        if active != self.active:
            self.active = active
            log.info("Xem trực tiếp: %s %s", "BẮT ĐẦU" if active else "kết thúc", ",".join(viewers))
            try:
                self.on_change(active, list(viewers))
            except Exception:  # noqa: BLE001
                log.exception("Lỗi cập nhật icon")

    def run(self):
        if IS_WIN:
            try:
                from collector_win import ensure_default_desktop
                ensure_default_desktop()
            except Exception:
                pass
        self.api.ensure_registered()
        while not self.stop.is_set():
            try:
                st = self.api.live_status()
                if not st.get("active"):
                    self._set(False)
                    self.stop.wait(3)
                    continue
                self._set(True, st.get("viewers", []))
                interval = max(0.3, st.get("interval_ms", 1000) / 1000)
                # gửi liên tục cho tới khi server báo phiên đã kết thúc
                while not self.stop.is_set():
                    t0 = time.time()
                    frame = grab_jpeg((1600, 900), 50, simulated=SIMULATE, caption=self.tracker.current[1])
                    if not self.api.send_frame(frame).get("active"):
                        break
                    self.stop.wait(max(0.0, interval - (time.time() - t0)))
                self._set(False)
            except Exception as e:  # noqa: BLE001
                self._set(False)
                log.debug("Live: %s", e)
                self.stop.wait(5)


# ---------------------------------------------------------------- Processes (Task Manager)
class ProcessReporter:
    """Thu thập danh sách tiến trình giống Task Manager: tên, PID, %CPU, RAM, cửa sổ, người chạy."""

    def __init__(self, collector):
        import psutil
        self.psutil = psutil
        self.collector = collector
        self.ncpu = psutil.cpu_count() or 1
        psutil.cpu_percent(None)
        for p in psutil.process_iter():  # mồi cpu_percent (lần đầu luôn = 0)
            try:
                p.cpu_percent(None)
            except psutil.Error:
                pass

    def snapshot(self) -> dict:
        ps = self.psutil
        try:
            windows, fg_pid = self.collector.windows_by_pid()
        except Exception:  # noqa: BLE001
            windows, fg_pid = {}, 0
        procs = []
        for p in ps.process_iter(["pid", "name", "exe", "username", "create_time", "memory_info"]):
            try:
                info = p.info
                if info["pid"] in (0, 4) or not info["name"]:  # System Idle / System
                    continue
                cpu = p.cpu_percent(None) / self.ncpu
                mem = info["memory_info"].rss if info["memory_info"] else 0
                procs.append({
                    "pid": info["pid"], "name": info["name"][:256], "exe": (info["exe"] or "")[:512],
                    "cpu": round(cpu, 1), "memory": mem, "user": (info["username"] or "").split("\\")[-1][:128],
                    "started": datetime.fromtimestamp(info["create_time"], timezone.utc).isoformat()
                    if info["create_time"] else None,
                    "windows": windows.get(info["pid"], [])[:20], "foreground": info["pid"] == fg_pid,
                })
            except (ps.Error, OSError, ValueError):
                continue
        procs.sort(key=lambda x: (not x["windows"], -x["memory"]))  # ứng dụng có cửa sổ lên trước
        vm = ps.virtual_memory()
        return {"taken_at": utcnow().isoformat(), "cpu_total": ps.cpu_percent(None),
                "memory_total": vm.total, "memory_used": vm.total - vm.available,
                "processes": procs[:1500]}


# ---------------------------------------------------------------- Uploader
class Uploader(threading.Thread):
    def __init__(self, api: Api, store: LocalStore, tracker: Tracker, stop: threading.Event,
                 processes: "ProcessReporter | None" = None):
        super().__init__(daemon=True, name="uploader")
        self.api, self.store, self.tracker, self.stop = api, store, tracker, stop
        self.processes = processes
        self.last_ok: datetime | None = None
        self.last_error = ""
        self._lock = threading.Lock()  # lúc thoát, 2 luồng cùng flush -> gửi trùng 1 lô events

    def run(self):
        if IS_WIN:
            try:
                from collector_win import ensure_default_desktop
                ensure_default_desktop()
            except Exception:
                pass
        self.api.ensure_registered()
        while not self.stop.is_set():
            self.flush()
            self.stop.wait(max(10, int(self.api.config.get("upload_interval_sec", 60))))
        self.flush()

    def flush(self):
        with self._lock:
            self._flush()

    def _flush(self):
        try:
            app, _, _, idle = self.tracker.current
            sent_any = False
            while True:
                batch = self.store.pending_events(500)
                if not batch and sent_any:
                    break
                self.api.send_events([b for _, b in batch], app, idle)  # gửi cả khi rỗng = heartbeat
                self.store.delete_events([i for i, _ in batch])
                sent_any = True
                if len(batch) < 500:
                    break
            for shot_id, path, taken_at, sapp, stitle in self.store.pending_shots():
                p = Path(path)
                if p.exists():
                    self.api.send_screenshot(p, taken_at, sapp, stitle)
                    p.unlink(missing_ok=True)
                self.store.delete_shot(shot_id)
            if self.processes:  # danh sách tiến trình chỉ gửi bản mới nhất, không xếp hàng
                self.api.send_processes(self.processes.snapshot())
            self.last_ok, self.last_error = utcnow(), ""
        except Exception as e:  # noqa: BLE001
            self.last_error = str(e)
            log.warning("Gửi dữ liệu thất bại, sẽ thử lại: %s", e)
            self.store.trim_events()


# ---------------------------------------------------------------- Tray
def run_tray(api: Api, uploader: Uploader, live: "LiveStreamer", stop: threading.Event, allow_exit: bool):
    import pystray
    from PIL import Image, ImageDraw

    def make_icon(color):
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.ellipse((4, 4, 60, 60), fill=color)
        d.ellipse((22, 22, 42, 42), fill=(255, 255, 255))
        return img

    normal_img, live_img = make_icon((22, 163, 74)), make_icon((220, 38, 38))
    tip_normal = f"{APP_NAME}: máy đang được giám sát"

    def status(_):
        if live.active:
            return "● Quản trị viên đang xem màn hình trực tiếp"
        if uploader.last_error:
            return "Trạng thái: mất kết nối, đang lưu tạm"
        return "Trạng thái: đang hoạt động"

    items = [
        pystray.MenuItem(f"{APP_NAME} — máy này đang được giám sát", None, enabled=False),
        pystray.MenuItem(status, None, enabled=False),
        pystray.MenuItem("Xem thông báo giám sát",
                         lambda: threading.Thread(target=message_box,
                                                  args=(api.config["monitoring_notice"],)).start()),
    ]
    if allow_exit:
        items.append(pystray.MenuItem("Thoát", lambda icon: (stop.set(), icon.stop())))
    icon = pystray.Icon(APP_NAME, normal_img, tip_normal, pystray.Menu(*items))

    # Minh bạch: khi có người xem trực tiếp, icon chuyển đỏ + hiện thông báo Windows
    def on_live(active: bool, viewers: list[str]):
        icon.icon = live_img if active else normal_img
        icon.title = f"{APP_NAME}: đang được xem màn hình trực tiếp" if active else tip_normal
        if active:
            who = f" ({', '.join(viewers)})" if viewers else ""
            icon.notify(f"Quản trị viên{who} đang xem màn hình của bạn trực tiếp.", APP_NAME)
        else:
            icon.notify("Đã kết thúc phiên xem màn hình trực tiếp.", APP_NAME)
        icon.update_menu()

    live.on_change = on_live
    icon.run()


# ---------------------------------------------------------------- Autostart
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def set_autostart(enable: bool):
    if not IS_WIN:
        print("Autostart chỉ hỗ trợ Windows")
        return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enable:
            cmd = f'"{sys.executable}"' if getattr(sys, "frozen", False) else \
                f'"{sys.executable}" "{Path(__file__).resolve()}"'
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, cmd)
            print("Đã bật tự khởi động cùng Windows")
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except FileNotFoundError:
                pass
            print("Đã tắt tự khởi động")


# ---------------------------------------------------------------- main
def load_file_config() -> dict:
    f = APP_DIR / "config.json"
    # utf-8-sig: install.ps1 (PowerShell 5.1 Set-Content -Encoding UTF8) ghi kèm BOM
    return json.loads(f.read_text(encoding="utf-8-sig")) if f.exists() else {}


def main():
    ap = argparse.ArgumentParser(description="WorkMonitor Agent")
    ap.add_argument("--server")
    ap.add_argument("--enroll-key")
    ap.add_argument("--simulate", action="store_true", help="dùng dữ liệu giả lập (không cần Windows)")
    ap.add_argument("--no-tray", action="store_true")
    ap.add_argument("--no-notice", action="store_true", help="không hiện thông báo giám sát")
    ap.add_argument("--install", action="store_true")
    ap.add_argument("--uninstall", action="store_true")
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--run-seconds", type=int, default=0, help="tự dừng sau N giây (để test)")
    args = ap.parse_args()

    if args.install or args.uninstall:
        set_autostart(args.install)
        return

    setup_logging(args.verbose)
    fc = load_file_config()
    server = args.server or fc.get("server_url") or "http://localhost:8000"
    enroll_key = args.enroll_key or fc.get("enroll_key") or ""
    allow_exit = bool(fc.get("allow_exit", False))
    no_tray = args.no_tray or bool(fc.get("no_tray", False))
    no_notice = args.no_notice or bool(fc.get("no_notice", False))

    store = LocalStore(DATA_DIR / "queue.db")
    api = Api(server, enroll_key, store)

    global SIMULATE
    SIMULATE = args.simulate or not IS_WIN
    if SIMULATE:
        from collector_sim import SimCollector
        collector = SimCollector()
        log.info("Chạy chế độ giả lập")
    else:
        from collector_win import WindowsCollector
        collector = WindowsCollector()

    # Thông báo giám sát: hiện ở lần chạy đầu tiên của mỗi tài khoản người dùng
    if not no_notice and not store.get("notice_shown"):
        threading.Thread(target=message_box, args=(api.config["monitoring_notice"],), daemon=True).start()
        store.set("notice_shown", utcnow().isoformat())

    stop = threading.Event()
    tracker = Tracker(collector, api, store, stop)
    uploader = Uploader(api, store, tracker, stop, ProcessReporter(collector))
    shots = Screenshotter(api, store, tracker, stop)
    tracker.screenshotter = shots
    live = LiveStreamer(api, stop, tracker)
    for t in (tracker, uploader, shots, live):
        t.start()
    log.info("WorkMonitor agent %s đã chạy, server=%s", VERSION, server)

    if args.run_seconds:
        threading.Timer(args.run_seconds, stop.set).start()

    try:
        if IS_WIN and not no_tray:
            # icon.run() chặn luồng chính -> thoát bằng os._exit, nhưng gửi nốt dữ liệu trước
            threading.Thread(target=lambda: (stop.wait(), tracker.join(3), uploader.flush(), os._exit(0)),
                             daemon=True).start()
            run_tray(api, uploader, live, stop, allow_exit)
        else:
            while not stop.is_set():
                stop.wait(1)
    except KeyboardInterrupt:
        stop.set()
    tracker.join(3)
    uploader.flush()


if __name__ == "__main__":
    main()
