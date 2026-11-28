"""Kiểm thử tính năng cảnh báo: khớp quy tắc, cộng dồn thời gian rảnh, chống spam cooldown."""
import os
import unittest
from datetime import datetime, timedelta, timezone

# Dùng SQLite in-memory cho test
os.environ["TM_DATABASE_URL"] = "sqlite:///:memory:"

from app import alerts, settings_store
from app.db import Base, SessionLocal, engine
from app.models import ActivityEvent, AlertEvent, AlertRule, Employee, utcnow


class AlertSystemTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Base.metadata.create_all(engine)

    def setUp(self):
        self.db = SessionLocal()
        self.emp = Employee(
            hostname="PC-TEST-01",
            os_user="nv_test",
            display_name="Nhân viên Test",
            token_hash="dummy_hash_123",
        )
        self.db.add(self.emp)
        self.db.commit()

        # Tạo 3 quy tắc mẫu
        self.rule_dom = AlertRule(name="Web mạng xã hội", rule_type="domain", pattern="facebook.com,tiktok.com", severity="medium")
        self.rule_app = AlertRule(name="Game steam", rule_type="app", pattern="steam.exe", severity="high")
        self.rule_idle = AlertRule(name="Rảnh > 30 phút", rule_type="idle", pattern="30", severity="low")
        self.db.add_all([self.rule_dom, self.rule_app, self.rule_idle])
        self.db.commit()

    def tearDown(self):
        self.db.query(AlertEvent).delete()
        self.db.query(ActivityEvent).delete()
        self.db.query(AlertRule).delete()
        self.db.query(Employee).delete()
        self.db.commit()
        self.db.close()

    def test_domain_rule_matching(self):
        now = utcnow()
        ev = ActivityEvent(
            employee_id=self.emp.id,
            start=now - timedelta(minutes=2),
            end=now,
            duration=120,
            app="chrome.exe",
            title="Facebook - Home",
            domain="facebook.com",
            idle=False,
        )
        self.db.add(ev)
        self.db.commit()

        dispatches = alerts.check_and_create_alerts(self.db, self.emp, [ev])
        self.db.commit()

        self.assertEqual(len(dispatches), 1)
        self.assertEqual(dispatches[0]["rule_name"], "Web mạng xã hội")
        self.assertEqual(dispatches[0]["target"], "facebook.com")

        # Kiểm tra bản ghi trong DB
        saved = self.db.query(AlertEvent).filter(AlertEvent.employee_id == self.emp.id).first()
        self.assertIsNotNone(saved)
        self.assertEqual(saved.target, "facebook.com")

    def test_cooldown_prevents_duplicate_alert(self):
        now = utcnow()
        ev1 = ActivityEvent(
            employee_id=self.emp.id,
            start=now - timedelta(minutes=5),
            end=now - timedelta(minutes=3),
            duration=120,
            app="steam.exe",
            title="Steam Client",
            idle=False,
        )
        self.db.add(ev1)
        self.db.commit()

        dispatches1 = alerts.check_and_create_alerts(self.db, self.emp, [ev1])
        self.db.commit()
        self.assertEqual(len(dispatches1), 1)

        # Lần 2: Mở lại steam trong vòng 15 phút cooldown -> không được sinh cảnh báo mới
        ev2 = ActivityEvent(
            employee_id=self.emp.id,
            start=now - timedelta(minutes=2),
            end=now,
            duration=120,
            app="steam.exe",
            title="Steam Store",
            idle=False,
        )
        self.db.add(ev2)
        self.db.commit()

        dispatches2 = alerts.check_and_create_alerts(self.db, self.emp, [ev2])
        self.db.commit()
        self.assertEqual(len(dispatches2), 0, "Cooldown phải chặn cảnh báo trùng lặp")

    def test_continuous_idle_chain_accumulation(self):
        now = utcnow()
        # Tạo chuỗi 6 sự kiện rảnh liên tiếp (mỗi đoạn 5 phút = tổng 30 phút)
        # Giả lập agent cắt đoạn mỗi 5 phút
        base_time = now - timedelta(minutes=30)
        events = []
        for i in range(6):
            start = base_time + timedelta(minutes=i * 5)
            end = start + timedelta(minutes=5)
            ev = ActivityEvent(
                employee_id=self.emp.id,
                start=start,
                end=end,
                duration=300,
                idle=True,
            )
            events.append(ev)

        # Ingest 5 sự kiện đầu (25 phút rảnh) -> Chưa chạm ngưỡng 30 phút
        for ev in events[:5]:
            self.db.add(ev)
        self.db.commit()

        dispatches_early = alerts.check_and_create_alerts(self.db, self.emp, events[:5])
        self.db.commit()
        self.assertEqual(len(dispatches_early), 0, "Chưa đủ 30 phút rảnh thì chưa cảnh báo")

        # Ingest sự kiện thứ 6 (đạt mốc 30 phút rảnh)
        self.db.add(events[5])
        self.db.commit()

        dispatches_final = alerts.check_and_create_alerts(self.db, self.emp, [events[5]])
        self.db.commit()
        self.assertEqual(len(dispatches_final), 1, "Cộng dồn đủ 30 phút rảnh phải kích hoạt cảnh báo")
        self.assertIn("Không hoạt động", dispatches_final[0]["target"])


if __name__ == "__main__":
    unittest.main()
