"""Phân loại hoạt động và tính báo cáo năng suất."""
from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from .models import ActivityEvent, CategoryRule, Employee, utcnow

CATS = ("productive", "unproductive", "neutral", "idle")


class Classifier:
    def __init__(self, rules: list[CategoryRule]):
        self.domain_rules = [(r.pattern.lower().strip(), r.category) for r in rules if r.match_type == "domain"]
        self.app_rules = [(r.pattern.lower().strip(), r.category) for r in rules if r.match_type == "app"]
        self._cache: dict[tuple[str, str], str] = {}

    def classify(self, app: str, domain: str) -> str:
        key = (app.lower(), domain.lower())
        if key in self._cache:
            return self._cache[key]
        cat = "neutral"
        d = key[1]
        matched = False
        if d:
            for pat, c in self.domain_rules:
                if d == pat or d.endswith("." + pat):
                    cat, matched = c, True
                    break
        if not matched and key[0]:
            for pat, c in self.app_rules:
                if key[0] == pat or pat in key[0]:
                    cat = c
                    break
        self._cache[key] = cat
        return cat


def load_classifier(db: Session) -> Classifier:
    return Classifier(db.query(CategoryRule).all())


def _events(db: Session, start: datetime, end: datetime, employee_id: int | None = None):
    q = db.query(ActivityEvent).filter(ActivityEvent.end > start, ActivityEvent.start < end)
    if employee_id is not None:
        q = q.filter(ActivityEvent.employee_id == employee_id)
    return q.order_by(ActivityEvent.start).all()


def _clip(ev: ActivityEvent, start: datetime, end: datetime) -> tuple[datetime, datetime, int]:
    s = max(ev.start, start)
    e = min(ev.end, end)
    return s, e, max(0, int((e - s).total_seconds()))


def _empty_totals() -> dict:
    return {c: 0 for c in CATS}


def _finish(t: dict) -> dict:
    active = t["productive"] + t["unproductive"] + t["neutral"]
    t["active"] = active
    t["total"] = active + t["idle"]
    t["productivity_pct"] = round(100 * t["productive"] / active, 1) if active else 0.0
    return t


def is_online(emp: Employee) -> bool:
    return bool(emp.last_seen and utcnow() - emp.last_seen < timedelta(minutes=3))


def employee_dict(emp: Employee) -> dict:
    return {
        "id": emp.id, "hostname": emp.hostname, "os_user": emp.os_user,
        "display_name": emp.display_name, "department": emp.department,
        "enabled": emp.enabled, "agent_version": emp.agent_version,
        "created_at": emp.created_at, "last_seen": emp.last_seen,
        "online": is_online(emp), "current_app": emp.current_app,
        "current_idle": emp.current_idle,
    }


STRIP_BUCKETS = 96  # 1 ngày -> mỗi ô 15 phút


def strip_add(strip: list[dict], start: datetime, end: datetime, s: datetime, e: datetime, cat: str):
    """Cộng số giây của đoạn [s, e) vào các ô của dải thời gian chia đều [start, end)."""
    last = len(strip) - 1
    size = (end - start) / len(strip)
    cur = s
    while cur < e:
        i = min(int((cur - start) / size), last)
        while i < last and start + size * (i + 1) <= cur:  # sai số làm tròn đúng ở ranh giới ô
            i += 1
        nxt = e if i == last else min(e, start + size * (i + 1))
        strip[i][cat] = strip[i].get(cat, 0) + (nxt - cur).total_seconds()
        cur = nxt


def strip_result(strip: list[dict]) -> list[str | None]:
    """Mỗi ô -> loại chiếm nhiều thời gian nhất (None = không có dữ liệu)."""
    return [max(b, key=b.get) if b else None for b in strip]


