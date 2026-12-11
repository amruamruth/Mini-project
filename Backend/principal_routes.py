from datetime import date

from flask import Blueprint, request, jsonify, g
from sqlalchemy import func
from werkzeug.security import generate_password_hash

from auth import login_required
from config import db
from models import (
    Attendance,
    Class,
    Notification,
    Parent,
    ParentStudent,
    Student,
    Teacher,
    TeacherClass,
    User,
)
from services import (
    calculate_attendance_percentage,
    compute_attendance_stats_map,
    default_empty_stats,
    parse_iso_date,
    parse_month_range,
    validate_clean_str,
)

principal_bp = Blueprint("principal", __name__)


# ==========================================
# 1. OVERVIEW METRICS
# ==========================================

@principal_bp.route("/overview", methods=["GET"])
@login_required(role="Principal")
def get_overview():
    total_students = Student.query.count()
    total_teachers = Teacher.query.count()
    active_teachers = (
        Teacher.query.join(User, Teacher.user_id == User.user_id)
        .filter(User.is_active == True)  # noqa: E712
        .count()
    )
    total_classes = Class.query.count()
    total_parents = Parent.query.count()

    today = date.today()
    today_rows = (
        db.session.query(Attendance.status, func.count(Attendance.attendance_id))
        .filter(Attendance.attendance_date == today)
        .group_by(Attendance.status)
        .all()
    )
    today_counts = {"Present": 0, "Absent": 0, "Late": 0}
    for status, cnt in today_rows:
        today_counts[status] = int(cnt or 0)
    today_total = sum(today_counts.values())

    all_stats = compute_attendance_stats_map()
    total_present = sum(s["present_days"] for s in all_stats.values())
    total_late = sum(s["late_days"] for s in all_stats.values())
    total_absent = sum(s["absent_days"] for s in all_stats.values())
    total_records = sum(s["total_days"] for s in all_stats.values())
    overall_pct, overall_has_att = calculate_attendance_percentage(
        total_present, total_late, total_records
    )

    irregular_count = sum(1 for s in all_stats.values() if s["is_below_75"])

    unread_notifications = Notification.query.filter_by(
        recipient_user_id=g.current_user.user_id,
        is_read=False,
    ).count()

    return jsonify({
        "status": "success",
        "overview": {
            "total_students": total_students,
            "total_teachers": total_teachers,
            "active_teachers": active_teachers,
            "total_classes": total_classes,
            "total_parents": total_parents,
            "today_date": today.isoformat(),
            "today_present": today_counts["Present"],
            "today_absent": today_counts["Absent"],
            "today_late": today_counts["Late"],
            "today_total": today_total,
            "overall_present": total_present,
            "overall_absent": total_absent,
            "overall_late": total_late,
            "overall_records": total_records,
            "overall_attendance_percentage": overall_pct,
            "overall_has_attendance": overall_has_att,
            "irregular_students_count": irregular_count,
            "unread_notifications_count": unread_notifications,
        },
    }), 200


# ==========================================
# 2. STUDENT UPDATE
# ==========================================

@principal_bp.route("/update-student/<int:student_id>", methods=["PUT"])
@login_required(role="Principal")
def update_student(student_id):
    student = db.session.get(Student, student_id)
    if not student:
        return jsonify({
            "status": "error",
            "message": "Student not found.",
        }), 404

    data = request.get_json(silent=True) or {}

    try:
        student_name = validate_clean_str(data.get("student_name", ""), 100)
        roll_number = validate_clean_str(data.get("roll_number", ""), 30)
        class_id_raw = data.get("class_id")
        dob_raw = data.get("date_of_birth")

        if not student_name or not roll_number or not class_id_raw:
            return jsonify({
                "status": "error",
                "message": "Student name, roll number and class are required.",
            }), 400

        duplicate = Student.query.filter(
            Student.roll_number == roll_number,
            Student.student_id != student_id,
        ).first()
        if duplicate:
            return jsonify({
                "status": "error",
                "message": "This roll number is already assigned to another student.",
            }), 409

        class_id = int(class_id_raw)
        selected_class = db.session.get(Class, class_id)
        if not selected_class:
            return jsonify({
                "status": "error",
                "message": "Selected class does not exist.",
            }), 404

        date_of_birth = parse_iso_date(dob_raw) if dob_raw else None

        student.student_name = student_name
        student.roll_number = roll_number
        student.class_id = class_id
        student.date_of_birth = date_of_birth

        db.session.commit()
        return jsonify({
            "status": "success",
            "message": "Student updated successfully!",
        }), 200

    except (ValueError, TypeError) as exc:
        db.session.rollback()
        return jsonify({
            "status": "error",
            "message": str(exc) or "Invalid student input.",
        }), 400
    except Exception:
        db.session.rollback()
        return jsonify({
            "status": "error",
            "message": "Unable to update student.",
        }), 500


