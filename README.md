# 📚 Intellora Personal Workspace & Station Gateway

A centralized home server workspace, developer wiki platform, and sensor station manager. Exposes secure APIs to adopt external smart hardware, handles user verification via SMTP, and operates background tasks to monitor station activity.

---

## 🔬 Core Features & Architecture
### ⚙️ Workspace & Gateway Features
* **Secure Station Adoption**: Dynamic cryptographic pairing system using station adoption tokens with a 15-minute TTL to safely authorize new IoT hardware.
* **Production MySQL Backend**: Fully configured database models (`models.py`) optimized for high-performance MySQL/MariaDB deployments on NelsonServer.
* **Reverse Proxy Support**: Pre-configured with Flask's `ProxyFix` middleware to accurately handle Nginx header mappings (client IPs and protocol configurations).

---

## 🛠️ Technology Stack & Environment
* **Core Technologies**: Flask (Python), SQLAlchemy (MySQL), SMTP verification, reverse proxy setups
* **Deployment Workspace**: NelsonServer private self-hosted infrastructure.

---

## 📦 Setup & Local Installation
1. Configure virtual environment and install packages: `pip install -r requirements.txt`
2. Add environment paths inside `/home/nelsonserver/.config/intellora/intellora.env`:
   * `DATABASE_URL` (MySQL backend connection string)
   * `SECRET_KEY`, `SMTP_HOST`, `SMTP_USERNAME`, `SMTP_PASSWORD`
3. Launch application server: `python3 wsgi.py` (runs on default port `8000`)

---

## 📡 NelsonServer Dual-Push Configuration

This repository is permanently configured with a dual-remote pipeline:
* **Local Bare Server Repository**: `/srv/git/intellora.git`
* **GitHub Repository**: `git@github.com:TannerNelson16/intellora.git`

### Unified Push
Whenever you make commits, a single:
```bash
git push origin main
```
instantly synchronizes your codebase with **both** your local private server and your GitHub account at the same time!

*All private configuration credentials (`.env`), databases, and large media files are completely isolated locally via `.gitignore` shields, ensuring only pristine source code reaches GitHub.*
