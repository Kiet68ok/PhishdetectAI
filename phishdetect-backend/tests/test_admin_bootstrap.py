"""Bootstrap regressions use an in-memory database, never an application database."""
import unittest
from unittest.mock import AsyncMock, Mock, patch

from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.main import _ensure_admin_account
from app.models.enums import UserRole, UserStatus
from app.models.user import User


class AdminBootstrapTests(unittest.IsolatedAsyncioTestCase):
    async def test_email_and_username_owned_by_different_users_does_not_crash_or_promote(self):
        engine = create_engine("sqlite:///:memory:")
        self.addCleanup(engine.dispose)
        User.__table__.create(engine)
        with Session(engine) as session:
            session.add_all([
                User(email="seed-fixture@example.com", username="ordinary", password_hash=None,
                     role=UserRole.user, status=UserStatus.active),
                User(email="other-fixture@example.com", username="admin", password_hash=None,
                     role=UserRole.user, status=UserStatus.active),
            ])
            session.commit()
            database = Mock()
            database.execute = AsyncMock(side_effect=lambda query: session.execute(query))
            database.commit = AsyncMock()
            context = AsyncMock()
            context.__aenter__.return_value = database
            with patch("app.main.AsyncSessionLocal", return_value=context), \
                 patch.object(settings, "ADMIN_EMAIL", "seed-fixture@example.com"), \
                 patch.object(settings, "ADMIN_PASSWORD", "FixtureSeed123!"):
                await _ensure_admin_account()
            database.add.assert_not_called()
            database.commit.assert_not_awaited()
            self.assertTrue(all(user.role == UserRole.user for user in session.query(User)))

    async def test_fresh_schema_enforces_case_insensitive_username_uniqueness(self):
        engine = create_engine("sqlite:///:memory:")
        self.addCleanup(engine.dispose)
        User.__table__.create(engine)
        with Session(engine) as session:
            session.add(User(email="first@example.com", username="SameName", password_hash=None))
            session.commit()
            session.add(User(email="second@example.com", username="samename", password_hash=None))
            with self.assertRaises(IntegrityError):
                session.commit()
            session.rollback()
