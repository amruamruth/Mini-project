from datetime import date

from flask import Blueprint, request, jsonify, g
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from auth import login_required
from config import db
from models import (
    Attendance,
    Class,
    Parent,
    ParentStudent,
    Student,
    Teacher,
    TeacherClass,
    User,
)
from services import (
    VALID_ATTENDANCE_STATUSES,
    check_and_notify_low_attendance,
    compute_attendance_stats_map,
    create_notification,
    default_empty_stats,
    get_student_attendance_stats,
    parse_iso_date,
    validate_clean_str,
)

teacher_bp = Blueprint("teacher", __name__)


def _get_current_teacher():
    teacher = Teacher.query.filter_by(user_id=g.current_user.user_id).first()
    if not teacher:
        return None, (
            jsonify({
                "status": "error",
                "message": "Teacher profile not found for this account.",
            }),
            404,
        )
    return teacher, None


def _get_assigned_class_ids(teacher_id):
    rows = (
        db.session.query(TeacherClass.class_id)
        .filter(TeacherClass.teacher_id == teacher_id)
        .all()
    )
    return {row[0] for row in rows}


def _verify_teacher_class(teacher_id, class_id):
    assigned = TeacherClass.query.filter_by(
        teacher_id=teacher_id,
        class_id=class_id,
    ).first()
    if not assigned:
        return False, (
            jsonify({
                "status": "error",
                "message": "Access denied. You are not assigned to this class.",
            }),
            403,
        )
    return True, None


# ==========================================
# 1. TEACHER PROFILE & ASSIGNED CLASSES
# ==========================================

@teacher_bp.route("/classes", methods=["GET"])
@login_required(role="Teacher")
def get_assigned_classes():
    teacher, err = _get_current_teacher()
    if err:
        return err

    rows = (
        db.session.query(
            Class.class_id,
            Class.class_name,
            Class.section,
            func.count(Student.student_id).label("student_count"),
        )
        .join(TeacherClass, TeacherClass.class_id == Class.class_id)
        .outerjoin(Student, Student.class_id == Class.class_id)
        .filter(TeacherClass.teacher_id == teacher.teacher_id)
        .group_by(Class.class_id, Class.class_name, Class.section)
        .order_by(Class.class_name, Class.section)
        .all()
    )

    classes = [
        {
            "class_id": row.class_id,
            "class_name": row.class_name,
            "section": row.section,
            "student_count": int(row.student_count or 0),
        }
        for row in rows
    ]

    return jsonify({
        "status": "success",
        "teacher": {
            "teacher_id": teacher.teacher_id,
            "teacher_name": teacher.teacher_name,
            "subject": teacher.subject or "",
            "phone": teacher.phone or "",
        },
        "classes": classes,
    }), 200


# ==========================================
# 2. STUDENTS IN ASSIGNED CLASS
# ==========================================

@teacher_bp.route("/classes/<int:class_id>/students", methods=["GET"])
@login_required(role="Teacher")
def get_class_students(class_id):
    teacher, err = _get_current_teacher()
    if err:
        return err

    ok, auth_err = _verify_teacher_class(teacher.teacher_id, class_id)
    if not ok:
        return auth_err

    cls = db.session.get(Class, class_id)
    if not cls:
        return jsonify({"status": "error", "message": "Class not found."}), 404

    students = (
        Student.query.filter_by(class_id=class_id)
        .order_by(Student.roll_number, Student.student_name)
        .all()
    )
    student_ids = [s.student_id for s in students]
    stats_map = compute_attendance_stats_map(student_ids)

    student_list = []
    for s in students:
        st = stats_map.get(s.student_id) or default_empty_stats()
        student_list.append({
            "student_id": s.student_id,
            "student_name": s.student_name,
            "roll_number": s.roll_number,
            "class_id": cls.class_id,
            "class_name": cls.class_name,
            "section": cls.section,
            "date_of_birth": s.date_of_birth.isoformat() if s.date_of_birth else None,
            **st,
        })

    return jsonify({
        "status": "success",
        "class": {
            "class_id": cls.class_id,
            "class_name": cls.class_name,
            "section": cls.section,
        },
        "students": student_list,
    }), 200


# ==========================================
# 3. LOAD / MARK / EDIT ATTENDANCE
# ==========================================

