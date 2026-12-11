import csv
import io

from flask import Blueprint, Response, g, jsonify, request

from auth import login_required
from config import db
from models import Attendance, Class, Student, Teacher, TeacherClass
from services import (
    calculate_attendance_percentage,
    compute_attendance_stats_map,
    default_empty_stats,
    parse_iso_date,
    parse_month_range,
)

reports_bp = Blueprint("reports", __name__)


def _resolve_scope():
    """Return (allowed_class_ids_or_None, error_response_or_None).

    Principal sees all classes (None = unrestricted).
    Teacher sees only assigned classes (set of class_ids).
    """
    user = g.current_user
    if user.role == "Principal":
        return None, None

    if user.role == "Teacher":
        teacher = Teacher.query.filter_by(user_id=user.user_id).first()
        if not teacher:
            return None, (
                jsonify({"status": "error", "message": "Teacher profile not found."}),
                404,
            )
        rows = (
            db.session.query(TeacherClass.class_id)
            .filter(TeacherClass.teacher_id == teacher.teacher_id)
            .all()
        )
        return {r[0] for r in rows}, None

    return None, (jsonify({"status": "error", "message": "Access denied."}), 403)


def _parse_report_filters(allowed_class_ids):
    class_id = request.args.get("class_id", type=int)
    student_id = request.args.get("student_id", type=int)
    date_str = request.args.get("date")
    month_str = request.args.get("month")
    start_str = request.args.get("start_date")
    end_str = request.args.get("end_date")
    below_75_only = request.args.get("below_75", "").lower() in ("1", "true", "yes")

    if allowed_class_ids is not None:
        if class_id is not None and class_id not in allowed_class_ids:
            return None, (
                jsonify({
                    "status": "error",
                    "message": "Access denied. You are not assigned to this class.",
                }),
                403,
            )
        if student_id is not None:
            student = db.session.get(Student, student_id)
            if student and student.class_id not in allowed_class_ids:
                return None, (
                    jsonify({
                        "status": "error",
                        "message": "Access denied. Student does not belong to your assigned classes.",
                    }),
                    403,
                )

    start_date = None
    end_date = None
    try:
        if date_str:
            d = parse_iso_date(date_str)
            start_date = d
            end_date = d
        elif month_str:
            start_date, end_date = parse_month_range(month_str)
        else:
            if start_str:
                start_date = parse_iso_date(start_str)
            if end_str:
                end_date = parse_iso_date(end_str)
    except ValueError as exc:
        return None, (jsonify({"status": "error", "message": str(exc)}), 400)

    return {
        "class_id": class_id,
        "student_id": student_id,
        "start_date": start_date,
        "end_date": end_date,
        "below_75_only": below_75_only,
    }, None


