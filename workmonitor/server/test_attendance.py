"""Kiểm thử tính năng chấm công và xuất file Excel (kèm các trường hợp biên)."""
import io
import os
import unittest
from datetime import datetime, timedelta

import openpyxl

os.environ["TM_DATABASE_URL"] = "sqlite:///:memory:"

from app import attendance, settings_store
from app.db import Base, SessionLocal, engine
from app.models import ActivityEvent, Employee, utcnow


class AttendanceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Base.metadata.create_all(engine)

    def setUp(self):
        self.db = SessionLocal()
        self.emp = Employee(
            hostname="PC-HR-01",
            os_user="lan_hr",
            display_name="Nguyễn Thị Lan",
            department="Nhân sự",
            token_hash="hash_lan_123",
        )
        self.db.add(self.emp)
        self.db.commit()

    def tearDown(self):
        self.db.rollback()
        self.db.query(ActivityEvent).delete()
        self.db.query(Employee).delete()
        self.db.commit()
        self.db.close()

    def test_attendance_calculation_and_late_detection(self):
        # Giả lập ngày làm việc trong quá khứ: 2026-11-20 (Thứ 6)
        # Giờ làm: 8:00 - 18:00 (GMT+7) -> tương đương 01:00 - 11:00 UTC
        # Nhân viên đến lúc 8:30 GMT+7 (01:30 UTC) -> đi muộn 30 phút
        # Nhân viên về lúc 17:30 GMT+7 (10:30 UTC) -> về sớm 30 phút
        ev1 = ActivityEvent(
            employee_id=self.emp.id,
            start=datetime(2026, 11, 20, 1, 30),
            end=datetime(2026, 11, 20, 6, 0),
            duration=4 * 3600 + 1800,
            app="excel.exe",
            title="Bang_cham_cong.xlsx",
            idle=False,
        )
        ev2 = ActivityEvent(
            employee_id=self.emp.id,
            start=datetime(2026, 11, 20, 6, 0),
            end=datetime(2026, 11, 20, 10, 30),
            duration=4 * 3600 + 1800,
            app="word.exe",
            title="Quy_che_cong_ty.docx",
            idle=False,
        )
        self.db.add_all([ev1, ev2])
        self.db.commit()

        start_utc = datetime(2026, 11, 20, 0, 0)
        end_utc = datetime(2026, 11, 20, 23, 59)

        records = attendance.calculate_attendance(self.db, start_utc, end_utc, tz_offset=420)
        self.assertEqual(len(records), 1)

        rec = records[0]
        self.assertEqual(rec["employee_name"], "Nguyễn Thị Lan")
        self.assertEqual(rec["first_seen"], "08:30:00")
        self.assertEqual(rec["last_seen"], "17:30:00")
        self.assertEqual(rec["late_minutes"], 30)
        self.assertEqual(rec["early_leave_minutes"], 30)
        self.assertIn("Đi muộn 30p & Về sớm 30p", rec["status"])

    def test_today_ongoing_does_not_flag_early_leave(self):
        now = utcnow()
        now_loc = now + timedelta(hours=7)
        ev = ActivityEvent(
            employee_id=self.emp.id,
            start=now - timedelta(hours=1),
            end=now,
            duration=3600,
            app="code.exe",
            title="Coding Work",
            idle=False,
        )
        self.db.add(ev)
        self.db.commit()

        start_today = datetime(now.year, now.month, now.day, 0, 0)
        end_today = start_today + timedelta(days=1)

        records = attendance.calculate_attendance(self.db, start_today, end_today, tz_offset=420)
        self.assertEqual(len(records), 1)
        rec = records[0]

        # Nếu hiện tại chưa đến 18:00 (giờ kết thúc làm việc), early_leave_minutes phải là 0
        if now_loc.hour < 18:
            self.assertEqual(rec["early_leave_minutes"], 0, "Ngày hôm nay đang làm việc không được báo Về sớm")
            self.assertNotIn("Về sớm", rec["status"])

    def test_formula_injection_and_empty_name(self):
        emp_bad = Employee(
            hostname="PC-HACK",
            os_user="attacker",
            display_name="=HYPERLINK(\"http://evil.com\")",
            department="+CMD|'/C calc'!A0",
            token_hash="hash_hacker_123",
        )
        emp_empty = Employee(
            hostname="PC-GHOST",
            os_user="ghost",
            display_name="",
            department="",
            token_hash="hash_ghost_123",
        )
        self.db.add_all([emp_bad, emp_empty])
        self.db.commit()

        ev = ActivityEvent(
            employee_id=emp_bad.id,
            start=datetime(2026, 11, 20, 2, 0),
            end=datetime(2026, 11, 20, 3, 0),
            duration=3600,
            app="cmd.exe",
            idle=False,
        )
        self.db.add(ev)
        self.db.commit()

        # Không được crash khi sắp xếp
        records = attendance.calculate_attendance(
            self.db, datetime(2026, 11, 20, 0, 0), datetime(2026, 11, 20, 23, 59), tz_offset=420
        )
        self.assertTrue(len(records) >= 1)

        # Xuất Excel và kiểm tra ô đã được escape formula bằng ký tự '
        excel_bytes = attendance.export_attendance_excel(
            self.db, datetime(2026, 11, 20, 0, 0), datetime(2026, 11, 20, 23, 59), tz_offset=420
        )
        wb = openpyxl.load_workbook(io.BytesIO(excel_bytes))
        ws1 = wb["Bảng Chấm Công"]

        found_sanitized = False
        for row in ws1.iter_rows(min_row=5, values_only=True):
            if row[4] and str(row[4]).startswith("'="):
                found_sanitized = True
                break
        self.assertTrue(found_sanitized, "Chuỗi công thức phải được escape bằng ký tự nháy đơn")

        # Kiểm tra độ rộng cột A không bị phình to
        col_a_width = ws1.column_dimensions["A"].width
        self.assertTrue(col_a_width < 25, f"Cột A không được quá rộng, hiện tại là {col_a_width}")


if __name__ == "__main__":
    unittest.main()
