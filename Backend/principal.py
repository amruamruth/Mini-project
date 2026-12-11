
from werkzeug.security import generate_password_hash

from app import app
from config import db
from models import User

with app.app_context():

    username = "principal"
    password = "Principal@123"

    existing_user = User.query.filter_by(
        username=username
    ).first()

    if existing_user:
        print("Principal account already exists.")
    else:
        principal = User(
            username=username,
            password_hash=generate_password_hash(password),
            role="Principal",
            is_active=True
        )

        db.session.add(principal)
        db.session.commit()

        print("Principal account created successfully!")
        print("Username:", username)
        print("Password:", password)
