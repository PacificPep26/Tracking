"""Dịch vụ đánh giá và gửi cảnh báo vi phạm hành vi (Telegram Bot & Email SMTP)."""
import email.message
import html
import logging
import smtplib
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Sequence

import httpx
from sqlalchemy.orm import Session

from . import settings_store
from .models import ActivityEvent, AlertEvent, AlertRule, Employee, utcnow

# Đặt mức log httpx là WARNING để không in URL chứa Telegram Bot Token ra log
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("workmonitor.alerts")

_executor = ThreadPoolExecutor(max_workers=3, thread_name_prefix="alerts_worker")

SEVERITY_LABELS = {
    "low": "🟡 Thấp",
    "medium": "🟠 Trung bình",
    "high": "🔴 Nghiêm trọng",
}


def send_telegram_sync(bot_token: str, chat_id: str, text: str) -> bool:
    """Gửi tin nhắn Telegram qua HTTP Bot API."""
    if not bot_token or not chat_id:
        return False
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    try:
        r = httpx.post(url, json={"chat_id": chat_id, "text": text, "parse_mode": "HTML"}, timeout=10.0)
        if r.status_code == 200:
            log.info("Đã gửi cảnh báo qua Telegram thành công")
            return True
        log.warning("Lỗi gửi Telegram: %d %s", r.status_code, r.text)
    except Exception as e:
        log.warning("Không thể kết nối Telegram: %s", e)
    return False


def send_email_sync(host: str, port: int, user: str, password: str,
                    from_addr: str, to_addr: str, subject: str, content: str) -> bool:
    """Gửi email cảnh báo qua SMTP."""
    if not host or not to_addr:
        return False
    msg = email.message.EmailMessage()
    msg["Subject"] = subject
    msg["From"] = from_addr or user or "workmonitor@company.local"
    msg["To"] = to_addr
    msg.set_content(content, charset="utf-8")

    try:
        if port == 465:
            server = smtplib.SMTP_SSL(host, port, timeout=10)
        else:
            server = smtplib.SMTP(host, port, timeout=10)
            # Thử bật TLS nếu server hỗ trợ
            try:
                server.starttls()
            except Exception:
                pass
        if user and password:
            server.login(user, password)
        server.send_message(msg)
        server.quit()
        log.info("Đã gửi email cảnh báo tới %s", to_addr)
        return True
    except Exception as e:
        log.warning("Không thể gửi email qua SMTP: %s", e)
        return False


def _format_telegram_msg(emp_name: str, host: str, rule_name: str, severity: str,
                           target: str, detail: str, time_str: str) -> str:
    sev_badge = SEVERITY_LABELS.get(severity, severity)
    return (
        f"🚨 <b>CẢNH BÁO VI PHẠM HOẠT ĐỘNG</b>\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"👤 <b>Nhân viên:</b> {html.escape(emp_name)} (<code>{html.escape(host)}</code>)\n"
        f"⚠️ <b>Mức độ:</b> {sev_badge}\n"
        f"📋 <b>Quy tắc:</b> {html.escape(rule_name)}\n"
        f"🎯 <b>Mục tiêu:</b> <code>{html.escape(target)}</code>\n"
        f"📄 <b>Chi tiết:</b> {html.escape(detail[:200])}\n"
        f"⏰ <b>Thời gian:</b> {html.escape(time_str)}"
    )


def _format_email_msg(emp_name: str, host: str, rule_name: str, severity: str,
                        target: str, detail: str, time_str: str) -> str:
    sev_badge = SEVERITY_LABELS.get(severity, severity)
    return (
        f"Hệ thống WorkMonitor phát hiện vi phạm quy tắc:\n\n"
        f"- Nhân viên: {emp_name} ({host})\n"
        f"- Mức độ: {sev_badge}\n"
        f"- Quy tắc: {rule_name}\n"
        f"- Mục tiêu vi phạm: {target}\n"
        f"- Chi tiết tiêu đề: {detail}\n"
        f"- Thời gian: {time_str}\n\n"
        f"Vui lòng truy cập trang quản trị để xem chi tiết."
    )


def _send_single_alert(settings: dict, item: dict):
    """Hàm chạy trong threadpool để gửi thông báo cho 1 bản ghi cảnh báo sau khi đã commit."""
    from .db import SessionLocal

    try:
        sent_tg, sent_mail = False, False
        emp_name = item["emp_name"]
        host = item["host"]
        rule_name = item["rule_name"]
        severity = item["severity"]
        target = item["target"]
        detail = item["detail"]
        time_str = item["time_str"]

        if settings.get("telegram_enabled") and item.get("rule_notify_tg"):
            tg_text = _format_telegram_msg(emp_name, host, rule_name, severity, target, detail, time_str)
            sent_tg = send_telegram_sync(settings.get("telegram_bot_token", ""),
                                         settings.get("telegram_chat_id", ""), tg_text)

        if settings.get("email_enabled") and item.get("rule_notify_email"):
            subj = f"[WorkMonitor] Cảnh báo vi phạm: {emp_name} - {rule_name}"
            email_body = _format_email_msg(emp_name, host, rule_name, severity, target, detail, time_str)
            sent_mail = send_email_sync(
                settings.get("smtp_host", ""), int(settings.get("smtp_port", 587)),
                settings.get("smtp_user", ""), settings.get("smtp_password", ""),
                settings.get("email_from", ""), settings.get("email_to", ""),
                subj, email_body
            )

        if sent_tg or sent_mail:
            with SessionLocal() as db:
                evt = db.get(AlertEvent, item["alert_id"])
                if evt:
                    if sent_tg:
                        evt.sent_telegram = True
                    if sent_mail:
                        evt.sent_email = True
                    db.commit()
    except Exception as e:
        log.exception("Lỗi khi xử lý gửi cảnh báo (alert_id=%s): %s", item.get("alert_id"), e)


