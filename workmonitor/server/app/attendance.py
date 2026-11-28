"""Tính toán báo cáo chấm công (giờ đến, giờ về, đi muộn, về sớm) và xuất file Excel."""
import io
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Sequence

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy.orm import Session

from . import settings_store
from .models import ActivityEvent, Employee, utcnow
from .reports import _clip, _events, load_classifier

WEEKDAYS_VN = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ nhật"]


def _sanitize(val):
    """Chống Formula Injection trong file Excel (chuỗi bắt đầu bằng =, +, -, @)."""
    if isinstance(val, str) and val.startswith(("=", "+", "-", "@")):
        return "'" + val
    return val


def calculate_attendance(
    db: Session,
    start: datetime,
    end: datetime,
    tz_offset: int = 420,
    employee_id: int | None = None,
) -> list[dict]:
    """Tính toán bảng chấm công từng ngày cho nhân viên dựa trên các sự kiện hoạt động thực tế."""
    cfg = settings_store.get_all(db)
    work_start_hour = max(0, min(23, int(cfg.get("work_start_hour", 8))))
    work_end_hour = max(0, min(23, int(cfg.get("work_end_hour", 18))))

    tz_delta = timedelta(minutes=tz_offset)
    now_loc = utcnow() + tz_delta
    today_loc = now_loc.date()

    events = _events(db, start, end, employee_id)
    clf = load_classifier(db)

    emp_query = db.query(Employee)
    if employee_id is not None:
        emp_query = emp_query.filter(Employee.id == employee_id)
    employees = {e.id: e for e in emp_query.all()}

    # Gom nhóm theo (employee_id, local_date)
    daily: dict[tuple[int, date], dict] = defaultdict(lambda: {
        "first_active": None,
        "last_active": None,
        "active_sec": 0,
        "idle_sec": 0,
        "productive_sec": 0,
        "unproductive_sec": 0,
        "neutral_sec": 0,
    })

    for ev in events:
        s, e, dur = _clip(ev, start, end)
        if dur <= 0:
            continue

        # Giờ địa phương dùng để xác định ngày
        s_loc = s + tz_delta
        day_date = s_loc.date()

        record = daily[(ev.employee_id, day_date)]

        if ev.idle:
            record["idle_sec"] += dur
        else:
            record["active_sec"] += dur
            cat = clf.classify(ev.app, ev.domain)
            if cat == "productive":
                record["productive_sec"] += dur
            elif cat == "unproductive":
                record["unproductive_sec"] += dur
            else:
                record["neutral_sec"] += dur

            # Dùng mốc thời gian gốc của event để không bị bóp méo khi gọi API giữa ngày
            orig_s_loc = ev.start + tz_delta
            orig_e_loc = ev.end + tz_delta

            if record["first_active"] is None or orig_s_loc < record["first_active"]:
                record["first_active"] = orig_s_loc
            if record["last_active"] is None or orig_e_loc > record["last_active"]:
                record["last_active"] = orig_e_loc

    results = []
    # Sắp xếp theo ngày giảm dần, sau đó theo tên nhân viên A->Z
    sorted_keys = sorted(
        daily.keys(),
        key=lambda k: (-k[1].toordinal(), (employees.get(k[0]).display_name or "") if employees.get(k[0]) else ""),
    )

    for emp_id, day_date in sorted_keys:
        emp = employees.get(emp_id)
        if not emp:
            continue
        rec = daily[(emp_id, day_date)]

        first_act = rec["first_active"]
        last_act = rec["last_active"]
        active_sec = rec["active_sec"]
        idle_sec = rec["idle_sec"]
        prod_sec = rec["productive_sec"]

        late_min = 0
        early_leave_min = 0
        is_workday = day_date.weekday() < 5  # Thứ 2 đến Thứ 6

        if first_act and last_act:
            expected_start = datetime(day_date.year, day_date.month, day_date.day, work_start_hour, 0)
            expected_end = datetime(day_date.year, day_date.month, day_date.day, work_end_hour, 0)

            if is_workday:
                # Tính đi muộn (cho phép châm chước 5 phút)
                if first_act > expected_start + timedelta(minutes=5):
                    late_min = int((first_act - expected_start).total_seconds() // 60)

                # Chỉ tính về sớm nếu là ngày trong quá khứ HOẶC ngày hôm nay đã qua giờ tan làm
                if day_date < today_loc or now_loc >= expected_end:
                    if last_act < expected_end - timedelta(minutes=5):
                        early_leave_min = int((expected_end - last_act).total_seconds() // 60)

            if not is_workday:
                status = "Làm việc cuối tuần"
            elif late_min > 0 and early_leave_min > 0:
                status = f"Đi muộn {late_min}p & Về sớm {early_leave_min}p"
            elif late_min > 0:
                status = f"Đi muộn {late_min} phút"
            elif early_leave_min > 0:
                status = f"Về sớm {early_leave_min} phút"
            else:
                status = "Đúng giờ"
        else:
            status = "Không có hoạt động"

        productivity_pct = round(100 * prod_sec / active_sec, 1) if active_sec > 0 else 0.0

        results.append({
            "employee_id": emp.id,
            "employee_name": emp.display_name or emp.os_user,
            "department": emp.department or "Chung",
            "date": day_date.isoformat(),
            "date_display": day_date.strftime("%d/%m/%Y"),
            "weekday": WEEKDAYS_VN[day_date.weekday()],
            "first_seen": first_act.strftime("%H:%M:%S") if first_act else "—",
            "last_seen": last_act.strftime("%H:%M:%S") if last_act else "—",
            "active_hours": round(active_sec / 3600, 2),
            "idle_hours": round(idle_sec / 3600, 2),
            "total_hours": round((active_sec + idle_sec) / 3600, 2),
            "productivity_pct": productivity_pct,
            "late_minutes": late_min,
            "early_leave_minutes": early_leave_min,
            "status": status,
        })

    return results


def export_attendance_excel(
    db: Session,
    start: datetime,
    end: datetime,
    tz_offset: int = 420,
    employee_id: int | None = None,
) -> bytes:
    """Tạo workbook Excel chứa dữ liệu chấm công và năng suất với định dạng chuyên nghiệp."""
    records = calculate_attendance(db, start, end, tz_offset, employee_id)

    wb = openpyxl.Workbook()
    # Sheet 1: Bảng Chấm Công
    ws1 = wb.active
    ws1.title = "Bảng Chấm Công"
    ws1.views.sheetView[0].showGridLines = True

    # Styling constants
    font_title = Font(name="Calibri", size=16, bold=True, color="1E3A8A")
    font_sub = Font(name="Calibri", size=10, italic=True, color="64748B")
    font_header = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    font_data = Font(name="Calibri", size=10)

    fill_header = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    fill_sub_header = PatternFill(start_color="2563EB", end_color="2563EB", fill_type="solid")
    fill_alt = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
    fill_highlight = PatternFill(start_color="FEF2F2", end_color="FEF2F2", fill_type="solid")

    border_thin = Side(border_style="thin", color="E2E8F0")
    box_border = Border(left=border_thin, right=border_thin, top=border_thin, bottom=border_thin)

    align_center = Alignment(horizontal="center", vertical="center")
    align_left = Alignment(horizontal="left", vertical="center")
    align_right = Alignment(horizontal="right", vertical="center")

    # Title block
    tz_delta = timedelta(minutes=tz_offset)
    now_loc = utcnow() + tz_delta
    s_loc = (start + tz_delta).strftime("%d/%m/%Y")
    e_loc = (end + tz_delta).strftime("%d/%m/%Y")

    ws1.merge_cells("A1:L1")
    ws1["A1"] = "BÁO CÁO CHẤM CÔNG VÀ NĂNG SUẤT LÀM VIỆC"
    ws1["A1"].font = font_title
    ws1["A1"].alignment = align_left

    ws1.merge_cells("A2:L2")
    ws1["A2"] = f"Khoảng thời gian: Từ {s_loc} đến {e_loc} | Xuất ngày: {now_loc.strftime('%d/%m/%Y %H:%M')}"
    ws1["A2"].font = font_sub
    ws1["A2"].alignment = align_left

    headers1 = [
        "STT", "Ngày", "Thứ", "Mã NV", "Tên nhân viên", "Phòng ban",
        "Giờ đến", "Giờ về", "Giờ làm việc (h)", "Giờ rảnh (h)", "% Năng suất", "Trạng thái chấm công"
    ]

    ws1.row_dimensions[4].height = 28
    for col_idx, h in enumerate(headers1, 1):
        cell = ws1.cell(row=4, column=col_idx, value=h)
        cell.font = font_header
        cell.fill = fill_header
        cell.alignment = align_center
        cell.border = box_border

    row_idx = 5
    for idx, r in enumerate(records, 1):
        ws1.row_dimensions[row_idx].height = 20
        is_late = r["late_minutes"] > 0 or r["early_leave_minutes"] > 0
        fill_row = fill_highlight if is_late else (fill_alt if idx % 2 == 0 else None)

        row_vals = [
            idx,
            r["date_display"],
            r["weekday"],
            r["employee_id"],
            _sanitize(r["employee_name"]),
            _sanitize(r["department"]),
            r["first_seen"],
            r["last_seen"],
            r["active_hours"],
            r["idle_hours"],
            f"{r['productivity_pct']}%",
            _sanitize(r["status"]),
        ]

        for col_idx, val in enumerate(row_vals, 1):
            cell = ws1.cell(row=row_idx, column=col_idx, value=val)
            cell.font = font_data
            if fill_row:
                cell.fill = fill_row
            cell.border = box_border

            # Căn lề
            if col_idx in (1, 2, 3, 4, 7, 8):
                cell.alignment = align_center
            elif col_idx in (9, 10, 11):
                cell.alignment = align_right
            else:
                cell.alignment = align_left

            if col_idx == 12 and is_late:
                cell.font = Font(name="Calibri", size=10, bold=True, color="DC2626")

        row_idx += 1

    # Freeze panes và auto filter cho Sheet 1
    ws1.freeze_panes = "A5"
    if records:
        ws1.auto_filter.ref = f"A4:L{row_idx - 1}"

    # Sheet 2: Tổng Hợp Nhân Viên
    ws2 = wb.create_sheet(title="Tổng Hợp Nhân Viên")
    ws2.views.sheetView[0].showGridLines = True

    ws2.merge_cells("A1:H1")
    ws2["A1"] = "TỔNG HỢP NĂNG SUẤT VÀ CHUYÊN CẦN THEO NHÂN VIÊN"
    ws2["A1"].font = font_title
    ws2["A1"].alignment = align_left

    headers2 = [
        "Mã NV", "Tên nhân viên", "Phòng ban", "Số ngày làm việc",
        "Tổng giờ làm (h)", "Tổng giờ rảnh (h)", "Số lần đi muộn/về sớm", "% Năng suất TB"
    ]

    ws2.row_dimensions[3].height = 26
    for col_idx, h in enumerate(headers2, 1):
        cell = ws2.cell(row=3, column=col_idx, value=h)
        cell.font = font_header
        cell.fill = fill_sub_header
        cell.alignment = align_center
        cell.border = box_border

    # Tính tổng hợp chính xác theo trọng số giờ làm việc
    emp_summary: dict[int, dict] = defaultdict(lambda: {
        "name": "", "dept": "", "days": 0, "active_sec": 0, "idle_sec": 0, "prod_sec": 0, "late_count": 0
    })

    for r in records:
        e = emp_summary[r["employee_id"]]
        e["name"] = r["employee_name"]
        e["dept"] = r["department"]
        e["days"] += 1
        e["active_sec"] += int(r["active_hours"] * 3600)
        e["idle_sec"] += int(r["idle_hours"] * 3600)
        e["prod_sec"] += int(r["active_hours"] * 3600 * (r["productivity_pct"] / 100.0))
        if r["late_minutes"] > 0 or r["early_leave_minutes"] > 0:
            e["late_count"] += 1

    r2_idx = 4
    for emp_id, s in sorted(emp_summary.items(), key=lambda x: x[1]["name"] or ""):
        ws2.row_dimensions[r2_idx].height = 20
        avg_prod = round(100 * s["prod_sec"] / s["active_sec"], 1) if s["active_sec"] > 0 else 0.0
        row2_vals = [
            emp_id,
            _sanitize(s["name"]),
            _sanitize(s["dept"]),
            s["days"],
            round(s["active_sec"] / 3600, 2),
            round(s["idle_sec"] / 3600, 2),
            s["late_count"],
            f"{avg_prod}%",
        ]
        for col_idx, val in enumerate(row2_vals, 1):
            cell = ws2.cell(row=r2_idx, column=col_idx, value=val)
            cell.font = font_data
            cell.border = box_border
            if col_idx in (1, 4, 7):
                cell.alignment = align_center
            elif col_idx in (5, 6, 8):
                cell.alignment = align_right
            else:
                cell.alignment = align_left
        r2_idx += 1

    ws2.freeze_panes = "A4"
    if emp_summary:
        ws2.auto_filter.ref = f"A3:H{r2_idx - 1}"

    # Tự động điều chỉnh độ rộng cột (bỏ qua các dòng tiêu đề gộp để cột A không bị phình to)
    for ws, start_row in ((ws1, 4), (ws2, 3)):
        for col in ws.iter_cols(min_row=start_row):
            max_len = max(len(str(cell.value or "")) for cell in col)
            col_letter = get_column_letter(col[0].column)
            ws.column_dimensions[col_letter].width = max(max_len + 4, 12)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