# ==========================================
# 3. CLASS MANAGEMENT
# ==========================================

@principal_bp.route("/add-class", methods=["POST"])
@login_required(role="Principal")
def add_class():
    data = request.get_json(silent=True) or {}

    try:
        class_name = validate_clean_str(data.get("class_name", ""), 30)
        section = validate_clean_str(data.get("section", ""), 10).upper()

        if not class_name or not section:
            return jsonify({
                "status": "error",
                "message": "Class name and section are required.",
            }), 400

        existing = Class.query.filter_by(
            class_name=class_name,
            section=section,
        ).first()
        if existing:
            return jsonify({
                "status": "error",
                "message": f"{class_name} - Section {section} already exists.",
            }), 409

        new_class = Class(class_name=class_name, section=section)
        db.session.add(new_class)
        db.session.commit()

        return jsonify({
            "status": "success",
            "message": "Class added successfully!",
            "class": {
                "class_id": new_class.class_id,
                "class_name": new_class.class_name,
                "section": new_class.section,
            },
        }), 201

    except ValueError as exc:
        db.session.rollback()
        return jsonify({"status": "error", "message": str(exc)}), 400
    except Exception:
        db.session.rollback()
        return jsonify({
            "status": "error",
            "message": "Unable to add class.",
        }), 500


@principal_bp.route("/delete-class/<int:class_id>", methods=["DELETE"])
@login_required(role="Principal")
def delete_class(class_id):
    target_class = db.session.get(Class, class_id)
    if not target_class:
        return jsonify({
            "status": "error",
            "message": "Class not found.",
        }), 404

    if Student.query.filter_by(class_id=class_id).first():
        return jsonify({
            "status": "error",
            "message": "Cannot delete class because students are enrolled in it.",
        }), 409

    if TeacherClass.query.filter_by(class_id=class_id).first():
        return jsonify({
            "status": "error",
            "message": "Cannot delete class while teachers are assigned to it. Unassign teachers first.",
        }), 409

    try:
        db.session.delete(target_class)
        db.session.commit()
        return jsonify({
            "status": "success",
            "message": "Class deleted successfully!",
        }), 200
    except Exception:
        db.session.rollback()
        return jsonify({
            "status": "error",
            "message": "Unable to delete class.",
        }), 500


# ==========================================
# 4. TEACHER MANAGEMENT
# ==========================================

@principal_bp.route("/teachers", methods=["GET"])
@login_required(role="Principal")
def get_teachers():
    rows = (
        db.session.query(Teacher, User)
        .join(User, Teacher.user_id == User.user_id)
        .order_by(Teacher.teacher_name)
        .all()
    )

    assignment_rows = (
        db.session.query(TeacherClass.teacher_id, Class)
        .join(Class, TeacherClass.class_id == Class.class_id)
        .order_by(Class.class_name, Class.section)
        .all()
    )
    assignments_by_teacher = {}
    for tid, cls in assignment_rows:
        assignments_by_teacher.setdefault(tid, []).append({
            "class_id": cls.class_id,
            "class_name": cls.class_name,
            "section": cls.section,
        })

    teachers_data = []
    for teacher, user in rows:
        teachers_data.append({
            "teacher_id": teacher.teacher_id,
            "user_id": user.user_id,
            "username": user.username,
            "teacher_name": teacher.teacher_name,
            "subject": teacher.subject or "",
            "phone": teacher.phone or "",
            "is_active": bool(user.is_active),
            "assigned_classes": assignments_by_teacher.get(teacher.teacher_id, []),
        })

    return jsonify({
        "status": "success",
        "teachers": teachers_data,
    }), 200


