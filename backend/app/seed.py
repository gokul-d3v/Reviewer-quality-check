"""Create/refresh the admin user: python -m app.seed"""
from app.core.config import settings
from app.core.db import SessionLocal
from app.core.security import hash_password
from app.models import Role, User


def main():
    db = SessionLocal()
    u = db.query(User).filter(User.email == settings.admin_email.lower()).first()
    if u:
        print(f"Admin {u.email} already exists")
    else:
        db.add(User(email=settings.admin_email.lower(), full_name="Administrator",
                    password_hash=hash_password(settings.admin_password), role=Role.ADMIN))
        db.commit()
        print(f"Created admin {settings.admin_email}")
    db.close()


if __name__ == "__main__":
    main()
