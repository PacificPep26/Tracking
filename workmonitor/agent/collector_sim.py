"""Bộ thu thập giả lập — để chạy thử agent trên Linux/macOS hoặc demo khi chưa có máy Windows."""
import random
import time

SCENARIOS = [
    ("code.exe", "main.py - project - Visual Studio Code", ""),
    ("chrome.exe", "Pull requests · GitHub - Google Chrome", "github.com"),
    ("chrome.exe", "YouTube - Google Chrome", "youtube.com"),
    ("excel.exe", "Bao_cao_Q4.xlsx - Excel", ""),
    ("teams.exe", "Họp giao ban | Microsoft Teams", ""),
    ("chrome.exe", "Facebook - Google Chrome", "facebook.com"),
    ("msedge.exe", "Stack Overflow - Microsoft Edge", "stackoverflow.com"),
    ("outlook.exe", "Hộp thư đến - Outlook", ""),
]


class SimCollector:
    def __init__(self, switch_every: float = 8.0):
        self._cur = random.choice(SCENARIOS)
        self._next_switch = time.time() + switch_every
        self._switch_every = switch_every
        self._idle_until = 0.0

    def idle_seconds(self) -> float:
        now = time.time()
        if now < self._idle_until:
            return 9999.0
        if random.random() < 0.003:  # thỉnh thoảng rời máy
            self._idle_until = now + 20
        return 0.0

    def foreground(self):
        if time.time() > self._next_switch:
            self._cur = random.choice(SCENARIOS)
            self._next_switch = time.time() + random.uniform(0.5, 1.5) * self._switch_every
        return self._cur

    def is_locked(self) -> bool:
        return False

    def windows_by_pid(self):
        """Giả lập: gán cửa sổ hiện tại cho tiến trình python đang chạy."""
        import os
        return {os.getpid(): [self._cur[1]]}, os.getpid()
