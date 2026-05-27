import fcntl
import hashlib
import json
import os
import re
import secrets
import smtplib
import ssl
import threading
import time
from datetime import UTC, datetime
from datetime import timedelta
from email.message import EmailMessage
from urllib.parse import urlsplit
from sqlalchemy.exc import SQLAlchemyError

from dotenv import load_dotenv
from flask import Flask, abort, flash, jsonify, redirect, render_template, request, session, url_for
from flask_bcrypt import Bcrypt
from flask_login import LoginManager, current_user, login_required, login_user, logout_user
from werkzeug.middleware.proxy_fix import ProxyFix

from models import BaseStation, EmailVerificationToken, Sensor, StationAdoptionToken, User, db


def load_environment():
    env_file = os.getenv("INTELLORA_ENV_FILE")
    if env_file:
        load_dotenv(env_file, override=False)
        return
    default_prod_env = "/home/nelsonserver/.config/intellora/intellora.env"
    if os.path.exists(default_prod_env):
        load_dotenv(default_prod_env, override=False)
        return
    if os.getenv("FLASK_ENV", "production").lower() != "production":
        load_dotenv()


load_environment()


app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "change-this-secret")
app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv(
    "DATABASE_URL",
    "mysql+pymysql://intellora_user:change-this-password@localhost/intellora",
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["ENVIRONMENT"] = os.getenv("FLASK_ENV", "production")
app.config["ENABLE_DEMO_ACCOUNT"] = os.getenv("ENABLE_DEMO_ACCOUNT", "false").lower() == "true"
app.config["SESSION_COOKIE_SECURE"] = os.getenv("SESSION_COOKIE_SECURE", "true").lower() == "true"
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = os.getenv("SESSION_COOKIE_SAMESITE", "Lax")
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=12)
app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024
app.config["WTF_CSRF_TIME_LIMIT"] = 3600
app.config["EMAIL_VERIFICATION_TTL_HOURS"] = int(os.getenv("EMAIL_VERIFICATION_TTL_HOURS", "24"))
app.config["STATION_ADOPTION_TTL_MINUTES"] = int(os.getenv("STATION_ADOPTION_TTL_MINUTES", "15"))
app.config["SMTP_HOST"] = os.getenv("SMTP_HOST", "mail.intellidwell.net")
app.config["SMTP_PORT"] = int(os.getenv("SMTP_PORT", "587"))
app.config["SMTP_USERNAME"] = os.getenv("SMTP_USERNAME", "")
app.config["SMTP_PASSWORD"] = os.getenv("SMTP_PASSWORD", "")
app.config["SMTP_USE_TLS"] = os.getenv("SMTP_USE_TLS", "true").lower() == "true"
app.config["MAIL_FROM"] = os.getenv("MAIL_FROM", app.config["SMTP_USERNAME"])
app.config["PUBLIC_BASE_URL"] = os.getenv(
    "PUBLIC_BASE_URL",
    "https://intellora.net" if app.config["ENVIRONMENT"].lower() == "production" else "",
).rstrip("/")

if app.config["PUBLIC_BASE_URL"]:
    parsed_public_base = urlsplit(app.config["PUBLIC_BASE_URL"])
    if parsed_public_base.scheme:
        app.config["PREFERRED_URL_SCHEME"] = parsed_public_base.scheme

app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
app.config["DATABASE_READY"] = False
app.config["DATABASE_ERROR"] = None

