from datetime import datetime, timedelta

from app.reports import strip_add, strip_result

D0 = datetime(2026, 11, 26)


def new_strip(n=4):
    return [{} for _ in range(n)]


def test_split_across_buckets():
    st = new_strip()  # 4 ô x 6 giờ
    strip_add(st, D0, D0 + timedelta(days=1), D0 + timedelta(hours=5), D0 + timedelta(hours=13), "productive")
    assert [b.get("productive", 0) / 3600 for b in st] == [1, 6, 1, 0]


def test_dominant_category_and_empty():
    st = new_strip()
    end = D0 + timedelta(days=1)
    strip_add(st, D0, end, D0, D0 + timedelta(hours=1), "idle")
    strip_add(st, D0, end, D0 + timedelta(hours=1), D0 + timedelta(hours=4), "neutral")
    assert strip_result(st) == ["neutral", None, None, None]


def test_total_seconds_preserved_with_uneven_range():
    st = new_strip(96)
    start, end = D0, D0 + timedelta(hours=13, minutes=7, seconds=3)  # "hôm nay" kết thúc ở thời điểm hiện tại
    strip_add(st, start, end, start, end, "productive")
    assert abs(sum(b["productive"] for b in st) - (end - start).total_seconds()) < 1e-6
    assert all(b for b in st)
