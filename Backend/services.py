from datetime import date, datetime
from sqlalchemy import func, case

from config import db
from models import (
    Attendance,
    Notification,
    Parent,
    ParentStudent,
    Student,
    User,
)

LOW_ATTENDANCE_THRESHOLD = 75.0
LOW_ATTENDANCE_PREFIX = "Warning: Your child's attendance has fallen below 75%. Please contact the school."
VALID_ATTENDANCE_STATUSES = ("Present", "Absent", "Late")


def calculate_attendance_percentage(present_days, late_days, total_days):
    """Consistent attendance calculation across all modules.

    Formula: ((Present + Late) / Total recorded days) * 100
    Returns (percentage_float_or_0, has_attendance_bool).
    """
    if not total_days or total_days <= 0:
        return 0.0, False
    percentage = round(((present_days + late_days) / total_days) * 100.0, 2)
    return percentage, True


def compute_attendance_stats_map(student_ids=None, start_date=None, end_date=None):
    """Return {student_id: stats_dict} using a single SQL aggregation query."""
    if student_ids is not None and len(student_ids) == 0:
        return {}

    query = db.session.query(
        Attendance.student_id,
        func.count(Attendance.attendance_id).label("total_days"),
        func.coalesce(
            func.sum(case((Attendance.status == "Present", 1), else_=0)), 0
        ).label("present_days"),
        func.coalesce(
            func.sum(case((Attendance.status == "Absent", 1), else_=0)), 0
        ).label("absent_days"),
        func.coalesce(
            func.sum(case((Attendance.status == "Late", 1), else_=0)), 0
        ).label("late_days"),
    )

    if student_ids is not None:
        query = query.filter(Attendance.student_id.in_(list(student_ids)))
    if start_date is not None:
        query = query.filter(Attendance.attendance_date >= start_date)
    if end_date is not None:
        query = query.filter(Attendance.attendance_date <= end_date)

    rows = query.group_by(Attendance.student_id).all()

    stats_map = {}
    for row in rows:
        total = int(row.total_days or 0)
        present = int(row.present_days or 0)
        absent = int(row.absent_days or 0)
        late = int(row.late_days or 0)
        pct, has_att = calculate_attendance_percentage(present, late, total)
        stats_map[row.student_id] = {
            "total_days": total,
            "present_days": present,
            "absent_days": absent,
            "late_days": late,
            "attendance_percentage": pct,
            "has_attendance": has_att,
            "is_below_75": has_att and pct < LOW_ATTENDANCE_THRESHOLD,
        }

    return stats_map


def default_empty_stats():
    return {
        "total_days": 0,
        "present_days": 0,
        "absent_days": 0,
        "late_days": 0,
        "attendance_percentage": 0.0,
        "has_attendance": False,
        "is_below_75": False,
    }


def get_student_attendance_stats(student_id):
    stats = compute_attendance_stats_map([student_id]).get(student_id)
    return stats if stats else default_empty_stats()


def check_and_notify_low_attendance(student_ids):
    """Check overall attendance for each student and create parent alerts if < 75%.

    Avoids duplicate notifications by checking if an unread low-attendance
    warning (or a low-attendance warning already created today) exists for the
    same (recipient_user_id, student_id).
    """
    unique_ids = list({int(sid) for sid in student_ids if sid is not None})
    if not unique_ids:
        return 0

    stats_map = compute_attendance_stats_map(unique_ids)
    below_ids = [
        sid for sid, st in stats_map.items()
        if st["is_below_75"]
    ]
    if not below_ids:
        return 0

    students = {
        s.student_id: s
        for s in Student.query.filter(Student.student_id.in_(below_ids)).all()
    }

    parent_links = (
        db.session.query(ParentStudent.student_id, Parent.user_id)
        .join(Parent, ParentStudent.parent_id == Parent.parent_id)
        .join(User, Parent.user_id == User.user_id)
        .filter(
            ParentStudent.student_id.in_(below_ids),
            User.is_active == True,  # noqa: E712
            User.role == "Parent",
        )
        .all()
    )

    today_start = datetime.combine(date.today(), datetime.min.time())
    created_count = 0

    for student_id, parent_user_id in parent_links:
        student = students.get(student_id)
        if not student:
            continue

        # Prevent duplicate notifications for the same low-attendance alert
        existing = (
            Notification.query.filter(
                Notification.recipient_user_id == parent_user_id,
                Notification.student_id == student_id,
                Notification.message.like(f"{LOW_ATTENDANCE_PREFIX}%"),
                db.or_(
                    Notification.is_read == False,  # noqa: E712
                    Notification.created_at >= today_start,
                ),
            )
            .first()
        )
        if existing:
            continue

        st = stats_map[student_id]
        msg = (
            f"{LOW_ATTENDANCE_PREFIX} "
            f"(Student: {student.student_name}, Roll: {student.roll_number}, "
            f"Attendance: {st['attendance_percentage']}%)"
        )[:500]

        db.session.add(
            Notification(
                recipient_user_id=parent_user_id,
                student_id=student_id,
                message=msg,
                is_read=False,
            )
        )
        created_count += 1

    return created_count


def create_notification(recipient_user_id, student_id, message):
    """Safely insert a notification fitting the varchar(500) column."""
    clean_msg = (message or "").strip()[:500]
    if not clean_msg:
        return None
    notif = Notification(
        recipient_user_id=recipient_user_id,
        student_id=student_id,
        message=clean_msg,
        is_read=False,
    )
    db.session.add(notif)
    return notif


def parse_iso_date(value):
    if not value or not isinstance(value, str):
        return None
    return date.fromisoformat(value.strip())


def parse_month_range(month_str):
    """Parse 'YYYY-MM' into (first_day, last_day) date objects."""
    if not month_str or not isinstance(month_str, str):
        return None, None
    parts = month_str.strip().split("-")
    if len(parts) != 2:
        raise ValueError("Invalid month format. Expected YYYY-MM.")
    year = int(parts[0])
    month = int(parts[1])
    if month < 1 or month > 12:
        raise ValueError("Invalid month value.")
    first_day = date(year, month, 1)
    if month == 12:
        next_month = date(year + 1, 1, 1)
    else:
        next_month = date(year, month + 1, 1)
    from datetime import timedelta
    last_day = next_month - timedelta(days=1)
    return first_day, last_day


def validate_clean_str(value, max_len=100):
    if not isinstance(value, str):
        return ""
    cleaned = value.strip()
    if len(cleaned) > max_len:
        raise ValueError(f"Input exceeds maximum length of {max_len} characters.")
    return cleaned