db.init_app(app)
bcrypt = Bcrypt(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"
login_manager.login_message_category = "info"
login_manager.session_protection = "strong"

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")
AUTH_RATE_LIMITS = {
    "login": (10, 15 * 60),
    "register": (5, 60 * 60),
    "resend_verification": (5, 60 * 60),
}
AUTH_RATE_LIMIT_STORE = "/tmp/intellora-auth-rate-limits.json"
auth_attempts_lock = threading.Lock()


@login_manager.user_loader
def load_user(user_id):
    if not app.config["DATABASE_READY"]:
        return None
    try:
        user = db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None
    if not user or not user.is_active_user:
        return None
    return user


def is_production():
    return app.config["ENVIRONMENT"].lower() == "production"


def client_ip():
    return request.headers.get("X-Forwarded-For", request.remote_addr or "unknown").split(",")[0].strip()


def normalize_email(value):
    return value.strip().lower()


def hash_verification_token(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_secret(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def as_utc(value):
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def get_csrf_token():
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def validate_csrf():
    expected = session.get("_csrf_token")
    supplied = request.form.get("csrf_token", "")
    if not expected or not secrets.compare_digest(expected, supplied):
        abort(400)


def parse_bool(value, default=False):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def form_bool(name, default=False):
    values = request.form.getlist(name)
    if not values:
        return default
    return parse_bool(values[-1], default=default)


def effective_mqtt_settings(user, station):
    if station and not station.mqtt_use_account_settings:
        return {
            "source": "station",
            "enabled": station.mqtt_enabled,
            "host": station.mqtt_host or "",
            "port": station.mqtt_port or 1883,
            "username": station.mqtt_username or "",
            "password": station.mqtt_password or "",
            "topic_prefix": station.mqtt_topic_prefix or "intellora",
            "tls_enabled": station.mqtt_tls_enabled,
        }
    return {
        "source": "account",
        "enabled": user.mqtt_enabled,
        "host": user.mqtt_host or "",
        "port": user.mqtt_port or 1883,
        "username": user.mqtt_username or "",
        "password": user.mqtt_password or "",
        "topic_prefix": user.mqtt_topic_prefix or "intellora",
        "tls_enabled": user.mqtt_tls_enabled,
    }


def create_station_adoption(user, station_name):
    station = BaseStation(
        user_id=user.user_id,
        station_name=station_name,
        station_key=secrets.token_hex(16),
        adoption_state="provisioning",
        connectivity="Provisioning",
        mqtt_use_account_settings=True,
    )
    db.session.add(station)
    db.session.flush()

    raw_token = secrets.token_urlsafe(24)
    adoption = StationAdoptionToken(
        user_id=user.user_id,
        base_id=station.base_id,
        token_hash=hash_secret(raw_token),
        expires_at=datetime.now(UTC) + timedelta(minutes=app.config["STATION_ADOPTION_TTL_MINUTES"]),
    )
    db.session.add(adoption)
    db.session.commit()
    adoption.raw_token = raw_token
    return station, adoption


def issue_station_access_token(station):
    raw_token = secrets.token_urlsafe(32)
    station.station_access_token_hash = hash_secret(raw_token)
    station.adoption_state = "adopted"
    station.connectivity = "Online"
    station.last_seen_at = datetime.now(UTC)
    db.session.commit()
    return raw_token


def station_from_bearer_token():
    authorization = request.headers.get("Authorization", "")
    token = ""
    if authorization.startswith("Bearer "):
        token = authorization[7:].strip()
    elif request.headers.get("X-Station-Token"):
        token = request.headers.get("X-Station-Token", "").strip()
    if not token:
        return None
    return BaseStation.query.filter_by(station_access_token_hash=hash_secret(token)).first()


def station_payload_summary(station):
    mqtt = effective_mqtt_settings(station.owner, station)
    return {
        "base_id": station.base_id,
        "station_name": station.station_name,
        "station_key": station.station_key,
        "adoption_state": station.adoption_state,
        "firmware_version": station.firmware_version,
        "connectivity": station.connectivity,
        "local_ip_address": station.local_ip_address,
        "last_seen_at": as_utc(station.last_seen_at).isoformat() if station.last_seen_at else None,
        "last_sync_at": as_utc(station.last_sync_at).isoformat() if station.last_sync_at else None,
        "mqtt": mqtt,
        "sensor_count": len(station.sensors),
    }


def upsert_station_sensors(station, sensor_payloads):
    now = datetime.now(UTC)
    for sensor_payload in sensor_payloads:
        sensor_key = str(sensor_payload.get("sensor_key") or sensor_payload.get("node_id") or "").strip()
        sensor_label = str(sensor_payload.get("sensor_label") or sensor_payload.get("label") or sensor_key).strip()
        sensor_type = str(sensor_payload.get("sensor_type") or sensor_payload.get("type") or "Unknown").strip()
        if not sensor_key or not sensor_label:
            continue

        sensor = Sensor.query.filter_by(base_id=station.base_id, sensor_key=sensor_key).first()
        if not sensor:
            sensor = Sensor(
                base_id=station.base_id,
                sensor_key=sensor_key,
                sensor_label=sensor_label,
                sensor_type=sensor_type,
            )
            db.session.add(sensor)

        sensor.sensor_label = sensor_label
        sensor.sensor_type = sensor_type
        sensor.latest_value = str(sensor_payload.get("latest_value", sensor.latest_value or "")).strip() or None
        sensor.latest_unit = str(sensor_payload.get("latest_unit", sensor.latest_unit or "")).strip() or None
        sensor.signal_rssi = sensor_payload.get("signal_rssi")
        sensor.last_reported_at = now


def check_rate_limit(bucket):
    limit, window = AUTH_RATE_LIMITS[bucket]
    key = f"{bucket}:{client_ip()}"
    now = time.time()
    with auth_attempts_lock:
        os.makedirs(os.path.dirname(AUTH_RATE_LIMIT_STORE), exist_ok=True)
        with open(AUTH_RATE_LIMIT_STORE, "a+", encoding="utf-8") as store_file:
            fcntl.flock(store_file, fcntl.LOCK_EX)
            store_file.seek(0)
            raw = store_file.read().strip()
            try:
                attempts_by_key = json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                attempts_by_key = {}

            attempts = [
                attempt
                for attempt in attempts_by_key.get(key, [])
                if isinstance(attempt, (int, float)) and now - attempt <= window
            ]
            if len(attempts) >= limit:
                attempts_by_key[key] = attempts
                store_file.seek(0)
                store_file.truncate()
                json.dump(attempts_by_key, store_file)
                store_file.flush()
                os.fsync(store_file.fileno())
                return False

            attempts.append(now)
            attempts_by_key[key] = attempts

            # Drop stale buckets so the file does not grow unbounded.
            max_window = max(window_size for _, window_size in AUTH_RATE_LIMITS.values())
            attempts_by_key = {
                attempt_key: [
                    attempt
                    for attempt in attempt_values
                    if isinstance(attempt, (int, float)) and now - attempt <= max_window
                ]
                for attempt_key, attempt_values in attempts_by_key.items()
            }
            attempts_by_key = {
                attempt_key: attempt_values
                for attempt_key, attempt_values in attempts_by_key.items()
                if attempt_values
            }

            store_file.seek(0)
            store_file.truncate()
            json.dump(attempts_by_key, store_file)
            store_file.flush()
            os.fsync(store_file.fileno())
            return True
    return True


def disable_demo_account():
    demo_user = User.query.filter_by(username="demo").first()
    if demo_user and demo_user.is_active_user:
        demo_user.is_active_user = False
        db.session.commit()


def user_email_verified(user):
    return (
        EmailVerificationToken.query.filter_by(user_id=user.user_id)
        .filter(EmailVerificationToken.used_at.isnot(None))
        .first()
        is not None
    )


def delete_expired_verification_tokens(user):
    now = datetime.now(UTC)
    for token in EmailVerificationToken.query.filter_by(user_id=user.user_id, used_at=None).all():
        if as_utc(token.expires_at) < now:
            db.session.delete(token)


def issue_verification_token(user):
    delete_expired_verification_tokens(user)
    EmailVerificationToken.query.filter_by(user_id=user.user_id, used_at=None).delete(synchronize_session=False)
    raw_token = secrets.token_urlsafe(32)
    verification = EmailVerificationToken(
        user_id=user.user_id,
        token=hash_verification_token(raw_token),
        expires_at=datetime.now(UTC) + timedelta(hours=app.config["EMAIL_VERIFICATION_TTL_HOURS"]),
    )
    db.session.add(verification)
    db.session.commit()
    verification.raw_token = raw_token
    return verification


def verification_link(token):
    relative_url = urlsplit(url_for("verify_email", token=token)).path
    if app.config["PUBLIC_BASE_URL"]:
        return f"{app.config['PUBLIC_BASE_URL']}{relative_url}"
    return url_for("verify_email", token=token, _external=True)


def send_verification_email(user, verification):
    if not app.config["SMTP_USERNAME"] or not app.config["SMTP_PASSWORD"] or not app.config["MAIL_FROM"]:
        raise RuntimeError("SMTP configuration is incomplete")

    verify_url = verification_link(verification.raw_token)
    message = EmailMessage()
    message["Subject"] = "Verify your Intellora account"
    message["From"] = app.config["MAIL_FROM"]
    message["To"] = user.email
    message.set_content(
        "\n".join(
            [
                f"Hi {user.username},",
                "",
                "Welcome to Intellora.",
                "Verify your email address to activate your account:",
                verify_url,
                "",
                f"This link expires in {app.config['EMAIL_VERIFICATION_TTL_HOURS']} hours.",
                "",
                "If you did not create this account, you can ignore this email.",
            ]
        )
    )
    message.add_alternative(
        f"""\
<!doctype html>
<html lang="en">
  <body style="margin:0;padding:0;background:#090611;color:#f4edff;font-family:'Trebuchet MS','Segoe UI',sans-serif;">
    <div style="max-width:640px;margin:0 auto;padding:32px 20px;">
      <div style="background:rgba(30,19,53,0.96);border:1px solid rgba(201,174,255,0.16);border-radius:24px;padding:32px;box-shadow:0 24px 70px rgba(3,0,14,0.48);">
        <div style="display:flex;align-items:center;gap:14px;margin-bottom:24px;">
          <div style="display:grid;place-items:center;width:48px;height:48px;border-radius:16px;background:linear-gradient(135deg,#9f5cff,#5a34ff);color:#fff;font-weight:700;letter-spacing:.08em;">IO</div>
          <div>
            <div style="font-size:1.15rem;font-weight:700;">Intellora</div>
            <div style="color:#b9aacd;font-size:.82rem;">LoRa Sensor Command</div>
          </div>
        </div>
        <p style="margin:0 0 12px;color:#c38fff;letter-spacing:.12em;text-transform:uppercase;font-size:.78rem;font-weight:700;">Verify Your Email</p>
        <h1 style="margin:0 0 16px;line-height:1.05;font-size:2.2rem;">Finish setting up your Intellora account.</h1>
        <p style="margin:0 0 18px;color:#b9aacd;line-height:1.7;">Hi {user.username}, confirm your email address to activate your operator login and open the dashboard.</p>
        <p style="margin:24px 0;">
          <a href="{verify_url}" style="display:inline-block;min-height:46px;line-height:46px;padding:0 18px;border-radius:14px;font-weight:700;color:#fff;text-decoration:none;background:linear-gradient(135deg,#9f5cff,#673bff);box-shadow:0 18px 32px rgba(110,58,220,0.35);">Verify Email</a>
        </p>
        <p style="margin:0 0 12px;color:#b9aacd;line-height:1.7;">This link expires in {app.config["EMAIL_VERIFICATION_TTL_HOURS"]} hours.</p>
        <p style="margin:0;color:#b9aacd;line-height:1.7;">If the button does not work, copy and paste this URL into your browser:</p>
        <p style="word-break:break-all;"><a href="{verify_url}" style="color:#c38fff;">{verify_url}</a></p>
      </div>
    </div>
  </body>
</html>
""",
        subtype="html",
    )

    with smtplib.SMTP(app.config["SMTP_HOST"], app.config["SMTP_PORT"], timeout=20) as server:
        if app.config["SMTP_USE_TLS"]:
            server.starttls(context=ssl.create_default_context())
        server.login(app.config["SMTP_USERNAME"], app.config["SMTP_PASSWORD"])
        server.send_message(message)


def queue_verification_for_user(user):
    verification = issue_verification_token(user)
    send_verification_email(user, verification)
    session["pending_verification_user_id"] = user.user_id


def pending_verification_user():
    user_id = session.get("pending_verification_user_id")
    if not user_id:
        return None
    return db.session.get(User, int(user_id))


def require_verified_user():
    if user_email_verified(current_user):
        return
    session["pending_verification_user_id"] = current_user.user_id
    flash("Verify your email address to access the dashboard.", "info")
    return redirect(url_for("verification_pending"))


def delete_user_account(user):
    # Use ORM cascades so deletion remains correct even if the live database
    # constraints do not fully match the current model definitions.
    db.session.delete(user)
    db.session.commit()


def ensure_database_ready():
    if app.config["DATABASE_READY"]:
        return True

    lock_path = "/tmp/intellora-db-init.lock"
    with open(lock_path, "w", encoding="utf-8") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        if app.config["DATABASE_READY"]:
            return True

        try:
            db.create_all()
            if app.config["ENABLE_DEMO_ACCOUNT"]:
                demo_user = User.query.filter_by(username="demo").first()
                if not demo_user:
                    db.session.add(
                        User(
                            username="demo",
                            email="demo@intellora.local",
                            password_hash=bcrypt.generate_password_hash("demo1234").decode("utf-8"),
                        )
                    )
                    db.session.commit()
                seed_demo_data()
            else:
                disable_demo_account()
            app.config["DATABASE_READY"] = True
            app.config["DATABASE_ERROR"] = None
            return True
        except SQLAlchemyError as exc:
            db.session.rollback()
            app.logger.exception("Database initialization failed")
            app.config["DATABASE_READY"] = False
            app.config["DATABASE_ERROR"] = str(exc)
            return False


def require_database():
    if ensure_database_ready():
        return
    abort(503)


def seed_demo_data():
    if BaseStation.query.first():
        return

    user = User.query.filter_by(username="demo").first()
    if not user:
        return

    station = BaseStation(
        user_id=user.user_id,
        station_name="Warehouse Gateway",
        station_key=secrets.token_hex(16),
        adoption_state="adopted",
        firmware_version="0.1.0",
        connectivity="Online",
        local_ip_address="192.168.1.44",
        last_seen_at=datetime.now(UTC),
        last_sync_at=datetime.now(UTC),
    )
    db.session.add(station)
    db.session.flush()

    sensors = [
        Sensor(
            base_id=station.base_id,
            sensor_key="north-dock-temp",
            sensor_label="North Dock Temp",
            sensor_type="Temperature",
            latest_value="68.4",
            latest_unit="F",
            signal_rssi=-71,
            last_reported_at=datetime.now(UTC),
        ),
        Sensor(
            base_id=station.base_id,
            sensor_key="pump-pressure",
            sensor_label="Pump Pressure",
            sensor_type="Pressure",
            latest_value="42.1",
            latest_unit="psi",
            signal_rssi=-66,
            last_reported_at=datetime.now(UTC),
        ),
        Sensor(
            base_id=station.base_id,
            sensor_key="tank-level",
            sensor_label="Tank Level",
            sensor_type="Level",
            latest_value="83",
            latest_unit="%",
            signal_rssi=-74,
            last_reported_at=datetime.now(UTC),
        ),
    ]
    db.session.add_all(sensors)
    db.session.commit()

with app.app_context():
    ensure_database_ready()


@app.context_processor
def inject_now():
    return {
        "now": datetime.now(UTC),
        "csrf_token": get_csrf_token,
        "demo_account_enabled": app.config["ENABLE_DEMO_ACCOUNT"],
    }


@app.before_request
def security_controls():
    csrf_exempt_endpoints = {"station_adopt_api", "station_sync_api"}
    if request.method == "POST" and request.endpoint not in csrf_exempt_endpoints:
        validate_csrf()
    endpoint_bucket = {
        "login": "login",
        "register": "register",
        "resend_verification": "resend_verification",
    }.get(request.endpoint)
    if endpoint_bucket and request.method == "POST":
        if not check_rate_limit(endpoint_bucket):
            abort(429)
    session.permanent = True


@app.after_request
def set_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "style-src 'self'; "
        "img-src 'self' data:; "
        "font-src 'self'; "
        "script-src 'self'; "
        "base-uri 'self'; "
        "form-action 'self'; "
        "frame-ancestors 'none'"
    )
    if request.is_secure:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains; preload"
    return response


@app.errorhandler(400)
def bad_request(_error):
    return {"error": "bad_request"}, 400


@app.errorhandler(429)
def too_many_requests(_error):
    return {"error": "rate_limited"}, 429


@app.route("/")
def home():
    highlights = [
        {
            "value": "LoRa",
            "label": "Long-range telemetry for remote assets and sensor clusters.",
        },
        {
            "value": "MySQL",
            "label": "Structured account, station, and audit data on the server.",
        },
        {
            "value": "Web Ops",
            "label": "Operator dashboard for fleet health, alerts, and provisioning.",
        },
    ]
    return render_template("index.html", highlights=highlights)


@app.route("/healthz")
def health():
    status_code = 200 if ensure_database_ready() else 503
    payload = {
        "status": "ok" if status_code == 200 else "degraded",
        "service": "intellora",
        "database_ready": app.config["DATABASE_READY"],
    }
    if app.config["DATABASE_ERROR"] and not is_production():
        payload["database_error"] = app.config["DATABASE_ERROR"]
    return payload, status_code


@app.route("/register", methods=["GET", "POST"])
def register():
    require_database()
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = normalize_email(request.form.get("email", ""))
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not username or not email or not password:
            flash("Username, email, and password are required.", "error")
        elif not USERNAME_PATTERN.fullmatch(username):
            flash("Username must be 3-32 characters and use letters, numbers, dots, underscores, or dashes.", "error")
        elif len(email) > 255:
            flash("Email address is too long.", "error")
        elif password != confirm_password:
            flash("Passwords do not match.", "error")
        elif len(password) < 12:
            flash("Password must be at least 12 characters.", "error")
        elif User.query.filter_by(username=username).first():
            flash("That username is already in use.", "error")
        elif User.query.filter_by(email=email).first():
            flash("That email is already registered.", "error")
        else:
            user = User(
                username=username,
                email=email,
                password_hash=bcrypt.generate_password_hash(password).decode("utf-8"),
            )
            db.session.add(user)
            db.session.commit()
            try:
                queue_verification_for_user(user)
                flash("Account created. Check your inbox for a verification link.", "success")
            except Exception:
                app.logger.exception("Failed to send verification email")
                flash("Account created, but we could not send the verification email yet. Try resending it.", "error")
                session["pending_verification_user_id"] = user.user_id
            return redirect(url_for("verification_pending"))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    require_database()
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "")
        user = User.query.filter(
            (User.username == identifier) | (User.email == identifier.lower())
        ).first()

        if not user or not bcrypt.check_password_hash(user.password_hash, password):
            flash("Invalid login credentials.", "error")
        elif not user.is_active_user:
            flash("This account is disabled.", "error")
        elif not user_email_verified(user):
            session["pending_verification_user_id"] = user.user_id
            flash("Verify your email address before signing in.", "info")
            return redirect(url_for("verification_pending"))
        else:
            user.last_login_at = datetime.now(UTC)
            db.session.commit()
            login_user(user)
            flash("Signed in.", "success")
            return redirect(url_for("dashboard"))

    return render_template("login.html")


@app.route("/verify-email")
def verification_pending():
    require_database()
    user = pending_verification_user()
    if not user:
        flash("Start by creating an account or signing in.", "info")
        return redirect(url_for("login"))
    if user_email_verified(user):
        flash("Your email is already verified. You can sign in now.", "success")
        return redirect(url_for("login"))
    return render_template("verify_email.html", pending_email=user.email)


@app.route("/verify-email/resend", methods=["POST"])
def resend_verification():
    require_database()
    user = pending_verification_user()
    if not user:
        flash("Your verification session expired. Sign in again to resend the email.", "info")
        return redirect(url_for("login"))
    if user_email_verified(user):
        flash("Your email is already verified. Sign in to continue.", "success")
        return redirect(url_for("login"))
    try:
        queue_verification_for_user(user)
        flash("A new verification email is on its way.", "success")
    except Exception:
        app.logger.exception("Failed to resend verification email")
        flash("We could not send the verification email right now. Please try again shortly.", "error")
    return redirect(url_for("verification_pending"))


@app.route("/verify-email/<token>")
def verify_email(token):
    require_database()
    hashed_token = hash_verification_token(token)
    record = EmailVerificationToken.query.filter_by(token=hashed_token).first()
    if not record:
        # Support pre-hardening links that were stored in plaintext.
        record = EmailVerificationToken.query.filter_by(token=token).first()
    now = datetime.now(UTC)
    if not record or record.used_at is not None or as_utc(record.expires_at) < now:
        flash("That verification link is invalid or expired. Request a new one.", "error")
        if record:
            session["pending_verification_user_id"] = record.user_id
        return redirect(url_for("verification_pending"))

    EmailVerificationToken.query.filter(
        EmailVerificationToken.user_id == record.user_id,
        EmailVerificationToken.token != record.token,
    ).delete(synchronize_session=False)
    record.used_at = now
    db.session.commit()
    session["pending_verification_user_id"] = record.user_id
    flash("Email verified. You can sign in now.", "success")
    return redirect(url_for("login"))


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    session.pop("_csrf_token", None)
    flash("Signed out.", "success")
    return redirect(url_for("home"))


@app.route("/account/delete", methods=["POST"])
@login_required
def delete_account():
    require_database()
    user = db.session.get(User, current_user.user_id)
    if not user:
        logout_user()
        session.clear()
        flash("Your account is no longer available.", "info")
        return redirect(url_for("home"))

    password = request.form.get("password", "")
    confirmation = request.form.get("confirmation", "").strip()

    if not bcrypt.check_password_hash(user.password_hash, password):
        flash("Account deletion failed. Your password was incorrect.", "error")
        return redirect(url_for("settings"))
    if confirmation != "DELETE":
        flash("Account deletion failed. Type DELETE to confirm.", "error")
        return redirect(url_for("settings"))

    username = user.username
    try:
        delete_user_account(user)
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.exception("Failed to delete account for user_id=%s", user.user_id)
        flash("Account deletion failed. Please try again shortly.", "error")
        return redirect(url_for("settings"))

    logout_user()
    session.clear()
    flash(f"Account {username} and its data were deleted.", "success")
    return redirect(url_for("home"))


@app.route("/stations/create", methods=["POST"])
@login_required
def create_station():
    require_database()
    verified_gate = require_verified_user()
    if verified_gate is not None:
        return verified_gate

    station_name = request.form.get("station_name", "").strip()
    if len(station_name) < 3:
        flash("Base station name must be at least 3 characters.", "error")
        return redirect(url_for("dashboard"))

    station, adoption = create_station_adoption(current_user, station_name)
    session["latest_station_adoption"] = {
        "station_name": station.station_name,
        "token": adoption.raw_token,
        "expires_at": adoption.expires_at.isoformat(),
    }
    flash("Base station provisioning token created. Join intellora_base to finish adoption.", "success")
    return redirect(url_for("dashboard"))


@app.route("/settings/mqtt", methods=["POST"])
@login_required
def update_account_mqtt():
    require_database()
    verified_gate = require_verified_user()
    if verified_gate is not None:
        return verified_gate

    current_user.mqtt_enabled = form_bool("mqtt_enabled")
    current_user.mqtt_host = request.form.get("mqtt_host", "").strip() or None
    current_user.mqtt_port = int(request.form.get("mqtt_port", "1883") or 1883)
    current_user.mqtt_username = request.form.get("mqtt_username", "").strip() or None
    current_user.mqtt_password = request.form.get("mqtt_password", "").strip() or None
    current_user.mqtt_topic_prefix = request.form.get("mqtt_topic_prefix", "").strip() or "intellora"
    current_user.mqtt_tls_enabled = form_bool("mqtt_tls_enabled")
    db.session.commit()
    flash("Account MQTT settings updated.", "success")
    return redirect(url_for("settings"))


@app.route("/stations/<int:base_id>/mqtt", methods=["POST"])
@login_required
def update_station_mqtt(base_id):
    require_database()
    verified_gate = require_verified_user()
    if verified_gate is not None:
        return verified_gate

    station = BaseStation.query.filter_by(base_id=base_id, user_id=current_user.user_id).first_or_404()
    station.mqtt_use_account_settings = form_bool("mqtt_use_account_settings", default=True)
    station.mqtt_enabled = form_bool("mqtt_enabled")
    station.mqtt_host = request.form.get("mqtt_host", "").strip() or None
    station.mqtt_port = int(request.form.get("mqtt_port", "1883") or 1883)
    station.mqtt_username = request.form.get("mqtt_username", "").strip() or None
    station.mqtt_password = request.form.get("mqtt_password", "").strip() or None
    station.mqtt_topic_prefix = request.form.get("mqtt_topic_prefix", "").strip() or "intellora"
    station.mqtt_tls_enabled = form_bool("mqtt_tls_enabled")
    db.session.commit()
    flash(f"MQTT settings updated for {station.station_name}.", "success")
    return redirect(url_for("dashboard"))


@app.route("/api/stations/adopt", methods=["POST"])
def station_adopt_api():
    require_database()
    payload = request.get_json(silent=True) or {}
    raw_token = str(payload.get("adoption_token", "")).strip()
    if not raw_token:
        return jsonify({"error": "missing_adoption_token"}), 400

    adoption = StationAdoptionToken.query.filter_by(token_hash=hash_secret(raw_token)).first()
    now = datetime.now(UTC)
    if not adoption or adoption.consumed_at is not None or as_utc(adoption.expires_at) < now:
        return jsonify({"error": "invalid_or_expired_token"}), 400

    station = db.session.get(BaseStation, adoption.base_id)
    if not station:
        return jsonify({"error": "station_not_found"}), 404

    station.station_name = str(payload.get("station_name", station.station_name)).strip() or station.station_name
    station.firmware_version = str(payload.get("firmware_version", station.firmware_version or "")).strip() or station.firmware_version
    station.local_ip_address = str(payload.get("local_ip_address", station.local_ip_address or "")).strip() or station.local_ip_address
    station.last_sync_at = now
    station.last_seen_at = now
    adoption.consumed_at = now
    access_token = issue_station_access_token(station)

    return jsonify(
        {
            "base_station": station_payload_summary(station),
            "station_access_token": access_token,
            "owner": {
                "username": station.owner.username,
                "email": station.owner.email,
            },
        }
    )


@app.route("/api/stations/sync", methods=["POST"])
def station_sync_api():
    require_database()
    station = station_from_bearer_token()
    if not station:
        return jsonify({"error": "unauthorized"}), 401

    payload = request.get_json(silent=True) or {}
    station.firmware_version = str(payload.get("firmware_version", station.firmware_version or "")).strip() or station.firmware_version
    station.local_ip_address = str(payload.get("local_ip_address", station.local_ip_address or "")).strip() or station.local_ip_address
    station.connectivity = str(payload.get("connectivity", "Online")).strip() or "Online"
    station.last_seen_at = datetime.now(UTC)
    station.last_sync_at = datetime.now(UTC)

    if "mqtt" in payload and isinstance(payload["mqtt"], dict):
        mqtt_payload = payload["mqtt"]
        station.mqtt_use_account_settings = parse_bool(mqtt_payload.get("use_account_settings"), default=station.mqtt_use_account_settings)
        if not station.mqtt_use_account_settings:
            station.mqtt_enabled = parse_bool(mqtt_payload.get("enabled"), default=station.mqtt_enabled)
            station.mqtt_host = str(mqtt_payload.get("host", station.mqtt_host or "")).strip() or None
            station.mqtt_port = int(mqtt_payload.get("port", station.mqtt_port or 1883) or 1883)
            station.mqtt_username = str(mqtt_payload.get("username", station.mqtt_username or "")).strip() or None
            station.mqtt_password = str(mqtt_payload.get("password", station.mqtt_password or "")).strip() or None
            station.mqtt_topic_prefix = str(mqtt_payload.get("topic_prefix", station.mqtt_topic_prefix or "intellora")).strip() or "intellora"
            station.mqtt_tls_enabled = parse_bool(mqtt_payload.get("tls_enabled"), default=station.mqtt_tls_enabled)

    sensor_payloads = payload.get("sensors", [])
    if isinstance(sensor_payloads, list):
        upsert_station_sensors(station, sensor_payloads)

    db.session.commit()
    return jsonify(
        {
            "status": "ok",
            "base_station": station_payload_summary(station),
            "sensors": [
                {
                    "sensor_key": sensor.sensor_key,
                    "sensor_label": sensor.sensor_label,
                    "sensor_type": sensor.sensor_type,
                    "latest_value": sensor.latest_value,
                    "latest_unit": sensor.latest_unit,
                    "signal_rssi": sensor.signal_rssi,
                }
                for sensor in station.sensors
            ],
        }
    )


@app.route("/dashboard")
@login_required
def dashboard():
    require_database()
    verified_gate = require_verified_user()
    if verified_gate is not None:
        return verified_gate
    stations = (
        BaseStation.query.filter_by(user_id=current_user.user_id)
        .order_by(BaseStation.created_at.desc())
        .all()
    )
    sensor_count = Sensor.query.join(BaseStation).filter(BaseStation.user_id == current_user.user_id).count()
    online_count = sum(1 for station in stations if station.connectivity == "Online")
    latest_station_adoption = session.get("latest_station_adoption")
    station_mqtt = {station.base_id: effective_mqtt_settings(current_user, station) for station in stations}
    return render_template(
        "dashboard.html",
        stations=stations,
        sensor_count=sensor_count,
        online_count=online_count,
        latest_station_adoption=latest_station_adoption,
        station_mqtt=station_mqtt,
    )


@app.route("/settings")
@login_required
def settings():
    require_database()
    verified_gate = require_verified_user()
    if verified_gate is not None:
        return verified_gate
    stations = (
        BaseStation.query.filter_by(user_id=current_user.user_id)
        .order_by(BaseStation.created_at.desc())
        .all()
    )
    return render_template("settings.html", stations=stations)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8580")), debug=True)