@principal_bp.route("/add-teacher", methods=["POST"])
@login_required(role="Principal")
def add_teacher():
    data = request.get_json(silent=True) or {}

    try:
        teacher_name = validate_clean_str(data.get("teacher_name", ""), 100)
        username = validate_clean_str(data.get("username", ""), 50)
        password = data.get("password", "")
        subject = validate_clean_str(data.get("subject", "") or "", 100)
        phone = validate_clean_str(data.get("phone", "") or "", 15)

        if not teacher_name or not username or not password:
            return jsonify({
                "status": "error",
                "message": "Teacher name, username and password are required.",
            }), 400

        if not isinstance(password, str) or len(password) < 6:
            return jsonify({
                "status": "error",
                "message": "Password must be at least 6 characters long.",
            }), 400

        if User.query.filter_by(username=username).first():
            return jsonify({
                "status": "error",
                "message": "Username already exists. Please choose another username.",
            }), 409

        user = User(
            username=username,
            password_hash=generate_password_hash(password),
            role="Teacher",
            is_active=True,
        )
        db.session.add(user)
        db.session.flush()

        teacher = Teacher(
            user_id=user.user_id,
            teacher_name=teacher_name,
            subject=subject or None,
            phone=phone or None,
        )
        db.session.add(teacher)
        db.session.commit()

        return jsonify({
            "status": "success",
            "message": "Teacher account created successfully!",
            "teacher": {
                "teacher_id": teacher.teacher_id,
                "user_id": user.user_id,
                "username": user.username,
                "teacher_name": teacher.teacher_name,
                "subject": teacher.subject or "",
                "phone": teacher.phone or "",
                "is_active": True,
            },
        }), 201

    except ValueError as exc:
        db.session.rollback()
        return jsonify({"status": "error", "message": str(exc)}), 400
    except Exception:
        db.session.rollback()
        return jsonify({
            "status": "error",
            "message": "Unable to add teacher.",
        }), 500


@principal_bp.route("/update-teacher/<int:teacher_id>", methods=["PUT"])
@login_required(role="Principal")
def update_teacher(teacher_id):
    teacher = db.session.get(Teacher, teacher_id)
    if not teacher:
        return jsonify({
            "status": "error",
            "message": "Teacher not found.",
        }), 404

    user = db.session.get(User, teacher.user_id)
    if not user:
        return jsonify({
            "status": "error",
            "message": "Associated user account not found.",
        }), 404

    data = request.get_json(silent=True) or {}

    try:
        teacher_name = validate_clean_str(data.get("teacher_name", ""), 100)
        subject = validate_clean_str(data.get("subject", "") or "", 100)
        phone = validate_clean_str(data.get("phone", "") or "", 15)

        if not teacher_name:
            return jsonify({
                "status": "error",
                "message": "Teacher name is required.",
            }), 400

        if "password" in data and data.get("password"):
            new_password = data.get("password")
            if not isinstance(new_password, str) or len(new_password) < 6:
                return jsonify({
                    "status": "error",
                    "message": "New password must be at least 6 characters.",
                }), 400
            user.password_hash = generate_password_hash(new_password)

        if "is_active" in data and isinstance(data.get("is_active"), bool):
            user.is_active = data["is_active"]

        teacher.teacher_name = teacher_name
        teacher.subject = subject or None
        teacher.phone = phone or None

        db.session.commit()
        return jsonify({
            "status": "success",
            "message": "Teacher updated successfully!",
        }), 200

    except ValueError as exc:
        db.session.rollback()
        return jsonify({"status": "error", "message": str(exc)}), 400
    except Exception:
        db.session.rollback()
        return jsonify({
            "status": "error",
            "message": "Unable to update teacher.",
        }), 500


