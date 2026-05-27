import os
import unittest
from datetime import UTC, datetime, timedelta

os.environ["FLASK_ENV"] = "development"
os.environ["SECRET_KEY"] = "test-secret"

TEST_DB_PATH = "/tmp/intellora-test-suite.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH}"

from app import app, bcrypt  # noqa: E402
from models import BaseStation, EmailVerificationToken, Sensor, User, db  # noqa: E402


class StationManagementTestCase(unittest.TestCase):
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
                username="stationowner",
                email="stationowner@example.com",
                password_hash=bcrypt.generate_password_hash("VeryStrongPass123").decode("utf-8"),
                mqtt_enabled=True,
                mqtt_host="mqtt.example.local",
                mqtt_port=1883,
                mqtt_topic_prefix="intellora/home",
            )
            db.session.add(self.user)
            db.session.flush()
            db.session.add(
                EmailVerificationToken(
                    user_id=self.user.user_id,
                    token="verified-token",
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

    def test_create_station_and_complete_adoption_and_sync(self):
        create_response = self.client.post(
            "/stations/create",
            data={"csrf_token": "csrf-token", "station_name": "Lab Gateway"},
            follow_redirects=False,
        )
        self.assertEqual(create_response.status_code, 302)
        self.assertEqual(create_response.headers["Location"], "/dashboard")

        with self.client.session_transaction() as session:
            adoption_token = session["latest_station_adoption"]["token"]

        adopt_response = self.client.post(
            "/api/stations/adopt",
            json={
                "adoption_token": adoption_token,
                "station_name": "Lab Gateway",
                "firmware_version": "0.2.0",
                "local_ip_address": "192.168.10.55",
            },
        )
        self.assertEqual(adopt_response.status_code, 200)
        adopt_payload = adopt_response.get_json()
        self.assertIn("station_access_token", adopt_payload)
        self.assertEqual(adopt_payload["base_station"]["adoption_state"], "adopted")

        sync_response = self.client.post(
            "/api/stations/sync",
            headers={"Authorization": f"Bearer {adopt_payload['station_access_token']}"},
            json={
                "firmware_version": "0.2.1",
                "local_ip_address": "192.168.10.55",
                "connectivity": "Online",
                "sensors": [
                    {
                        "sensor_key": "temp-01",
                        "sensor_label": "Living Room Temperature",
                        "sensor_type": "Temperature",
                        "latest_value": "71.2",
                        "latest_unit": "F",
                        "signal_rssi": -68,
                    }
                ],
            },
        )
        self.assertEqual(sync_response.status_code, 200)
        sync_payload = sync_response.get_json()
        self.assertEqual(sync_payload["status"], "ok")
        self.assertEqual(len(sync_payload["sensors"]), 1)

        with app.app_context():
            station = BaseStation.query.filter_by(station_name="Lab Gateway").first()
            self.assertIsNotNone(station)
            self.assertEqual(station.local_ip_address, "192.168.10.55")
            self.assertEqual(station.adoption_state, "adopted")
            self.assertEqual(Sensor.query.filter_by(base_id=station.base_id, sensor_key="temp-01").count(), 1)

    def test_account_mqtt_settings_can_be_saved(self):
        response = self.client.post(
            "/settings/mqtt",
            data={
                "csrf_token": "csrf-token",
                "mqtt_enabled": "1",
                "mqtt_host": "ha.local",
                "mqtt_port": "8883",
                "mqtt_username": "ha-user",
                "mqtt_password": "ha-pass",
                "mqtt_topic_prefix": "intellora/house",
                "mqtt_tls_enabled": "1",
            },
            follow_redirects=False,
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/settings")

        with app.app_context():
            user = db.session.get(User, self.user_id)
            self.assertEqual(user.mqtt_host, "ha.local")
            self.assertEqual(user.mqtt_port, 8883)
            self.assertTrue(user.mqtt_tls_enabled)


if __name__ == "__main__":
    unittest.main()