def _build_report_data(allowed_class_ids, filters):
    class_query = Class.query.order_by(Class.class_name, Class.section)
    if allowed_class_ids is not None:
        if not allowed_class_ids:
            return {
                "student_wise": [],
                "class_wise": [],
                "daily_records": [],
                "below_75_students": [],
                "totals": {
                    "present_days": 0,
                    "absent_days": 0,
                    "late_days": 0,
                    "total_records": 0,
                    "attendance_percentage": 0.0,
                    "has_attendance": False,
                },
            }
        class_query = class_query.filter(Class.class_id.in_(list(allowed_class_ids)))

    if filters["class_id"]:
        class_query = class_query.filter(Class.class_id == filters["class_id"])

    classes = class_query.all()
    target_class_ids = [c.class_id for c in classes]

    student_query = (
        db.session.query(Student, Class)
        .join(Class, Student.class_id == Class.class_id)
        .filter(Student.class_id.in_(target_class_ids) if target_class_ids else False)
        .order_by(Class.class_name, Class.section, Student.roll_number, Student.student_name)
    )
    if filters["student_id"]:
        student_query = student_query.filter(Student.student_id == filters["student_id"])

    student_rows = student_query.all()
    student_ids = [s.student_id for s, _ in student_rows]

    stats_map = compute_attendance_stats_map(
        student_ids,
        start_date=filters["start_date"],
        end_date=filters["end_date"],
    )

    student_wise = []
    class_agg = {
        c.class_id: {
            "class_id": c.class_id,
            "class_name": c.class_name,
            "section": c.section,
            "total_students": 0,
            "present_days": 0,
            "absent_days": 0,
            "late_days": 0,
            "total_records": 0,
        }
        for c in classes
    }

    for student, cls in student_rows:
        st = stats_map.get(student.student_id) or default_empty_stats()
        entry = {
            "student_id": student.student_id,
            "student_name": student.student_name,
            "roll_number": student.roll_number,
            "class_id": cls.class_id,
            "class_name": cls.class_name,
            "section": cls.section,
            **st,
        }

        if cls.class_id in class_agg:
            agg = class_agg[cls.class_id]
            agg["total_students"] += 1
            agg["present_days"] += st["present_days"]
            agg["absent_days"] += st["absent_days"]
            agg["late_days"] += st["late_days"]
            agg["total_records"] += st["total_days"]

        if filters["below_75_only"] and not st["is_below_75"]:
            continue
        student_wise.append(entry)

    class_wise = []
    for cid, agg in class_agg.items():
        pct, has_att = calculate_attendance_percentage(
            agg["present_days"], agg["late_days"], agg["total_records"]
        )
        class_wise.append({
            **agg,
            "attendance_percentage": pct,
            "has_attendance": has_att,
        })

    below_75_students = [
        item for item in student_wise if item["is_below_75"]
    ]
    if filters["below_75_only"]:
        filtered_student_ids = [s["student_id"] for s in student_wise]
    else:
        filtered_student_ids = student_ids

    daily_query = (
        db.session.query(Attendance, Student, Class, Teacher)
        .join(Student, Attendance.student_id == Student.student_id)
        .join(Class, Student.class_id == Class.class_id)
        .join(Teacher, Attendance.teacher_id == Teacher.teacher_id)
        .filter(
            Attendance.student_id.in_(filtered_student_ids)
            if filtered_student_ids
            else False
        )
    )
    if filters["start_date"]:
        daily_query = daily_query.filter(Attendance.attendance_date >= filters["start_date"])
    if filters["end_date"]:
        daily_query = daily_query.filter(Attendance.attendance_date <= filters["end_date"])

    daily_rows = (
        daily_query.order_by(
            Attendance.attendance_date.desc(),
            Class.class_name,
            Student.roll_number,
        )
        .limit(500)
        .all()
    )

    daily_records = [
        {
            "attendance_id": att.attendance_id,
            "attendance_date": att.attendance_date.isoformat(),
            "status": att.status,
            "student_id": student.student_id,
            "student_name": student.student_name,
            "roll_number": student.roll_number,
            "class_name": cls.class_name,
            "section": cls.section,
            "teacher_name": teacher.teacher_name,
        }
        for att, student, cls, teacher in daily_rows
    ]

    total_present = sum(s["present_days"] for s in student_wise)
    total_absent = sum(s["absent_days"] for s in student_wise)
    total_late = sum(s["late_days"] for s in student_wise)
    total_records = sum(s["total_days"] for s in student_wise)
    overall_pct, overall_has_att = calculate_attendance_percentage(
        total_present, total_late, total_records
    )

    return {
        "student_wise": student_wise,
        "class_wise": class_wise,
        "daily_records": daily_records,
        "below_75_students": below_75_students,
        "totals": {
            "present_days": total_present,
            "absent_days": total_absent,
            "late_days": total_late,
            "total_records": total_records,
            "attendance_percentage": overall_pct,
            "has_attendance": overall_has_att,
        },
    }