def summary(db: Session, start: datetime, end: datetime) -> dict:
    clf = load_classifier(db)
    per_emp: dict[int, dict] = defaultdict(_empty_totals)
    strips: dict[int, list[dict]] = defaultdict(lambda: [{} for _ in range(STRIP_BUCKETS)])
    first_last: dict[int, list] = {}
    app_totals: dict[str, int] = defaultdict(int)

    for ev in _events(db, start, end):
        s, e, dur = _clip(ev, start, end)
        if not dur:
            continue
        cat = "idle" if ev.idle else clf.classify(ev.app, ev.domain)
        per_emp[ev.employee_id][cat] += dur
        strip_add(strips[ev.employee_id], start, end, s, e, cat)
        fl = first_last.setdefault(ev.employee_id, [s, e])
        fl[0], fl[1] = min(fl[0], s), max(fl[1], e)
        if not ev.idle:
            app_totals[ev.domain or ev.app] += dur

    employees = []
    team = _empty_totals()
    for emp in db.query(Employee).order_by(Employee.display_name).all():
        t = per_emp.get(emp.id, _empty_totals())
        for c in CATS:
            team[c] += t[c]
        fl = first_last.get(emp.id)
        employees.append({
            **employee_dict(emp),
            "totals": _finish(dict(t)),
            "strip": strip_result(strips[emp.id]) if emp.id in strips else [],
            "first_activity": fl[0] if fl else None,
            "last_activity": fl[1] if fl else None,
        })

    top = sorted(app_totals.items(), key=lambda x: -x[1])[:10]
    return {
        "range": {"start": start, "end": end},
        "team": _finish(team),
        "employees": employees,
        "top_activities": [
            {"name": n, "seconds": s, "category": clf.classify(n, n)} for n, s in top
        ],
    }


def employee_report(db: Session, emp: Employee, start: datetime, end: datetime, tz_offset_min: int = 0) -> dict:
    clf = load_classifier(db)
    totals = _empty_totals()
    hourly = [_empty_totals() for _ in range(24)]
    apps: dict[str, dict] = {}
    domains: dict[str, dict] = {}
    timeline = []
    tz = timedelta(minutes=tz_offset_min)

    for ev in _events(db, start, end, emp.id):
        s, e, dur = _clip(ev, start, end)
        if not dur:
            continue
        cat = "idle" if ev.idle else clf.classify(ev.app, ev.domain)
        totals[cat] += dur

        # chia thời lượng vào từng giờ (giờ địa phương)
        cur = s
        while cur < e:
            nxt = min(e, (cur + tz).replace(minute=0, second=0, microsecond=0) - tz + timedelta(hours=1))
            hourly[(cur + tz).hour][cat] += int((nxt - cur).total_seconds())
            cur = nxt

        if not ev.idle:
            a = apps.setdefault(ev.app or "(không rõ)", {"name": ev.app or "(không rõ)", "seconds": 0,
                                                        "category": clf.classify(ev.app, "")})
            a["seconds"] += dur
            if ev.domain:
                d = domains.setdefault(ev.domain, {"name": ev.domain, "seconds": 0,
                                                   "category": clf.classify("", ev.domain)})
                d["seconds"] += dur

        timeline.append({"start": s, "end": e, "duration": dur, "app": ev.app,
                         "title": ev.title, "domain": ev.domain, "category": cat})

    return {
        "employee": employee_dict(emp),
        "range": {"start": start, "end": end},
        "totals": _finish(totals),
        "hourly": [{"hour": h, **v} for h, v in enumerate(hourly)],
        "top_apps": sorted(apps.values(), key=lambda x: -x["seconds"])[:15],
        "top_domains": sorted(domains.values(), key=lambda x: -x["seconds"])[:15],
        "timeline": _merge_timeline(timeline)[-500:],
    }


def _merge_timeline(items: list[dict]) -> list[dict]:
    """Gộp các đoạn liền kề cùng app/domain/category để timeline gọn hơn."""
    out: list[dict] = []
    for it in items:
        if out:
            last = out[-1]
            gap = (it["start"] - last["end"]).total_seconds()
            if (gap <= 5 and last["app"] == it["app"] and last["domain"] == it["domain"]
                    and last["category"] == it["category"]):
                last["end"] = it["end"]
                last["duration"] += it["duration"]
                last["title"] = it["title"] or last["title"]
                continue
        out.append(dict(it))
    return out