@principal_bp.route("/teachers/<int:teacher_id>/status", methods=["PATCH"])
@login_required(role="Principal")
def toggle_teacher_status(teacher_id):
    teacher = db.session.get(Teacher, teacher_id)
    if not teacher:
        return jsonify({"status": "error", "message": "Teacher not found."}), 404

    user = db.session.get(User, teacher.user_id)
    if not user:
        return jsonify({"status": "error", "message": "User account not found."}), 404

    data = request.get_json(silent=True) or {}
    if "is_active" in data and isinstance(data["is_active"], bool):
        user.is_active = data["is_active"]
    else:
        user.is_active = not bool(user.is_active)

    db.session.commit()
    state_label = "activated" if user.is_active else "deactivated"
    return jsonify({
        "status": "success",
        "message": f"Teacher account {state_label} successfully!",
        "is_active": bool(user.is_active),
    }), 200


@principal_bp.route("/delete-teacher/<int:teacher_id>", methods=["DELETE"])
@login_required(role="Principal")
def delete_teacher(teacher_id):
    teacher = db.session.get(Teacher, teacher_id)
    if not teacher:
        return jsonify({"status": "error", "message": "Teacher not found."}), 404

    if Attendance.query.filter_by(teacher_id=teacher_id).first():
        return jsonify({
            "status": "error",
            "message": (
                "Cannot delete this teacher because historical attendance records exist. "
                "Deactivate the teacher account instead to preserve attendance history."
            ),
        }), 409

    try:
        TeacherClass.query.filter_by(teacher_id=teacher_id).delete()
        Notification.query.filter_by(recipient_user_id=teacher.user_id).delete()
        user = db.session.get(User, teacher.user_id)
        db.session.delete(teacher)
        if user:
            db.session.delete(user)
        db.session.commit()
        return jsonify({
            "status": "success",
            "message": "Teacher deleted successfully!",
        }), 200
    except Exception:
        db.session.rollback()
        return jsonify({
            "status": "error",
            "message": "Unable to delete teacher.",
        }), 500


# ==========================================
# 5. TEACHER-CLASS ASSIGNMENTS
# ==========================================

@principal_bp.route("/teacher-classes", methods=["GET"])
@login_required(role="Principal")
def get_teacher_classes():
    rows = (
        db.session.query(TeacherClass, Teacher, User, Class)
        .join(Teacher, TeacherClass.teacher_id == Teacher.teacher_id)
        .join(User, Teacher.user_id == User.user_id)
        .join(Class, TeacherClass.class_id == Class.class_id)
        .order_by(Teacher.teacher_name, Class.class_name, Class.section)
        .all()
    )

    assignments = [
        {
            "teacher_id": tc.teacher_id,
            "class_id": tc.class_id,
            "teacher_name": teacher.teacher_name,
            "subject": teacher.subject or "",
            "teacher_active": bool(user.is_active),
            "class_name": cls.class_name,
            "section": cls.section,
        }
        for tc, teacher, user, cls in rows
    ]

    return jsonify({
        "status": "success",
        "assignments": assignments,
    }), 200


@principal_bp.route("/assign-teacher", methods=["POST"])
@login_required(role="Principal")
def assign_teacher():
    data = request.get_json(silent=True) or {}
    try:
        teacher_id = int(data.get("teacher_id"))
        class_id = int(data.get("class_id"))
    except (ValueError, TypeError):
        return jsonify({
            "status": "error",
            "message": "Valid teacher and class are required.",
        }), 400

    teacher = db.session.get(Teacher, teacher_id)
    if not teacher:
        return jsonify({"status": "error", "message": "Teacher not found."}), 404

    user = db.session.get(User, teacher.user_id)
    if not user or not user.is_active:
        return jsonify({
            "status": "error",
            "message": "Cannot assign an inactive teacher to a class.",
        }), 400

    target_class = db.session.get(Class, class_id)
    if not target_class:
        return jsonify({"status": "error", "message": "Class not found."}), 404

    existing = TeacherClass.query.filter_by(
        teacher_id=teacher_id,
        class_id=class_id,
    ).first()
    if existing:
        return jsonify({
            "status": "error",
            "message": "This teacher is already assigned to the selected class.",
        }), 409

    try:
        db.session.add(TeacherClass(teacher_id=teacher_id, class_id=class_id))
        db.session.commit()
        return jsonify({
            "status": "success",
            "message": (
                f"Assigned {teacher.teacher_name} to "
                f"{target_class.class_name} - Section {target_class.section}."
            ),
        }), 201
    except Exception:
        db.session.rollback()
        return jsonify({
            "status": "error",
            "message": "Unable to assign teacher to class.",
        }), 500