@teacher_bp.route("/attendance", methods=["GET"])
@login_required(role="Teacher")
def get_class_attendance_for_date():
    teacher, err = _get_current_teacher()
    if err:
        return err

    class_id = request.args.get("class_id", type=int)
    date_str = request.args.get("date") or date.today().isoformat()

    if not class_id:
        return jsonify({"status": "error", "message": "class_id is required."}), 400

    ok, auth_err = _verify_teacher_class(teacher.teacher_id, class_id)
    if not ok:
        return auth_err

    try:
        target_date = parse_iso_date(date_str)
        if not target_date:
            raise ValueError("Invalid date.")
    except ValueError:
        return jsonify({
            "status": "error",
            "message": "Invalid attendance date. Expected YYYY-MM-DD.",
        }), 400

    students = (
        Student.query.filter_by(class_id=class_id)
        .order_by(Student.roll_number, Student.student_name)
        .all()
    )
    student_ids = [s.student_id for s in students]

    existing_rows = (
        Attendance.query.filter(
            Attendance.student_id.in_(student_ids),
            Attendance.attendance_date == target_date,
        ).all()
        if student_ids else []
    )
    existing_by_student = {row.student_id: row for row in existing_rows}
    stats_map = compute_attendance_stats_map(student_ids)

    items = []
    for s in students:
        att = existing_by_student.get(s.student_id)
        st = stats_map.get(s.student_id) or default_empty_stats()
        items.append({
            "student_id": s.student_id,
            "student_name": s.student_name,
            "roll_number": s.roll_number,
            "attendance_id": att.attendance_id if att else None,
            "status": att.status if att else None,
            **st,
        })

    return jsonify({
        "status": "success",
        "class_id": class_id,
        "attendance_date": target_date.isoformat(),
        "already_marked": len(existing_rows) > 0,
        "students": items,
    }), 200


def _validate_attendance_payload(teacher_id, data):
    class_id_raw = data.get("class_id")
    date_str = data.get("attendance_date")
    records = data.get("records")

    try:
        class_id = int(class_id_raw)
    except (ValueError, TypeError):
        return None, (jsonify({"status": "error", "message": "Valid class_id is required."}), 400)

    ok, auth_err = _verify_teacher_class(teacher_id, class_id)
    if not ok:
        return None, auth_err

    try:
        target_date = parse_iso_date(date_str)
        if not target_date:
            raise ValueError("Attendance date is required.")
    except ValueError:
        return None, (
            jsonify({
                "status": "error",
                "message": "Valid attendance_date (YYYY-MM-DD) is required.",
            }),
            400,
        )

    if not isinstance(records, list) or len(records) == 0:
        return None, (
            jsonify({
                "status": "error",
                "message": "At least one student attendance record is required.",
            }),
            400,
        )

    class_student_ids = {
        row[0]
        for row in db.session.query(Student.student_id).filter_by(class_id=class_id).all()
    }

    parsed_records = []
    seen_students = set()
    for rec in records:
        if not isinstance(rec, dict):
            return None, (jsonify({"status": "error", "message": "Invalid record entry."}), 400)
        try:
            sid = int(rec.get("student_id"))
        except (ValueError, TypeError):
            return None, (jsonify({"status": "error", "message": "Invalid student_id in records."}), 400)

        status = rec.get("status")
        if status not in VALID_ATTENDANCE_STATUSES:
            return None, (
                jsonify({
                    "status": "error",
                    "message": "Status must be Present, Absent, or Late.",
                }),
                400,
            )

        if sid not in class_student_ids:
            return None, (
                jsonify({
                    "status": "error",
                    "message": f"Student {sid} does not belong to the selected class.",
                }),
                403,
            )

        if sid in seen_students:
            return None, (
                jsonify({
                    "status": "error",
                    "message": "Duplicate student entry in attendance submission.",
                }),
                400,
            )
        seen_students.add(sid)
        parsed_records.append((sid, status))

    return (class_id, target_date, parsed_records), None


@teacher_bp.route("/attendance", methods=["POST"])
@login_required(role="Teacher")
def save_attendance():
    teacher, err = _get_current_teacher()
    if err:
        return err

    data = request.get_json(silent=True) or {}
    parsed, val_err = _validate_attendance_payload(teacher.teacher_id, data)
    if val_err:
        return val_err

    class_id, target_date, parsed_records = parsed
    student_ids = [sid for sid, _ in parsed_records]

    existing = Attendance.query.filter(
        Attendance.student_id.in_(student_ids),
        Attendance.attendance_date == target_date,
    ).all()
    if existing:
        return jsonify({
            "status": "error",
            "message": (
                "Duplicate attendance prevented: attendance is already recorded for "
                "one or more students on this date. Use Edit Attendance to update."
            ),
        }), 409

    try:
        for sid, status in parsed_records:
            db.session.add(
                Attendance(
                    student_id=sid,
                    teacher_id=teacher.teacher_id,
                    attendance_date=target_date,
                    status=status,
                )
            )
        db.session.flush()
        alerts_created = check_and_notify_low_attendance(student_ids)
        db.session.commit()

        return jsonify({
            "status": "success",
            "message": f"Attendance saved for {len(parsed_records)} student(s).",
            "saved_count": len(parsed_records),
            "alerts_created": alerts_created,
        }), 201

    except IntegrityError:
        db.session.rollback()
        return jsonify({
            "status": "error",
            "message": "Duplicate attendance record detected for this date.",
        }), 409
    except Exception:
        db.session.rollback()
        return jsonify({
            "status": "error",
            "message": "Unable to save attendance.",
        }), 500


