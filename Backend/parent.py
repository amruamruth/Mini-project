from flask import Blueprint, jsonify, g

from auth import login_required
from config import db
from models import (
    Attendance,
    Class,
    Notification,
    Parent,
    ParentStudent,
    Student,
)
from services import (
    LOW_ATTENDANCE_PREFIX,
    compute_attendance_stats_map,
    default_empty_stats,
)

parent_bp = Blueprint("parent", __name__)


def _get_current_parent():
    parent = Parent.query.filter_by(user_id=g.current_user.user_id).first()
    if not parent:
        return None, (
            jsonify({
                "status": "error",
                "message": "Parent profile not found for this account.",
            }),
            404,
        )
    return parent, None


def _get_linked_student_ids(parent_id):
    rows = (
        db.session.query(ParentStudent.student_id)
        .filter(ParentStudent.parent_id == parent_id)
        .all()
    )
    return [row[0] for row in rows]


# ==========================================
# 1. PARENT PROFILE & LINKED CHILDREN
# ==========================================

@parent_bp.route("/children", methods=["GET"])
@login_required(role="Parent")
def get_children():
    parent, err = _get_current_parent()
    if err:
        return err

    rows = (
        db.session.query(Student, Class)
        .join(ParentStudent, ParentStudent.student_id == Student.student_id)
        .join(Class, Student.class_id == Class.class_id)
        .filter(ParentStudent.parent_id == parent.parent_id)
        .order_by(Student.student_name)
        .all()
    )

    student_ids = [s.student_id for s, _ in rows]
    stats_map = compute_attendance_stats_map(student_ids)

    children = []
    for student, cls in rows:
        st = stats_map.get(student.student_id) or default_empty_stats()
        children.append({
            "student_id": student.student_id,
            "student_name": student.student_name,
            "roll_number": student.roll_number,
            "class_id": cls.class_id,
            "class_name": cls.class_name,
            "section": cls.section,
            "date_of_birth": (
                student.date_of_birth.isoformat()
                if student.date_of_birth else None
            ),
            **st,
            "low_attendance_warning": (
                LOW_ATTENDANCE_PREFIX if st["is_below_75"] else None
            ),
        })

    return jsonify({
        "status": "success",
        "parent": {
            "parent_name": parent.parent_name,
            "phone": parent.phone or "",
        },
        "children": children,
    }), 200


# ==========================================
# 2. CHILD ATTENDANCE HISTORY (STRICTLY LINKED)
# ==========================================

@parent_bp.route("/children/<int:student_id>/attendance", methods=["GET"])
@login_required(role="Parent")
def get_child_attendance(student_id):
    parent, err = _get_current_parent()
    if err:
        return err

    link = ParentStudent.query.filter_by(
        parent_id=parent.parent_id,
        student_id=student_id,
    ).first()
    if not link:
        return jsonify({
            "status": "error",
            "message": "Access denied. You can only view attendance for your linked child.",
        }), 403

    row = (
        db.session.query(Student, Class)
        .join(Class, Student.class_id == Class.class_id)
        .filter(Student.student_id == student_id)
        .first()
    )
    if not row:
        return jsonify({"status": "error", "message": "Student not found."}), 404

    student, cls = row
    st = compute_attendance_stats_map([student_id]).get(student_id) or default_empty_stats()

    history_rows = (
        Attendance.query.filter_by(student_id=student_id)
        .order_by(Attendance.attendance_date.desc())
        .all()
    )

    history = [
        {
            "attendance_id": att.attendance_id,
            "attendance_date": att.attendance_date.isoformat(),
            "status": att.status,
        }
        for att in history_rows
    ]

    return jsonify({
        "status": "success",
        "student": {
            "student_id": student.student_id,
            "student_name": student.student_name,
            "roll_number": student.roll_number,
            "class_name": cls.class_name,
            "section": cls.section,
            **st,
            "low_attendance_warning": (
                LOW_ATTENDANCE_PREFIX if st["is_below_75"] else None
            ),
        },
        "history": history,
    }), 200


# ==========================================
# 3. PARENT NOTIFICATIONS
# ==========================================

@parent_bp.route("/notifications", methods=["GET"])
@login_required(role="Parent")
def get_parent_notifications():
    parent, err = _get_current_parent()
    if err:
        return err

    linked_ids = _get_linked_student_ids(parent.parent_id)
    if not linked_ids:
        return jsonify({"status": "success", "notifications": []}), 200

    rows = (
        db.session.query(Notification, Student, Class)
        .join(Student, Notification.student_id == Student.student_id)
        .join(Class, Student.class_id == Class.class_id)
        .filter(
            Notification.recipient_user_id == g.current_user.user_id,
            Notification.student_id.in_(linked_ids),
        )
        .order_by(Notification.created_at.desc(), Notification.notification_id.desc())
        .all()
    )

    notifications = [
        {
            "notification_id": notif.notification_id,
            "student_id": student.student_id,
            "student_name": student.student_name,
            "roll_number": student.roll_number,
            "class_name": cls.class_name,
            "section": cls.section,
            "message": notif.message,
            "is_read": bool(notif.is_read),
            "created_at": notif.created_at.isoformat() if notif.created_at else None,
        }
        for notif, student, cls in rows
    ]

    return jsonify({
        "status": "success",
        "notifications": notifications,
    }), 200


@parent_bp.route("/notifications/<int:notification_id>/read", methods=["PATCH"])
@login_required(role="Parent")
def mark_notification_read(notification_id):
    notif = Notification.query.filter_by(
        notification_id=notification_id,
        recipient_user_id=g.current_user.user_id,
    ).first()
    if not notif:
        return jsonify({"status": "error", "message": "Notification not found."}), 404

    notif.is_read = True
    db.session.commit()
    return jsonify({"status": "success", "message": "Notification marked as read."}), 200


@parent_bp.route("/notifications/read-all", methods=["PATCH"])
@login_required(role="Parent")
def mark_all_notifications_read():
    Notification.query.filter_by(
        recipient_user_id=g.current_user.user_id,
        is_read=False,
    ).update({"is_read": True})
    db.session.commit()
    return jsonify({"status": "success", "message": "All notifications marked as read."}), 200
