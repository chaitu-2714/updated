import hashlib
import secrets
from datetime import datetime, timedelta
import bcrypt
from database.connection import get_db
from database.models import User

class AuthService:
    @staticmethod
    def hash_password(password: str) -> str:
        """Hash plain text password using bcrypt."""
        salt = bcrypt.gensalt(12)
        return bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')

    @staticmethod
    def verify_password(plain_password: str, hashed_password: str) -> bool:
        """Verify plain password against hashed password."""
        return bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password.encode('utf-8'))

    @classmethod
    def signup(cls, email: str, password: str) -> dict:
        """
        Create a new user account with email and password.
        Returns result dict with status, message, and user info.
        """
        email = (email or "").strip().lower()
        if not email or not password or len(password) < 6:
            return {"status": "fail", "message": "Valid email and password (min 6 chars) required."}

        with get_db() as db:
            existing = db.query(User).filter_by(email=email).first()
            if existing:
                return {"status": "fail", "message": "User with this email already exists."}

            pwd_hash = cls.hash_password(password)
            user = User(
                email=email,
                password_hash=pwd_hash,
                balance=100000.0
            )
            db.add(user)
            db.commit()
            db.refresh(user)

            return {
                "status": "success",
                "message": "Account created successfully!",
                "user": {
                    "id": user.id,
                    "email": user.email,
                    "balance": user.balance
                }
            }

    @classmethod
    def login(cls, email: str, password: str) -> dict:
        """Authenticate user login."""
        email = (email or "").strip().lower()
        with get_db() as db:
            user = db.query(User).filter_by(email=email).first()
            if not user:
                return {"status": "fail", "message": "Incorrect email or password."}

            if not cls.verify_password(password, user.password_hash):
                return {"status": "fail", "message": "Incorrect email or password."}

            return {
                "status": "success",
                "message": "Login successful!",
                "user": {
                    "id": user.id,
                    "email": user.email,
                    "balance": user.balance
                }
            }

    @classmethod
    def request_password_reset(cls, email: str) -> dict:
        """Generate password reset token."""
        email = email.strip().lower()
        with get_db() as db:
            user = db.query(User).filter_by(email=email).first()
            if not user:
                return {"status": "fail", "message": "There is no user with that email address."}

            token = secrets.token_hex(16)
            token_hash = hashlib.sha256(token.encode('utf-8')).hexdigest()
            user.reset_token = token_hash
            user.reset_expiry = datetime.utcnow() + timedelta(minutes=10)
            db.commit()

            return {
                "status": "success",
                "message": f"Password reset token generated: {token}",
                "reset_token": token
            }

    @classmethod
    def reset_password(cls, reset_token: str, new_password: str) -> dict:
        """Reset password using token."""
        token_hash = hashlib.sha256(reset_token.strip().encode('utf-8')).hexdigest()
        with get_db() as db:
            user = db.query(User).filter_by(reset_token=token_hash).first()
            if not user or (user.reset_expiry and user.reset_expiry < datetime.utcnow()):
                return {"status": "fail", "message": "Token is invalid or has expired."}

            user.password_hash = cls.hash_password(new_password)
            user.reset_token = None
            user.reset_expiry = None
            db.commit()

            return {"status": "success", "message": "Password reset successful!"}

    @classmethod
    def change_password(cls, user_id: int, current_password: str, new_password: str) -> dict:
        """Change user password."""
        with get_db() as db:
            user = db.query(User).filter_by(id=user_id).first()
            if not user:
                return {"status": "fail", "message": "User not found."}

            if not cls.verify_password(current_password, user.password_hash):
                return {"status": "fail", "message": "Incorrect current password."}

            user.password_hash = cls.hash_password(new_password)
            db.commit()

            return {"status": "success", "message": "Password changed successfully."}
