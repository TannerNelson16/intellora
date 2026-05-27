import os
import unittest
from datetime import UTC, datetime, timedelta

os.environ["FLASK_ENV"] = "development"
os.environ["SECRET_KEY"] = "test-secret"

TEST_DB_PATH = "/tmp/intellora-test-suite.db"
if os.path.exists(TEST_DB_PATH):
    os.unlink(TEST_DB_PATH)
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH}"

from app import app, bcrypt  # noqa: E402
from models import BaseStation, EmailVerificationToken, Sensor, User, db  # noqa: E402


class AccountDeletionTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.config["TESTING"] = True

    @classmethod
    def tearDownClass(cls):
        pass

    def setUp(self):
        with app.app_context():
            db.session.remove()
            db.drop_all()
            db.create_all()

            self.user = User(
                username="deleteme",
                email="delete@example.com",
                password_hash=bcrypt.generate_password_hash("VeryStrongPass123").decode("utf-8"),
            )
            db.session.add(self.user)
            db.session.flush()

            station = BaseStation(
                user_id=self.user.user_id,
                station_name="Station A",
                station_key="station-key-123",
                connectivity="Online",
            )
            db.session.add(station)
            db.session.flush()

            db.session.add(
                Sensor(
                    base_id=station.base_id,
                    sensor_label="Temp",
                    sensor_type="Temperature",
                    latest_value="72",
                    latest_unit="F",
                )
            )
            db.session.add(
                EmailVerificationToken(
                    user_id=self.user.user_id,
                    token="verification-token",
                    expires_at=datetime.now(UTC) + timedelta(hours=1),
                    used_at=datetime.now(UTC),
                )
            )
            db.session.commit()
            self.user_id = self.user.user_id

        self.client = app.test_client()
        with self.client.session_transaction() as session:
            session["_user_id"] = str(self.user_id)
            session["_fresh"] = True
            session["_csrf_token"] = "csrf-token"

    def tearDown(self):
        with app.app_context():
            db.session.remove()

    def test_delete_account_removes_user_and_owned_records(self):
        response = self.client.post(
            "/account/delete",
            data={
                "csrf_token": "csrf-token",
                "password": "VeryStrongPass123",
                "confirmation": "DELETE",
            },
            follow_redirects=False,
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/")

        with app.app_context():
            self.assertIsNone(db.session.get(User, self.user_id))
            self.assertEqual(BaseStation.query.count(), 0)
            self.assertEqual(Sensor.query.count(), 0)
            self.assertEqual(EmailVerificationToken.query.count(), 0)

        with self.client.session_transaction() as session:
            self.assertNotIn("_user_id", session)
            self.assertNotIn("_csrf_token", session)

    def test_delete_account_rejects_incorrect_password(self):
        response = self.client.post(
            "/account/delete",
            data={
                "csrf_token": "csrf-token",
                "password": "wrong-password",
                "confirmation": "DELETE",
            },
            follow_redirects=False,
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/settings")

        with app.app_context():
            self.assertIsNotNone(db.session.get(User, self.user_id))
            self.assertEqual(BaseStation.query.count(), 1)
            self.assertEqual(Sensor.query.count(), 1)
            self.assertEqual(EmailVerificationToken.query.count(), 1)

    def test_delete_account_requires_delete_confirmation(self):
        response = self.client.post(
            "/account/delete",
            data={
                "csrf_token": "csrf-token",
                "password": "VeryStrongPass123",
                "confirmation": "delete",
            },
            follow_redirects=False,
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/settings")

        with app.app_context():
            self.assertIsNotNone(db.session.get(User, self.user_id))
            self.assertEqual(BaseStation.query.count(), 1)
            self.assertEqual(Sensor.query.count(), 1)
            self.assertEqual(EmailVerificationToken.query.count(), 1)

    def test_dashboard_links_to_settings_page(self):
        response = self.client.get("/dashboard")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'href="/settings"', response.data)

    def test_settings_page_uses_delete_account_endpoint_for_form_action(self):
        response = self.client.get("/settings")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'action="/account/delete"', response.data)


if __name__ == "__main__":
    unittest.main()