@teacher_bp.route("/attendance", methods=["PUT"])
@login_required(role="Teacher")
def update_class_attendance():
    teacher, err = _get_current_teacher()
    if err:
        return err

    data = request.get_json(silent=True) or {}
    parsed, val_err = _validate_attendance_payload(teacher.teacher_id, data)
    if val_err:
        return val_err

    class_id, target_date, parsed_records = parsed
    student_ids = [sid for sid, _ in parsed_records]

    existing_rows = Attendance.query.filter(
        Attendance.student_id.in_(student_ids),
        Attendance.attendance_date == target_date,
    ).all()
    existing_map = {row.student_id: row for row in existing_rows}

    try:
        updated_count = 0
        inserted_count = 0
        for sid, status in parsed_records:
            if sid in existing_map:
                existing_map[sid].status = status
                existing_map[sid].teacher_id = teacher.teacher_id
                updated_count += 1
            else:
                db.session.add(
                    Attendance(
                        student_id=sid,
                        teacher_id=teacher.teacher_id,
                        attendance_date=target_date,
                        status=status,
                    )
                )
                inserted_count += 1

        db.session.flush()
        alerts_created = check_and_notify_low_attendance(student_ids)
        db.session.commit()

        return jsonify({
            "status": "success",
            "message": (
                f"Attendance updated ({updated_count} updated, "
                f"{inserted_count} newly recorded)."
            ),
            "updated_count": updated_count,
            "inserted_count": inserted_count,
            "alerts_created": alerts_created,
        }), 200

    except Exception:
        db.session.rollback()
        return jsonify({
            "status": "error",
            "message": "Unable to update attendance.",
        }), 500


@teacher_bp.route("/attendance/<int:attendance_id>", methods=["PUT"])
@login_required(role="Teacher")
def update_single_attendance(attendance_id):
    teacher, err = _get_current_teacher()
    if err:
        return err

    att = db.session.get(Attendance, attendance_id)
    if not att:
        return jsonify({"status": "error", "message": "Attendance record not found."}), 404

    student = db.session.get(Student, att.student_id)
    if not student:
        return jsonify({"status": "error", "message": "Student not found."}), 404

    ok, auth_err = _verify_teacher_class(teacher.teacher_id, student.class_id)
    if not ok:
        return auth_err

    data = request.get_json(silent=True) or {}
    status = data.get("status")
    if status not in VALID_ATTENDANCE_STATUSES:
        return jsonify({
            "status": "error",
            "message": "Status must be Present, Absent, or Late.",
        }), 400

    try:
        att.status = status
        att.teacher_id = teacher.teacher_id
        db.session.flush()
        alerts_created = check_and_notify_low_attendance([att.student_id])
        db.session.commit()
        return jsonify({
            "status": "success",
            "message": "Attendance record updated successfully!",
            "alerts_created": alerts_created,
        }), 200
    except Exception:
        db.session.rollback()
        return jsonify({
            "status": "error",
            "message": "Unable to update attendance record.",
        }), 500


# ==========================================
# 4. ATTENDANCE HISTORY & IRREGULAR STUDENTS
# ==========================================

@teacher_bp.route("/attendance/history", methods=["GET"])
@login_required(role="Teacher")
def get_attendance_history():
    teacher, err = _get_current_teacher()
    if err:
        return err

    assigned_ids = _get_assigned_class_ids(teacher.teacher_id)
    if not assigned_ids:
        return jsonify({"status": "success", "records": []}), 200

    class_id = request.args.get("class_id", type=int)
    student_id = request.args.get("student_id", type=int)
    start_str = request.args.get("start_date")
    end_str = request.args.get("end_date")

    if class_id is not None and class_id not in assigned_ids:
        return jsonify({
            "status": "error",
            "message": "Access denied. You are not assigned to this class.",
        }), 403

    query = (
        db.session.query(Attendance, Student, Class)
        .join(Student, Attendance.student_id == Student.student_id)
        .join(Class, Student.class_id == Class.class_id)
        .filter(Student.class_id.in_(list(assigned_ids)))
    )

    if class_id:
        query = query.filter(Student.class_id == class_id)
    if student_id:
        query = query.filter(Attendance.student_id == student_id)

    try:
        if start_str:
            sd = parse_iso_date(start_str)
            if sd:
                query = query.filter(Attendance.attendance_date >= sd)
        if end_str:
            ed = parse_iso_date(end_str)
            if ed:
                query = query.filter(Attendance.attendance_date <= ed)
    except ValueError:
        return jsonify({"status": "error", "message": "Invalid date filter."}), 400

    rows = (
        query.order_by(Attendance.attendance_date.desc(), Class.class_name, Student.student_name)
        .limit(300)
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
        }
        for att, student, cls in rows
    ]

    return jsonify({"status": "success", "records": records}), 200


