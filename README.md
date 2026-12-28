<div align="center">

<img src="docs/banner.svg" alt="JeevanQR: one scan between an accident and the right people" width="100%">

**An emergency QR code for your helmet, bike or car.**<br>
Anyone who scans it sees your blood group and can call your family in one tap.

**हेलमेट, बाइक या कार के लिए आपातकालीन QR**

[![Live demo](https://img.shields.io/badge/Live_demo-DC2626?style=for-the-badge&logo=vercel&logoColor=white)](https://jeevan-qr-5tb1.vercel.app/)

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.12+](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white)

[Features](#-features) · [How it works](#-how-it-works) · [Run locally](#-run-locally) · [Documentation](#-documentation) · [Contributing](#-contributing)

</div>

> [!IMPORTANT]
> **In an emergency, call 112 first.** JeevanQR does not contact 112 or any hospital by itself: a person has to call.
> It is made for India, and is not run or approved by the government.

## ✨ Features

- 🩸 **Emergency details:** name, blood group and contacts, one scan away
- 📞 **One-tap calling:** saved contacts and government helplines
- 📍 **Location sharing:** send the accident location over WhatsApp
- 📸 **Incident photos:** take a photo and share its link with contacts
- 🌐 **Bilingual:** pages in English and Hindi
- 🗑️ **Delete your data:** a private delete code switches your QR off (needs a host with permanent storage)

<div align="center">

<img src="docs/screenshots/jeewan-qr.png" alt="Registration page on a phone, in English and Hindi" width="30%">
<img src="docs/screenshots/qr-page.png" alt="The finished QR code with a download button and a private delete code" width="30%">
<img src="docs/screenshots/scan-page.png" alt="What a helper sees after a scan: blood group, a 112 button, family contact and helplines" width="30%">

<sub>Register, print the QR, and what a helper sees after a scan. The person shown is invented.</sub>

</div>

## 🧭 How it works

```mermaid
flowchart LR
    A["📝 Register<br/>details and contacts"] --> B["🖨️ Print the QR<br/>helmet, bike or car"]
    B --> C["📱 A helper scans it<br/>with a phone camera"]
    C --> D["📞 Call 112<br/>and family"]
    C --> E["📍 Share location"]
    C --> F["📸 Share a photo"]
```

## 🏗️ Architecture

```mermaid
flowchart LR
    P["📱 Phone browser<br/>HTML, CSS, JavaScript"] -->|"/api"| F["FastAPI"]
    F --> S{"DATABASE_URL set?"}
    S -->|yes| DB[("PostgreSQL")]
    S -->|"no, local only"| J[("JSON files")]
    P -->|"signed photo upload"| C["Cloudinary"]
    F -->|"sign, fetch, delete"| C
```

- **New QR codes hold only a random code.** The details stay in the database, so the owner can switch a QR off.
- **Older QR codes** hold the details themselves and still open.
- **Protected photos** go from the phone to Cloudinary with a form the server signs, and are shown through the server.
- On Vercel, the pages are static files and only the API runs Python.

More: [database design](docs/DATABASE_ARCHITECTURE.md) · [QR codes](docs/QR_SECURITY.md) · [photos](docs/CLOUDINARY_SECURITY.md)

## 🛠 Tech stack

| Layer | Technology |
|---|---|
| **Backend** | Python 3.12+, FastAPI |
| **Frontend** | Static HTML, CSS and JavaScript |
| **Storage** | PostgreSQL on a public site, JSON files for local development |
| **Photos** | Cloudinary |
| **Deployment** | Vercel, or any ASGI host (Uvicorn) |

## 🚀 Run locally

**1. Clone the repo**

```bash
git clone https://github.com/ankitpandey-28/JeevanQR.git
cd JeevanQR
```

**2. Install and start.** One command serves both the API and the pages:

```bash
python -m pip install -r backend/requirements.txt
python -m uvicorn --app-dir backend app.main:app --reload --port 3000
```

Open <http://localhost:3000>. The API docs are at <http://localhost:3000/docs>.

**3. Test**

```bash
cd backend && python -m pytest -q && cd ..
node --test tests/*.cjs
```

Tests use a temporary folder and never touch `database/` or `uploads/`.

<details>
<summary><b>📁 Project structure</b></summary>

```text
JeevanQR/
├── backend/      FastAPI app, database migrations and Python tests
├── frontend/     HTML pages, CSS and JavaScript
├── docs/         Guides, reports and screenshots
├── scripts/      Setup and backup helpers
├── tests/        JavaScript tests
└── vercel.json   Deployment settings
```

</details>

## 📚 Documentation

| Topic | Guides |
|---|---|
| **Set up** | [Deployment, environment variables and Cloudinary](docs/DEPLOYMENT.md) · [PostgreSQL](docs/POSTGRESQL_SETUP.md) · [Database design](docs/DATABASE_ARCHITECTURE.md) · [Moving the JSON data](docs/DATA_MIGRATION.md) |
| **Security and privacy** | [Security and known limits](docs/SECURITY.md) · [Privacy](docs/PRIVACY.md) · [QR codes](docs/QR_SECURITY.md) · [Older printed QR codes](docs/LEGACY_QR_MIGRATION.md) · [Photos](docs/CLOUDINARY_SECURITY.md) |
| **Operations** | [Backup and recovery](docs/BACKUP_AND_RECOVERY.md) · [Incidents](docs/INCIDENT_RESPONSE.md) · [Pilot readiness](docs/PILOT_READINESS.md) |
| **Testing and reports** | [Mobile testing checklist](docs/MOBILE_TESTING.md) · [Test report](docs/TEST_REPORT.md) · [Preview release report](docs/PREVIEW_RELEASE_REPORT.md) · [Final engineering report](docs/FINAL_AUDIT_REPORT.md) · [Audit report](docs/AUDIT_REPORT.md) · [Change log](CHANGELOG.md) |

## 🤝 Contributing

Contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) for the workflow.

## 🧾 License

Released under the [MIT License](LICENSE).

---

<div align="center">

**JeevanQR shortens the time between a crash and help: fast, simply and respectfully.**

</div>
