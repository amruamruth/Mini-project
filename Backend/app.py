
from pathlib import Path
from datetime import date

from flask import Flask, render_template, request, jsonify
from sqlalchemy import text

from config import Config, db
from models import Student, Class, Attendance, ParentStudent, Notification
from auth import auth_bp, login_required
from principal_routes import principal_bp
from teacher import teacher_bp
from parent import parent_bp
from reports import reports_bp


# ----------------------------------
# 1. Flask application configuration
# ----------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent

app = Flask(
    __name__,
    template_folder=str(BASE_DIR / "frontend" / "templates"),
    static_folder=str(BASE_DIR / "frontend" / "static")
)

app.config.from_object(Config)

app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

db.init_app(app)

# Register blueprints
app.register_blueprint(auth_bp, url_prefix="/api/auth")
app.register_blueprint(principal_bp, url_prefix="/api/principal")
app.register_blueprint(teacher_bp, url_prefix="/api/teacher")
app.register_blueprint(parent_bp, url_prefix="/api/parent")
app.register_blueprint(reports_bp, url_prefix="/api/reports")


# ----------------------------------
# 2. Dashboard routes
# ----------------------------------

@app.route("/")
def home():
    return render_template("login.html")


@app.route("/principal-dashboard")
@login_required(role="Principal")
def principal_dashboard():
    return render_template("principal_dashboard.html")


@app.route("/teacher-dashboard")
@login_required(role="Teacher")
def teacher_dashboard():
    return render_template("teacher_dashboard.html")


@app.route("/parent-dashboard")
@login_required(role="Parent")
def parent_dashboard():
    return render_template("parent_dashboard.html")


@app.route("/attendance")
@login_required(role=("Teacher", "Principal"))
def attendance_page():
    return render_template("attendance.html")


@app.route("/reports")
@login_required(role=("Principal", "Teacher"))
def reports_page():
    return render_template("reports.html")


# ----------------------------------
# 3. Database connection check
# ----------------------------------

@app.route("/db-check")
def database_check():
    try:
        with db.engine.connect() as connection:

            database = connection.execute(
                text("SELECT DATABASE()")
            ).scalar()

            tables = connection.execute(
                text("SHOW TABLES")
            ).fetchall()

        return jsonify({
            "status": "success",
            "message": "MySQL connected successfully!",
            "database": database,
            "tables": [row[0] for row in tables]
        }), 200

    except Exception as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 500


# ----------------------------------
# 4. Add Student API
# Principal only
# ----------------------------------

@app.route("/api/principal/add-student", methods=["POST"])
@login_required(role="Principal")
def add_student():

    data = request.get_json(silent=True) or {}

    student_name = data.get("student_name") or ""
    roll_number = data.get("roll_number") or ""
    class_id = data.get("class_id")
    dob = data.get("date_of_birth")

    if not isinstance(student_name, str) or not isinstance(roll_number, str):
        return jsonify({
            "status": "error",
            "message": "Please enter valid student details."
        }), 400

    student_name = student_name.strip()
    roll_number = roll_number.strip()

    if not student_name or not roll_number or not class_id:
        return jsonify({
            "status": "error",
            "message": "Student name, roll number and class are required."
        }), 400

    if len(student_name) > 100 or len(roll_number) > 30:
        return jsonify({
            "status": "error",
            "message": "Student name (max 100) or roll number (max 30) is too long."
        }), 400

    if Student.query.filter_by(roll_number=roll_number).first():
        return jsonify({
            "status": "error",
            "message": "This roll number already exists."
        }), 409

    try:
        class_id = int(class_id)

        selected_class = db.session.get(Class, class_id)

        if not selected_class:
            return jsonify({
                "status": "error",
                "message": "Selected class does not exist."
            }), 404

        date_of_birth = date.fromisoformat(dob) if dob else None

        student = Student(
            student_name=student_name,
            roll_number=roll_number,
            class_id=class_id,
            date_of_birth=date_of_birth
        )

        db.session.add(student)
        db.session.commit()

        return jsonify({
            "status": "success",
            "message": "Student added successfully!"
        }), 201

    except (ValueError, TypeError):
        db.session.rollback()

        return jsonify({
            "status": "error",
            "message": "Please enter a valid class ID or date."
        }), 400

    except Exception:
        db.session.rollback()

        return jsonify({
            "status": "error",
            "message": "Unable to add student. Please check the server."
        }), 500


# ----------------------------------
# 5. View Classes API
# Principal only
# ----------------------------------

@app.route("/api/principal/classes", methods=["GET"])
@login_required(role="Principal")
def get_classes():

    classes = Class.query.order_by(
        Class.class_name,
        Class.section
    ).all()

    return jsonify({
        "status": "success",
        "classes": [
            {
                "class_id": item.class_id,
                "class_name": item.class_name,
                "section": item.section
            }
            for item in classes
        ]
    }), 200


# ----------------------------------
# 6. View Students API
# Principal only
# ----------------------------------

@app.route("/api/principal/students", methods=["GET"])
@login_required(role="Principal")
def get_students():

    class_id = request.args.get("class_id", type=int)

    query = db.session.query(
        Student.student_id,
        Student.student_name,
        Student.roll_number,
        Student.date_of_birth,
        Student.class_id,
        Class.class_name,
        Class.section
    ).join(
        Class,
        Student.class_id == Class.class_id
    )

    if class_id:
        query = query.filter(Student.class_id == class_id)

    students = query.order_by(
        Student.student_name
    ).all()

    return jsonify({
        "status": "success",
        "students": [
            {
                "student_id": item.student_id,
                "student_name": item.student_name,
                "roll_number": item.roll_number,
                "date_of_birth": (
                    item.date_of_birth.isoformat()
                    if item.date_of_birth else None
                ),
                "class_id": item.class_id,
                "class_name": item.class_name,
                "section": item.section
            }
            for item in students
        ]
    }), 200


# ----------------------------------
# 7. Delete Student API
# Principal only
# ----------------------------------

@app.route(
    "/api/principal/delete-student/<int:student_id>",
    methods=["DELETE"]
)
@login_required(role="Principal")
def delete_student(student_id):

    student = db.session.get(Student, student_id)

    if not student:
        return jsonify({
            "status": "error",
            "message": "Student not found."
        }), 404

    if Attendance.query.filter_by(student_id=student_id).first():
        return jsonify({
            "status": "error",
            "message": (
                "Cannot delete this student because historical attendance records exist."
            )
        }), 409

    if ParentStudent.query.filter_by(student_id=student_id).first():
        return jsonify({
            "status": "error",
            "message": (
                "Cannot delete this student while linked to a parent account. "
                "Unlink the parent relationship first."
            )
        }), 409

    if Notification.query.filter_by(student_id=student_id).first():
        return jsonify({
            "status": "error",
            "message": (
                "Cannot delete this student because notification records reference this student."
            )
        }), 409

    try:
        db.session.delete(student)
        db.session.commit()

        return jsonify({
            "status": "success",
            "message": "Student deleted successfully!"
        }), 200

    except Exception:
        db.session.rollback()

        return jsonify({
            "status": "error",
            "message": (
                "Unable to delete this student. "
                "The student may have existing attendance or parent records."
            )
        }), 409

if __name__ == "__main__":
    app.run(debug=True)