@reports_bp.route("/filters", methods=["GET"])
@login_required(role=("Principal", "Teacher"))
def get_report_filters():
    allowed_class_ids, err = _resolve_scope()
    if err:
        return err

    class_query = Class.query.order_by(Class.class_name, Class.section)
    if allowed_class_ids is not None:
        if not allowed_class_ids:
            return jsonify({"status": "success", "classes": [], "students": []}), 200
        class_query = class_query.filter(Class.class_id.in_(list(allowed_class_ids)))

    classes = class_query.all()
    cids = [c.class_id for c in classes]

    students = (
        db.session.query(Student, Class)
        .join(Class, Student.class_id == Class.class_id)
        .filter(Student.class_id.in_(cids) if cids else False)
        .order_by(Student.student_name)
        .all()
    )

    return jsonify({
        "status": "success",
        "role": g.current_user.role,
        "classes": [
            {
                "class_id": c.class_id,
                "class_name": c.class_name,
                "section": c.section,
            }
            for c in classes
        ],
        "students": [
            {
                "student_id": s.student_id,
                "student_name": s.student_name,
                "roll_number": s.roll_number,
                "class_id": cls.class_id,
                "class_name": cls.class_name,
                "section": cls.section,
            }
            for s, cls in students
        ],
    }), 200


@reports_bp.route("/summary", methods=["GET"])
@login_required(role=("Principal", "Teacher"))
def get_report_summary():
    allowed_class_ids, err = _resolve_scope()
    if err:
        return err

    filters, filter_err = _parse_report_filters(allowed_class_ids)
    if filter_err:
        return filter_err

    report = _build_report_data(allowed_class_ids, filters)
    return jsonify({"status": "success", **report}), 200


def _csv_safe(val):
    s = "" if val is None else str(val)
    if s and s[0] in ("=", "+", "-", "@"):
        return "'" + s
    return s


@reports_bp.route("/export-csv", methods=["GET"])
@login_required(role=("Principal", "Teacher"))
def export_report_csv():
    allowed_class_ids, err = _resolve_scope()
    if err:
        return err

    filters, filter_err = _parse_report_filters(allowed_class_ids)
    if filter_err:
        return filter_err

    report_type = request.args.get("report_type", "student").lower()
    if report_type not in ("student", "class", "daily"):
        report_type = "student"

    report = _build_report_data(allowed_class_ids, filters)

    output = io.StringIO()
    writer = csv.writer(output)

    if report_type == "class":
        writer.writerow([
            "Class", "Section", "Total Students", "Present", "Absent", "Late",
            "Total Records", "Attendance %",
        ])
        for row in report["class_wise"]:
            pct = f"{row['attendance_percentage']}%" if row["has_attendance"] else "Not Available"
            writer.writerow([
                _csv_safe(row["class_name"]),
                _csv_safe(row["section"]),
                row["total_students"],
                row["present_days"],
                row["absent_days"],
                row["late_days"],
                row["total_records"],
                pct,
            ])
        filename = "class_attendance_report.csv"
    elif report_type == "daily":
        writer.writerow([
            "Date", "Roll Number", "Student Name", "Class", "Section",
            "Status", "Marked By",
        ])
        for row in report["daily_records"]:
            writer.writerow([
                row["attendance_date"],
                _csv_safe(row["roll_number"]),
                _csv_safe(row["student_name"]),
                _csv_safe(row["class_name"]),
                _csv_safe(row["section"]),
                row["status"],
                _csv_safe(row["teacher_name"]),
            ])
        filename = "daily_attendance_report.csv"
    else:
        writer.writerow([
            "Roll Number", "Student Name", "Class", "Section",
            "Present Days", "Absent Days", "Late Days", "Total Days",
            "Attendance %", "Below 75%",
        ])
        for row in report["student_wise"]:
            pct = f"{row['attendance_percentage']}%" if row["has_attendance"] else "Not Available"
            writer.writerow([
                _csv_safe(row["roll_number"]),
                _csv_safe(row["student_name"]),
                _csv_safe(row["class_name"]),
                _csv_safe(row["section"]),
                row["present_days"],
                row["absent_days"],
                row["late_days"],
                row["total_days"],
                pct,
                "Yes" if row["is_below_75"] else "No",
            ])
        filename = "student_attendance_report.csv"

    csv_content = output.getvalue()
    output.close()

    return Response(
        csv_content,
        mimetype="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