@principal_bp.route(
    "/unassign-teacher/<int:teacher_id>/<int:class_id>",
    methods=["DELETE"],
)
@login_required(role="Principal")
def unassign_teacher(teacher_id, class_id):
    link = TeacherClass.query.filter_by(
        teacher_id=teacher_id,
        class_id=class_id,
    ).first()
    if not link:
        return jsonify({
            "status": "error",
            "message": "Teacher-class assignment not found.",
        }), 404

    try:
        db.session.delete(link)
        db.session.commit()
        return jsonify({
            "status": "success",
            "message": "Teacher unassigned from class successfully!",
        }), 200
    except Exception:
        db.session.rollback()
        return jsonify({
            "status": "error",
            "message": "Unable to unassign teacher.",
        }), 500


# ==========================================
# 6. PARENT MANAGEMENT
# ==========================================

@principal_bp.route("/parents", methods=["GET"])
@login_required(role="Principal")
def get_parents():
    rows = (
        db.session.query(Parent, User)
        .join(User, Parent.user_id == User.user_id)
        .order_by(Parent.parent_name)
        .all()
    )

    link_rows = (
        db.session.query(ParentStudent.parent_id, Student, Class)
        .join(Student, ParentStudent.student_id == Student.student_id)
        .join(Class, Student.class_id == Class.class_id)
        .order_by(Student.student_name)
        .all()
    )
    children_by_parent = {}
    for pid, student, cls in link_rows:
        children_by_parent.setdefault(pid, []).append({
            "student_id": student.student_id,
            "student_name": student.student_name,
            "roll_number": student.roll_number,
            "class_name": cls.class_name,
            "section": cls.section,
        })

    parents_data = [
        {
            "parent_id": parent.parent_id,
            "user_id": user.user_id,
            "username": user.username,
            "parent_name": parent.parent_name,
            "phone": parent.phone or "",
            "is_active": bool(user.is_active),
            "students": children_by_parent.get(parent.parent_id, []),
        }
        for parent, user in rows
    ]

    return jsonify({
        "status": "success",
        "parents": parents_data,
    }), 200


@principal_bp.route("/add-parent", methods=["POST"])
@login_required(role="Principal")
def add_parent():
    data = request.get_json(silent=True) or {}

    try:
        parent_name = validate_clean_str(data.get("parent_name", ""), 100)
        username = validate_clean_str(data.get("username", ""), 50)
        password = data.get("password", "")
        phone = validate_clean_str(data.get("phone", "") or "", 15)

        raw_student_ids = data.get("student_ids")
        if raw_student_ids is None and data.get("student_id") is not None:
            raw_student_ids = [data.get("student_id")]

        if not parent_name or not username or not password:
            return jsonify({
                "status": "error",
                "message": "Parent name, username and password are required.",
            }), 400

        if not isinstance(password, str) or len(password) < 6:
            return jsonify({
                "status": "error",
                "message": "Password must be at least 6 characters long.",
            }), 400

        if not raw_student_ids or not isinstance(raw_student_ids, list):
            return jsonify({
                "status": "error",
                "message": "Please select at least one associated student.",
            }), 400

        student_ids = list({int(sid) for sid in raw_student_ids if str(sid).strip()})
        if not student_ids:
            return jsonify({
                "status": "error",
                "message": "Please select at least one valid student.",
            }), 400

        found_students = Student.query.filter(
            Student.student_id.in_(student_ids)
        ).all()
        if len(found_students) != len(student_ids):
            return jsonify({
                "status": "error",
                "message": "One or more selected students do not exist.",
            }), 404

        if User.query.filter_by(username=username).first():
            return jsonify({
                "status": "error",
                "message": "Username already exists. Please choose another username.",
            }), 409

        user = User(
            username=username,
            password_hash=generate_password_hash(password),
            role="Parent",
            is_active=True,
        )
        db.session.add(user)
        db.session.flush()

        parent = Parent(
            user_id=user.user_id,
            parent_name=parent_name,
            phone=phone or None,
        )
        db.session.add(parent)
        db.session.flush()

        for sid in student_ids:
            db.session.add(ParentStudent(parent_id=parent.parent_id, student_id=sid))

        db.session.commit()
        return jsonify({
            "status": "success",
            "message": "Parent account registered and linked successfully!",
            "parent_id": parent.parent_id,
        }), 201

    except (ValueError, TypeError) as exc:
        db.session.rollback()
        return jsonify({
            "status": "error",
            "message": str(exc) or "Invalid parent details.",
        }), 400
    except Exception:
        db.session.rollback()
        return jsonify({
            "status": "error",
            "message": "Unable to register parent.",
        }), 500


