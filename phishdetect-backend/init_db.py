"""Run once to create all tables and (optionally) seed an admin account.

Usage:
    python init_db.py
    python init_db.py --seed-admin admin@phishdetect.ai AdminPass123!
"""

import asyncio
import sys

from app.core.database import AsyncSessionLocal, init_db
from app.core.security import hash_password
from app.models.enums import UserRole, UserStatus
from app.models.user import User


async def seed_admin(email: str, password: str) -> None:
    async with AsyncSessionLocal() as db:
        user = User(
            email=email,
            username="admin",
            password_hash=hash_password(password),
            role=UserRole.admin,
            status=UserStatus.active,
        )
        db.add(user)
        await db.commit()
        print(f"Seeded admin user: {email}")


async def main() -> None:
    print("Creating tables...")
    await init_db()
    print("Done.")

    if len(sys.argv) == 4 and sys.argv[1] == "--seed-admin":
        await seed_admin(sys.argv[2], sys.argv[3])


if __name__ == "__main__":
    asyncio.run(main())