def dispatch_alerts_async(settings: dict, pending_items: list[dict]):
    """Gửi các cảnh báo bất đồng bộ qua threadpool sau khi transaction chính đã commit."""
    for item in pending_items:
        _executor.submit(_send_single_alert, settings, item)


def check_and_create_alerts(db: Session, employee: Employee, events: Sequence[ActivityEvent]) -> list[dict]:
    """Đánh giá các sự kiện mới và tạo AlertEvent trong session hiện tại.

    Trả về danh sách payload cảnh báo để dispatch sau khi commit thành công.
    """
    settings = settings_store.get_all(db)
    if not settings.get("alerts_enabled", True):
        return []

    rules: list[AlertRule] = db.query(AlertRule).filter(AlertRule.enabled == True).all()  # noqa: E712
    if not rules:
        return []

    # Tách trước patterns cho từng rule một lần
    rules_with_patterns = [
        (r, [p.strip().lower() for p in r.pattern.split(",") if p.strip()])
        for r in rules
    ]

    cooldown_min = int(settings.get("alert_cooldown_min", 15))
    now = utcnow()
    cooldown_cutoff = now - timedelta(minutes=cooldown_min)

    pending_dispatches: list[dict] = []

    for ev in events:
        for r, patterns in rules_with_patterns:
            matched = False
            target = ""
            detail = ev.title or ""

            if r.rule_type == "domain" and ev.domain:
                dom = ev.domain.lower()
                for pat in patterns:
                    if pat and (dom == pat or dom.endswith("." + pat)):
                        matched = True
                        target = ev.domain
                        break

            elif r.rule_type == "app" and ev.app:
                app_lower = ev.app.lower()
                for pat in patterns:
                    if pat and pat in app_lower:
                        matched = True
                        target = ev.app
                        break

            elif r.rule_type == "idle" and ev.idle:
                try:
                    threshold_sec = int(patterns[0]) * 60 if patterns else 1800
                except (ValueError, IndexError):
                    threshold_sec = 1800

                # Tính tổng thời gian rảnh liên tiếp nối liền
                total_idle_sec = ev.duration
                if total_idle_sec < threshold_sec:
                    prev_idles = (
                        db.query(ActivityEvent)
                        .filter(
                            ActivityEvent.employee_id == employee.id,
                            ActivityEvent.idle == True,  # noqa: E712
                            ActivityEvent.end <= ev.start,
                            ActivityEvent.start >= ev.start - timedelta(hours=12),
                        )
                        .order_by(ActivityEvent.end.desc())
                        .limit(100)
                        .all()
                    )
                    curr_anchor = ev.start
                    for pie in prev_idles:
                        if abs((curr_anchor - pie.end).total_seconds()) <= 3:
                            total_idle_sec += pie.duration
                            curr_anchor = pie.start
                            if total_idle_sec >= threshold_sec:
                                break
                        else:
                            break

                if total_idle_sec >= threshold_sec:
                    matched = True
                    target = f"Không hoạt động {total_idle_sec // 60} phút"
                    detail = f"Thời gian rảnh liên tục vượt ngưỡng {threshold_sec // 60} phút"

            if not matched:
                continue

            # Kiểm tra chống spam (cooldown) bằng DB: bền vững, không mất khi restart
            # Đối với idle, kiểm tra theo rule_id; đối với app/domain kiểm tra theo rule_id + target
            q_cooldown = db.query(AlertEvent.id).filter(
                AlertEvent.employee_id == employee.id,
                AlertEvent.rule_id == r.id,
                AlertEvent.occurred_at >= cooldown_cutoff,
            )
            if r.rule_type != "idle":
                q_cooldown = q_cooldown.filter(AlertEvent.target == target[:256])

            if q_cooldown.first():
                continue

            # Thời gian hiển thị quy đổi sang giờ Việt Nam (GMT+7)
            tz_vn = timezone(timedelta(hours=7))
            event_time = ev.start or now
            time_local = event_time.replace(tzinfo=timezone.utc).astimezone(tz_vn)
            time_display = time_local.strftime("%H:%M:%S %d/%m/%Y")

            # Tạo bản ghi cảnh báo
            alert = AlertEvent(
                employee_id=employee.id,
                rule_id=r.id,
                rule_name=r.name,
                severity=r.severity,
                alert_type=r.rule_type,
                target=target[:256],
                detail=detail[:2000],
                occurred_at=event_time,
                sent_telegram=False,
                sent_email=False,
                is_read=False,
            )
            db.add(alert)
            db.flush()  # lấy alert.id

            pending_dispatches.append({
                "alert_id": alert.id,
                "emp_name": employee.display_name or employee.os_user,
                "host": employee.hostname,
                "rule_name": r.name,
                "severity": r.severity,
                "target": target,
                "detail": detail,
                "time_str": time_display,
                "rule_notify_tg": r.notify_telegram,
                "rule_notify_email": r.notify_email,
            })

    return pending_dispatches
