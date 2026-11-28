"""Thu thập thông tin cửa sổ đang dùng + thời gian rảnh trên Windows (ctypes + psutil)."""
import ctypes
import ctypes.wintypes as wt
import logging
import threading
from urllib.parse import urlparse

log = logging.getLogger("collector")
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

# Cốc Cốc (và Yandex) chạy dưới tên tiến trình browser.exe
BROWSERS_CHROMIUM = {"chrome.exe", "msedge.exe", "brave.exe", "opera.exe", "vivaldi.exe", "coccoc.exe", "browser.exe"}
BROWSERS_FIREFOX = {"firefox.exe"}


def ensure_default_desktop() -> bool:
    """Đảm bảo thread hiện tại gắn vào desktop 'Default' của người dùng
    (tránh trường hợp chạy từ subprocess / service trên desktop riêng biệt)."""
    try:
        h_desk = user32.OpenDesktopW("Default", 0, False, 0x01FF)
        if h_desk:
            return bool(user32.SetThreadDesktop(h_desk))
    except Exception:
        pass
    return False


# Gắn main thread ngay khi nạp module
ensure_default_desktop()

import psutil


def fallback_domain_from_title(title: str) -> str:
    """Nhận diện tên miền từ tiêu đề cửa sổ khi thanh địa chỉ bị ẩn (ví dụ: xem video toàn màn hình)."""
    t = (title or "").lower()
    if " - youtube" in t or t.startswith("youtube") or "youtube - " in t:
        return "youtube.com"
    if "facebook" in t:
        return "facebook.com"
    if "tiktok" in t:
        return "tiktok.com"
    if "shopee" in t:
        return "shopee.vn"
    if "github" in t:
        return "github.com"
    return ""


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.UINT), ("dwTime", wt.DWORD)]


def idle_seconds() -> float:
    lii = LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
    if not user32.GetLastInputInfo(ctypes.byref(lii)):
        return 0.0
    # GetTickCount quay vòng sau ~49 ngày nên tính theo modulo 2^32
    return ((kernel32.GetTickCount() - lii.dwTime) & 0xFFFFFFFF) / 1000.0


def _window_title(hwnd) -> str:
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def _process_name(hwnd) -> str:
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    try:
        return psutil.Process(pid.value).name().lower()
    except (psutil.Error, ValueError):
        return ""


def to_domain(url: str) -> str:
    url = (url or "").strip()
    if not url or " " in url:
        return ""
    if "://" not in url:
        url = "https://" + url
    host = (urlparse(url).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return host if "." in host or host == "localhost" else ""


class _UrlReader:
    """Đọc địa chỉ trang từ thanh địa chỉ trình duyệt qua UI Automation.
    Chỉ lưu TÊN MIỀN (không lưu đường dẫn/tham số) để hạn chế thu thập dữ liệu cá nhân."""

    def __init__(self):
        self._tls = threading.local()
        self._auto = None
        self._auto_loaded = False

    def _get_auto(self):
        if not self._auto_loaded:
            self._auto_loaded = True
            try:
                ensure_default_desktop()
                import uiautomation as auto
                auto.SetGlobalSearchTimeout(0.5)
                self._auto = auto
            except Exception:  # noqa: BLE001
                log.warning("Không có uiautomation — sẽ không ghi nhận domain trình duyệt")
                self._auto = None
        return self._auto

    def domain(self, hwnd, app: str) -> str:
        auto = self._get_auto()
        if not auto or app not in BROWSERS_CHROMIUM | BROWSERS_FIREFOX:
            return ""
        try:
            # COM phải được khởi tạo trong từng luồng gọi (Tracker chạy ở luồng riêng); giữ tham chiếu để không bị huỷ
            if not hasattr(self._tls, "com"):
                self._tls.com = auto.UIAutomationInitializerInThread()
            win = auto.ControlFromHandle(hwnd)
            if app in BROWSERS_FIREFOX:
                edit = win.EditControl(searchDepth=15, AutomationId="urlbar-input")
            else:
                # thanh địa chỉ Chromium có ClassName cố định, không phụ thuộc ngôn ngữ giao diện
                edit = win.EditControl(searchDepth=12, ClassName="OmniboxViewViews")
                if not edit.Exists(0.2, 0.1):
                    edit = win.EditControl(searchDepth=12, foundIndex=1)
            if not edit.Exists(0.3, 0.1):
                return ""
            return to_domain(edit.GetValuePattern().Value)
        except Exception:  # noqa: BLE001
            log.debug("Không đọc được URL của %s", app, exc_info=True)
            return ""


class WindowsCollector:
    def __init__(self):
        self._url = _UrlReader()
        self._last_key = None
        self._last_domain = ""

    def idle_seconds(self) -> float:
        return idle_seconds()

    def foreground(self) -> tuple[str, str, str]:
        """Trả về (tên tiến trình, tiêu đề cửa sổ, domain)."""
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            ensure_default_desktop()
            hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return "", "", ""
        app = _process_name(hwnd)
        title = _window_title(hwnd)
        key = (hwnd, title)
        if key != self._last_key:  # chỉ đọc URL khi đổi tab/cửa sổ cho nhẹ máy
            self._last_key = key
            dom = self._url.domain(hwnd, app)
            if not dom and app in BROWSERS_CHROMIUM | BROWSERS_FIREFOX:
                dom = fallback_domain_from_title(title)
            self._last_domain = dom
        return app, title, self._last_domain

    def windows_by_pid(self) -> tuple[dict[int, list[str]], int]:
        """Các cửa sổ đang hiển thị theo PID (để tách "Ứng dụng" và "Tiến trình nền" như Task Manager)
        + PID của cửa sổ đang được dùng."""
        ensure_default_desktop()
        result: dict[int, list[str]] = {}
        GWL_EXSTYLE, WS_EX_TOOLWINDOW = -20, 0x80
        EnumProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

        def cb(hwnd, _):
            if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, 4):  # bỏ cửa sổ con (GW_OWNER)
                return True
            if user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW:
                return True
            title = _window_title(hwnd)
            if title:
                pid = wt.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                result.setdefault(pid.value, []).append(title[:300])
            return True

        user32.EnumWindows(EnumProc(cb), 0)
        fg = wt.DWORD()
        hwnd = user32.GetForegroundWindow()
        if hwnd:
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(fg))
        return result, fg.value

    def is_locked(self) -> bool:
        app, _, _ = self.foreground()
        if app in ("lockapp.exe", "logonui.exe"):
            return True
        if not app:
            return self.idle_seconds() >= 5.0
        return False