@teacher_bp.route("/irregular-students", methods=["GET"])
@login_required(role="Teacher")
def get_irregular_students():
    teacher, err = _get_current_teacher()
    if err:
        return err

    assigned_ids = _get_assigned_class_ids(teacher.teacher_id)
    if not assigned_ids:
        return jsonify({"status": "success", "irregular_students": []}), 200

    class_id = request.args.get("class_id", type=int)
    if class_id is not None and class_id not in assigned_ids:
        return jsonify({
            "status": "error",
            "message": "Access denied. You are not assigned to this class.",
        }), 403

    target_class_ids = [class_id] if class_id else list(assigned_ids)

    rows = (
        db.session.query(Student, Class)
        .join(Class, Student.class_id == Class.class_id)
        .filter(Student.class_id.in_(target_class_ids))
        .order_by(Class.class_name, Student.student_name)
        .all()
    )
    student_ids = [s.student_id for s, _ in rows]
    stats_map = compute_attendance_stats_map(student_ids)

    irregular = []
    for s, cls in rows:
        st = stats_map.get(s.student_id) or default_empty_stats()
        if st["is_below_75"]:
            irregular.append({
                "student_id": s.student_id,
                "student_name": s.student_name,
                "roll_number": s.roll_number,
                "class_id": cls.class_id,
                "class_name": cls.class_name,
                "section": cls.section,
                **st,
            })

    irregular.sort(key=lambda item: item["attendance_percentage"])
    return jsonify({"status": "success", "irregular_students": irregular}), 200


@teacher_bp.route("/report-irregular", methods=["POST"])
@login_required(role="Teacher")
def report_irregular_student():
    teacher, err = _get_current_teacher()
    if err:
        return err

    data = request.get_json(silent=True) or {}
    try:
        student_id = int(data.get("student_id"))
    except (ValueError, TypeError):
        return jsonify({"status": "error", "message": "Valid student_id is required."}), 400

    student = db.session.get(Student, student_id)
    if not student:
        return jsonify({"status": "error", "message": "Student not found."}), 404

    ok, auth_err = _verify_teacher_class(teacher.teacher_id, student.class_id)
    if not ok:
        return auth_err

    try:
        reason = validate_clean_str(data.get("reason", "") or "", 200)
    except ValueError as exc:
        return jsonify({"status": "error", "message": str(exc)}), 400

    cls = db.session.get(Class, student.class_id)
    class_label = f"{cls.class_name} - {cls.section}" if cls else ""
    st = get_student_attendance_stats(student.student_id)
    pct_label = f"{st['attendance_percentage']}%" if st["has_attendance"] else "0% (No records)"
    reason_text = f" Remarks: {reason}" if reason else ""

    principal_msg = (
        f"Irregular Attendance Report: {student.student_name} (Roll: {student.roll_number}, "
        f"{class_label}) has {pct_label} attendance ({st['present_days']}P/{st['absent_days']}A/{st['late_days']}L). "
        f"Reported by {teacher.teacher_name}.{reason_text}"
    )

    parent_msg = (
        f"Irregular Attendance Notice: Your child {student.student_name} (Roll: {student.roll_number}) "
        f"was reported by teacher {teacher.teacher_name} for irregular attendance ({pct_label}). "
        f"Please contact the school.{reason_text}"
    )

    principal_users = User.query.filter_by(role="Principal", is_active=True).all()
    parent_user_rows = (
        db.session.query(Parent.user_id)
        .join(ParentStudent, ParentStudent.parent_id == Parent.parent_id)
        .join(User, Parent.user_id == User.user_id)
        .filter(
            ParentStudent.student_id == student.student_id,
            User.is_active == True,  # noqa: E712
            User.role == "Parent",
        )
        .all()
    )

    try:
        principals_notified = 0
        for p_user in principal_users:
            create_notification(p_user.user_id, student.student_id, principal_msg)
            principals_notified += 1

        parents_notified = 0
        for (parent_uid,) in parent_user_rows:
            create_notification(parent_uid, student.student_id, parent_msg)
            parents_notified += 1

        db.session.commit()
        return jsonify({
            "status": "success",
            "message": (
                f"Irregular attendance reported for {student.student_name}. "
                f"Notified {principals_notified} Principal account(s) and "
                f"{parents_notified} linked Parent account(s)."
            ),
            "principals_notified": principals_notified,
            "parents_notified": parents_notified,
        }), 201
    except Exception:
        db.session.rollback()
        return jsonify({
            "status": "error",
            "message": "Unable to submit irregular student report.",
        }), 500
