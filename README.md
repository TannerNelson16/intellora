# Intellora Personal Workspace

A centralized personal dashboard, wikifile reader, and organizer designed to run as a local server service on NelsonServer.

---

## 🚀 Key Features
* Tailored custom software architecture optimized for NelsonServer.
* Robust configuration models with clean environment variable fallback systems.
* Seamless integration with self-hosted bare repository networks and off-site cloud backups.

---

## 🛠️ Technology Stack
* **Core**: Python, Flask, SQLite database, Systemd automation integrations
* **Environment**: Linux Server deployment compatibility.

---

## 📦 Local Installation & Setup

1. Set up dependencies: `pip install -r requirements.txt`
2. Start server: `python wsgi.py`
3. Service setup available in `templates/intellora.service`

---

## 📡 NelsonServer Dual-Push Deployment Configuration

This repository is configured with **automatic local & cloud synchronization**! 

* **Local bare repository**: `/srv/git/intellora.git`
* **GitHub remote**: `git@github.com:TannerNelson16/intellora.git`

### Secure Dual-Push
Whenever you run `git push origin`, it instantly and securely uploads your commits to **both** your local private bare repository on NelsonServer and your off-site GitHub account in a single step!

```bash
git push origin main
```
*Your secrets, `.env` config credentials, and local databases are protected locally in your `.gitignore` shield, ensuring only clean source code reaches GitHub.*
