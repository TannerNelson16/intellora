from datetime import UTC, datetime

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import UniqueConstraint


db = SQLAlchemy()


def utcnow():
    return datetime.now(UTC)


class User(UserMixin, db.Model):
    __tablename__ = "users"

    user_id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    is_active_user = db.Column(db.Boolean, default=True, nullable=False)
    mqtt_enabled = db.Column(db.Boolean, default=False, nullable=False)
    mqtt_host = db.Column(db.String(255))
    mqtt_port = db.Column(db.Integer, default=1883)
    mqtt_username = db.Column(db.String(255))
    mqtt_password = db.Column(db.String(255))
    mqtt_topic_prefix = db.Column(db.String(255), default="intellora")
    mqtt_tls_enabled = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
    last_login_at = db.Column(db.DateTime(timezone=True))

    base_stations = db.relationship(
        "BaseStation",
        backref="owner",
        lazy=True,
        cascade="all, delete-orphan",
    )
    email_verification_tokens = db.relationship(
        "EmailVerificationToken",
        backref="user",
        lazy=True,
        cascade="all, delete-orphan",
    )
    station_adoption_tokens = db.relationship(
        "StationAdoptionToken",
        backref="user",
        lazy=True,
        cascade="all, delete-orphan",
    )

    def get_id(self):
        return str(self.user_id)

    @property
    def is_active(self):
        return self.is_active_user


class BaseStation(db.Model):
    __tablename__ = "base_stations"

    base_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    station_name = db.Column(db.String(120), nullable=False)
    station_key = db.Column(db.String(64), unique=True, nullable=False, index=True)
    adoption_state = db.Column(db.String(32), default="factory_new", nullable=False, index=True)
    firmware_version = db.Column(db.String(32))
    connectivity = db.Column(db.String(32), default="Pending", nullable=False)
    local_ip_address = db.Column(db.String(64))
    last_sync_at = db.Column(db.DateTime(timezone=True))
    mqtt_enabled = db.Column(db.Boolean, default=False, nullable=False)
    mqtt_use_account_settings = db.Column(db.Boolean, default=True, nullable=False)
    mqtt_host = db.Column(db.String(255))
    mqtt_port = db.Column(db.Integer, default=1883)
    mqtt_username = db.Column(db.String(255))
    mqtt_password = db.Column(db.String(255))
    mqtt_topic_prefix = db.Column(db.String(255), default="intellora")
    mqtt_tls_enabled = db.Column(db.Boolean, default=False, nullable=False)
    station_access_token_hash = db.Column(db.String(64), unique=True, index=True)
    last_seen_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    adoption_tokens = db.relationship(
        "StationAdoptionToken",
        backref="base_station",
        lazy=True,
        cascade="all, delete-orphan",
    )


class Sensor(db.Model):
    __tablename__ = "sensors"
    __table_args__ = (
        UniqueConstraint("base_id", "sensor_key", name="uq_sensors_base_sensor_key"),
    )

    sensor_id = db.Column(db.Integer, primary_key=True)
    base_id = db.Column(
        db.Integer,
        db.ForeignKey("base_stations.base_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sensor_key = db.Column(db.String(64), nullable=False, default="default", index=True)
    sensor_label = db.Column(db.String(120), nullable=False)
    sensor_type = db.Column(db.String(64), nullable=False)
    latest_value = db.Column(db.String(64))
    latest_unit = db.Column(db.String(16))
    signal_rssi = db.Column(db.Integer)
    last_reported_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)

    base_station = db.relationship(
        "BaseStation",
        backref=db.backref("sensors", lazy=True, cascade="all, delete-orphan"),
    )


class EmailVerificationToken(db.Model):
    __tablename__ = "email_verification_tokens"

    token_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token = db.Column(db.String(128), unique=True, nullable=False, index=True)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    used_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)


class StationAdoptionToken(db.Model):
    __tablename__ = "station_adoption_tokens"

    token_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    base_id = db.Column(
        db.Integer,
        db.ForeignKey("base_stations.base_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token_hash = db.Column(db.String(128), unique=True, nullable=False, index=True)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    consumed_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), default=utcnow, nullable=False)
