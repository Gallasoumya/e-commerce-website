import sys

from sqlalchemy import select

from app.database import SessionLocal
from app.models import Role, User


def make_admin(email: str) -> None:
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email.lower()))
        if user is None:
            print("No user with that email. Register first.")
            return
        user.role = Role.ADMIN
        db.commit()
        print(f"{user.email} is now an admin")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python -m app.make_admin <email>")
    else:
        make_admin(sys.argv[1])