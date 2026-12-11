
from config import db
from sqlalchemy import UniqueConstraint


# ==========================================
# 1. USER MODEL
# ==========================================

class User(db.Model):

    __tablename__ = "users"

    user_id = db.Column(db.Integer, primary_key=True)

    username = db.Column(
        db.String(80),
        unique=True,
        nullable=False
    )

    password_hash = db.Column(
        db.String(255),
        nullable=False
    )

    role = db.Column(
        db.Enum("Principal", "Teacher", "Parent"),
        nullable=False
    )

    is_active = db.Column(db.Boolean, default=True)

    created_at = db.Column(db.DateTime)


# ==========================================
# 2. CLASS MODEL
# ==========================================

class Class(db.Model):

    __tablename__ = "classes"

    __table_args__ = (
        UniqueConstraint(
            "class_name",
            "section",
            name="uq_class_section"
        ),
    )

    class_id = db.Column(db.Integer, primary_key=True)

    class_name = db.Column(
        db.String(50),
        nullable=False
    )

    section = db.Column(
        db.String(10),
        nullable=False
    )


# ==========================================
# 3. STUDENT MODEL
# ==========================================

class Student(db.Model):

    __tablename__ = "students"

    student_id = db.Column(
        db.Integer,
        primary_key=True
    )

    student_name = db.Column(
        db.String(100),
        nullable=False
    )

    roll_number = db.Column(
        db.String(30),
        unique=True,
        nullable=False
    )

    class_id = db.Column(
        db.Integer,
        db.ForeignKey("classes.class_id")
    )

    date_of_birth = db.Column(db.Date)


# ==========================================
# 4. TEACHER MODEL
# ==========================================

class Teacher(db.Model):

    __tablename__ = "teachers"

    teacher_id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id"),
        unique=True
    )

    teacher_name = db.Column(
        db.String(100),
        nullable=False
    )

    subject = db.Column(db.String(100))

    phone = db.Column(db.String(20))


# ==========================================
# 5. PARENT MODEL
# ==========================================

class Parent(db.Model):

    __tablename__ = "parents"

    parent_id = db.Column(
        db.Integer,
        primary_key=True
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id"),
        unique=True
    )

    parent_name = db.Column(
        db.String(100),
        nullable=False
    )

    phone = db.Column(db.String(20))


# ==========================================
# 6. PARENT-STUDENT RELATIONSHIP
# ==========================================

class ParentStudent(db.Model):

    __tablename__ = "parent_student"

    parent_id = db.Column(
        db.Integer,
        db.ForeignKey("parents.parent_id"),
        primary_key=True
    )

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("students.student_id"),
        primary_key=True
    )


# ==========================================
# 7. TEACHER-CLASS ASSIGNMENT
# ==========================================

class TeacherClass(db.Model):

    __tablename__ = "teacher_classes"

    teacher_id = db.Column(
        db.Integer,
        db.ForeignKey("teachers.teacher_id"),
        primary_key=True
    )

    class_id = db.Column(
        db.Integer,
        db.ForeignKey("classes.class_id"),
        primary_key=True
    )


# ==========================================
# 8. ATTENDANCE MODEL
# ==========================================

class Attendance(db.Model):

    __tablename__ = "attendance"

    __table_args__ = (
        UniqueConstraint(
            "student_id",
            "attendance_date",
            name="uq_student_attendance_date"
        ),
    )

    attendance_id = db.Column(
        db.Integer,
        primary_key=True
    )

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("students.student_id")
    )

    teacher_id = db.Column(
        db.Integer,
        db.ForeignKey("teachers.teacher_id")
    )

    attendance_date = db.Column(
        db.Date,
        nullable=False
    )

    status = db.Column(
        db.Enum("Present", "Absent", "Late"),
        nullable=False
    )

    created_at = db.Column(db.DateTime)


# ==========================================
# 9. NOTIFICATION MODEL
# ==========================================

class Notification(db.Model):

    __tablename__ = "notifications"

    notification_id = db.Column(
        db.Integer,
        primary_key=True
    )

    recipient_user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id")
    )

    student_id = db.Column(
        db.Integer,
        db.ForeignKey("students.student_id")
    )

    message = db.Column(
        db.Text,
        nullable=False
    )

    created_at = db.Column(db.DateTime)

    is_read = db.Column(
        db.Boolean,
        default=False
    )
