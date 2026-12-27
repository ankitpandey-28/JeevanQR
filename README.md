# JeevanQR

![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)

An emergency QR-based assistance platform that provides instant access to critical information during accidents. Scanning a user's QR gives first responders, bystanders, or family members quick access to emergency details, saved contacts, location data, and incident photos so help can arrive faster.

Live Demo: https://jeevan-qr-5tb1.vercel.app/ (Hosted on Vercel)

---
---

## 🔖 Overview

**Your digital lifesaver in emergencies.** JeevanQR is a lightweight QR-based emergency assistance system. Scanning a user's QR opens an incident view with personal details, emergency contacts, location data and optional photos so helpers and responders can act quickly.

[Live Demo](https://jeevan-qr-5tb1.vercel.app/) • Deployed to Vercel

---

## ✨ Key Features

- QR-based emergency records (scan to view user info)
- Bilingual frontend (English + Hindi)
- One-tap calling of saved emergency contacts
- Quick access to government helplines
- Location sharing with incident reports
- Take incident photos with the phone camera, upload them to Cloudinary, and share the link on WhatsApp
- Delete your data and switch off your QR with a private delete code (needs a host with permanent storage)
- PostgreSQL storage on a public site, JSON files for local development

---

## 🛠 Tech Stack

- Backend: Python 3.12+, FastAPI (see `backend/`)
- Frontend: Static HTML, CSS, JavaScript (files in `frontend/`)
- Storage: PostgreSQL, or JSON files locally; photos on Cloudinary
- Deployment: Vercel (serverless) or any ASGI host (Uvicorn)

---

## 🚀 Run locally

1. Clone and enter the repo

```bash
git clone https://github.com/VanshRattan/JeevanQR.git
cd JeevanQR
```

2. Install and start. One command serves both the API and the pages:

```bash
python -m pip install -r backend/requirements.txt
python -m uvicorn --app-dir backend app.main:app --reload --port 3000
```

Open http://localhost:3000. API docs: http://localhost:3000/docs

3. Test

```bash
cd backend && python -m pytest -q && cd ..
node --test tests/*.cjs
```

Tests use a temporary folder and never touch `database/` or `uploads/`.

---

## 📚 More

- [Deployment, environment variables and Cloudinary](docs/DEPLOYMENT.md)
- [PostgreSQL setup](docs/POSTGRESQL_SETUP.md), [database design](docs/DATABASE_ARCHITECTURE.md) and [moving the JSON data](docs/DATA_MIGRATION.md)
- [Security, privacy and known limits](docs/SECURITY.md)
- [QR codes](docs/QR_SECURITY.md), [older printed QR codes](docs/LEGACY_QR_MIGRATION.md) and [photos](docs/CLOUDINARY_SECURITY.md)
- [Backup and recovery](docs/BACKUP_AND_RECOVERY.md) and [incidents](docs/INCIDENT_RESPONSE.md)
- [Privacy](docs/PRIVACY.md) and [pilot readiness](docs/PILOT_READINESS.md)
- **[Preview release report](docs/PREVIEW_RELEASE_REPORT.md)** and [final engineering report](docs/FINAL_AUDIT_REPORT.md)
- [Audit report](docs/AUDIT_REPORT.md) and [change log](CHANGELOG.md)
- [Mobile testing checklist](docs/MOBILE_TESTING.md)
- [Test report](docs/TEST_REPORT.md)

JeevanQR is made for India. It is not run or approved by the government, and it does not contact 112 or any
hospital by itself: a person has to call.

---

## 📸 Screenshots

Home / QR creation page (mobile)

![Home / QR creation page](docs/screenshots/jeewan-qr.png)

Add more screenshots to `docs/screenshots/` and I will embed them.

---

## 🌱 Project Vision

JeevanQR shortens the time between a crash and help by surfacing the right details to the right people — fast, simply, and respectfully.

---

## 🧾 License

This repository is released under the MIT License — see `LICENSE`.