@principal_bp.route("/parents/<int:parent_id>/status", methods=["PATCH"])
@login_required(role="Principal")
def toggle_parent_status(parent_id):
    parent = db.session.get(Parent, parent_id)
    if not parent:
        return jsonify({"status": "error", "message": "Parent not found."}), 404

    user = db.session.get(User, parent.user_id)
    if not user:
        return jsonify({"status": "error", "message": "User account not found."}), 404

    data = request.get_json(silent=True) or {}
    if "is_active" in data and isinstance(data["is_active"], bool):
        user.is_active = data["is_active"]
    else:
        user.is_active = not bool(user.is_active)

    db.session.commit()
    state_label = "activated" if user.is_active else "deactivated"
    return jsonify({
        "status": "success",
        "message": f"Parent account {state_label} successfully!",
        "is_active": bool(user.is_active),
    }), 200


@principal_bp.route("/link-parent-student", methods=["POST"])
@login_required(role="Principal")
def link_parent_student():
    data = request.get_json(silent=True) or {}
    try:
        parent_id = int(data.get("parent_id"))
        student_id = int(data.get("student_id"))
    except (ValueError, TypeError):
        return jsonify({
            "status": "error",
            "message": "Valid parent and student are required.",
        }), 400

    if not db.session.get(Parent, parent_id):
        return jsonify({"status": "error", "message": "Parent not found."}), 404
    if not db.session.get(Student, student_id):
        return jsonify({"status": "error", "message": "Student not found."}), 404

    if ParentStudent.query.filter_by(parent_id=parent_id, student_id=student_id).first():
        return jsonify({
            "status": "error",
            "message": "Parent is already linked to this student.",
        }), 409

    db.session.add(ParentStudent(parent_id=parent_id, student_id=student_id))
    db.session.commit()
    return jsonify({
        "status": "success",
        "message": "Student linked to parent successfully!",
    }), 201


@principal_bp.route(
    "/unlink-parent-student/<int:parent_id>/<int:student_id>",
    methods=["DELETE"],
)
@login_required(role="Principal")
def unlink_parent_student(parent_id, student_id):
    link = ParentStudent.query.filter_by(
        parent_id=parent_id,
        student_id=student_id,
    ).first()
    if not link:
        return jsonify({
            "status": "error",
            "message": "Parent-student link not found.",
        }), 404

    db.session.delete(link)
    db.session.commit()
    return jsonify({
        "status": "success",
        "message": "Parent-student link removed successfully!",
    }), 200


# ==========================================
# 7. ATTENDANCE RECORDS, IRREGULAR STUDENTS & NOTIFICATIONS
# ==========================================

