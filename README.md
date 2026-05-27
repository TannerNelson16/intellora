# Intellora

Initial Flask web interface for the Intellora LoRa sensor platform.

## Current scope

- Marketing/overview homepage
- User registration, login, logout
- MySQL-backed SQLAlchemy models for users, base stations, and sensors
- Protected dashboard shell with seeded demo data

## Local setup

1. Create a virtualenv and install `requirements.txt`.
2. For local development only, copy `.env.example` to `.env` and update `SECRET_KEY` plus `DATABASE_URL`.
3. Create the MySQL database/user from `schema.sql`.
4. Run `python app.py` or `gunicorn -c gunicorn_config.py wsgi:app`.

## Deployment files

- `systemd/intellora.service` runs Gunicorn from this project venv on `127.0.0.1:8580`.
- `nginx/intellora.conf` proxies `intellora.net` and `www.intellora.net` to Gunicorn and serves `/static/` directly.

## Production secrets

- Production should not keep secrets in `/home/nelsonserver/websites/intellora/.env`.
- The systemd service is configured to read secrets from `/home/nelsonserver/.config/intellora/intellora.env` via `INTELLORA_ENV_FILE`.
- Keep that file mode `600` and owned by `nelsonserver`.

## Security notes

- Production should keep `ENABLE_DEMO_ACCOUNT=false`.
- Session cookies are intended to be secure-only behind HTTPS.
- Auth forms now require CSRF tokens and rate-limit login/registration attempts.
