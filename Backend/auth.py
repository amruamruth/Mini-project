
from functools import wraps

from flask import Blueprint, request, jsonify, session, redirect, url_for, g
from werkzeug.security import check_password_hash

from config import db
from models import User, Teacher, Parent

auth_bp = Blueprint("auth", __name__)


def _is_api_request():
    return request.path.startswith("/api/") or request.accept_mimetypes.best == "application/json"


def login_required(role=None):
    allowed_roles = None
    if role is not None:
        allowed_roles = {role} if isinstance(role, str) else set(role)

    def decorator(function):
        @wraps(function)
        def wrapper(*args, **kwargs):

            user_id = session.get("user_id")

            if not user_id:
                if _is_api_request():
                    return jsonify({
                        "status": "error",
                        "message": "Please login first."
                    }), 401
                return redirect(url_for("home"))

            user = User.query.filter_by(
                user_id=user_id,
                is_active=True
            ).first()

            if not user:
                session.clear()
                if _is_api_request():
                    return jsonify({
                        "status": "error",
                        "message": "Invalid or inactive account."
                    }), 401
                return redirect(url_for("home"))

            if allowed_roles and user.role not in allowed_roles:
                if _is_api_request():
                    return jsonify({
                        "status": "error",
                        "message": "Access denied."
                    }), 403
                return "Access denied.", 403

            g.current_user = user
            return function(*args, **kwargs)

        return wrapper
    return decorator


@auth_bp.route("/login", methods=["POST"])
def login():

    data = request.get_json(silent=True) or {}

    username = data.get("username", "")
    password = data.get("password", "")

    if not isinstance(username, str) or not isinstance(password, str):
        return jsonify({
            "status": "error",
            "message": "Invalid username or password format."
        }), 400

    username = username.strip()

    if not username or not password:
        return jsonify({
            "status": "error",
            "message": "Username and password are required."
        }), 400

    user = User.query.filter_by(
        username=username,
        is_active=True
    ).first()

    if not user or not check_password_hash(
        user.password_hash, password
    ):
        return jsonify({
            "status": "error",
            "message": "Invalid username or password."
        }), 401

    session.clear()
    session["user_id"] = user.user_id
    session["role"] = user.role

    return jsonify({
        "status": "success",
        "message": "Login successful.",
        "role": user.role,
        "username": user.username
    }), 200


@auth_bp.route("/logout", methods=["POST"])
def logout():

    session.clear()

    return jsonify({
        "status": "success",
        "message": "Logged out successfully."
    }), 200


@auth_bp.route("/me", methods=["GET"])
@login_required()
def current_user():

    user = db.session.get(User, session["user_id"])
    display_name = user.username

    if user.role == "Teacher":
        teacher = Teacher.query.filter_by(user_id=user.user_id).first()
        if teacher:
            display_name = teacher.teacher_name
    elif user.role == "Parent":
        parent = Parent.query.filter_by(user_id=user.user_id).first()
        if parent:
            display_name = parent.parent_name

    return jsonify({
        "status": "success",
        "user_id": user.user_id,
        "username": user.username,
        "role": user.role,
        "display_name": display_name
    }), 200