@principal_bp.route("/attendance", methods=["GET"])
@login_required(role="Principal")
def get_attendance_records():
    class_id = request.args.get("class_id", type=int)
    student_id = request.args.get("student_id", type=int)
    date_str = request.args.get("date")
    month_str = request.args.get("month")
    status = request.args.get("status")

    query = (
        db.session.query(Attendance, Student, Class, Teacher)
        .join(Student, Attendance.student_id == Student.student_id)
        .join(Class, Student.class_id == Class.class_id)
        .join(Teacher, Attendance.teacher_id == Teacher.teacher_id)
    )

    if class_id:
        query = query.filter(Student.class_id == class_id)
    if student_id:
        query = query.filter(Attendance.student_id == student_id)
    if status in ("Present", "Absent", "Late"):
        query = query.filter(Attendance.status == status)

    try:
        if date_str:
            target_date = parse_iso_date(date_str)
            if target_date:
                query = query.filter(Attendance.attendance_date == target_date)
        elif month_str:
            start_d, end_d = parse_month_range(month_str)
            if start_d and end_d:
                query = query.filter(
                    Attendance.attendance_date >= start_d,
                    Attendance.attendance_date <= end_d,
                )
    except ValueError as exc:
        return jsonify({"status": "error", "message": str(exc)}), 400

    rows = (
        query.order_by(Attendance.attendance_date.desc(), Class.class_name, Student.student_name)
        .limit(500)
        .all()
    )

    records = [
        {
            "attendance_id": att.attendance_id,
            "attendance_date": att.attendance_date.isoformat(),
            "status": att.status,
            "student_id": student.student_id,
            "student_name": student.student_name,
            "roll_number": student.roll_number,
            "class_id": cls.class_id,
            "class_name": cls.class_name,
            "section": cls.section,
            "teacher_id": teacher.teacher_id,
            "teacher_name": teacher.teacher_name,
        }
        for att, student, cls, teacher in rows
    ]

    return jsonify({
        "status": "success",
        "records": records,
    }), 200


@principal_bp.route("/irregular-students", methods=["GET"])
@login_required(role="Principal")
def get_irregular_students():
    students_rows = (
        db.session.query(Student, Class)
        .join(Class, Student.class_id == Class.class_id)
        .order_by(Class.class_name, Class.section, Student.student_name)
        .all()
    )
    stats_map = compute_attendance_stats_map()

    parent_rows = (
        db.session.query(ParentStudent.student_id, Parent.parent_name, Parent.phone)
        .join(Parent, ParentStudent.parent_id == Parent.parent_id)
        .all()
    )
    parents_by_student = {}
    for sid, pname, pphone in parent_rows:
        parents_by_student.setdefault(sid, []).append({
            "parent_name": pname,
            "phone": pphone or "",
        })

    irregular = []
    for student, cls in students_rows:
        st = stats_map.get(student.student_id) or default_empty_stats()
        if st["is_below_75"]:
            irregular.append({
                "student_id": student.student_id,
                "student_name": student.student_name,
                "roll_number": student.roll_number,
                "class_id": cls.class_id,
                "class_name": cls.class_name,
                "section": cls.section,
                "present_days": st["present_days"],
                "absent_days": st["absent_days"],
                "late_days": st["late_days"],
                "total_days": st["total_days"],
                "attendance_percentage": st["attendance_percentage"],
                "parents": parents_by_student.get(student.student_id, []),
            })

    irregular.sort(key=lambda item: item["attendance_percentage"])

    return jsonify({
        "status": "success",
        "irregular_students": irregular,
    }), 200


@principal_bp.route("/notifications", methods=["GET"])
@login_required(role="Principal")
def get_notifications():
    rows = (
        db.session.query(Notification, Student, Class)
        .join(Student, Notification.student_id == Student.student_id)
        .join(Class, Student.class_id == Class.class_id)
        .filter(Notification.recipient_user_id == g.current_user.user_id)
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


@principal_bp.route("/notifications/<int:notification_id>/read", methods=["PATCH"])
@login_required(role="Principal")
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


@principal_bp.route("/notifications/read-all", methods=["PATCH"])
@login_required(role="Principal")
def mark_all_notifications_read():
    Notification.query.filter_by(
        recipient_user_id=g.current_user.user_id,
        is_read=False,
    ).update({"is_read": True})
    db.session.commit()
    return jsonify({"status": "success", "message": "All notifications marked as read."}), 200
