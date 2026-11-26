# MaraSafe Dispatch — System Architecture

## 1. Overview
**MaraSafe Dispatch** is a low-connectivity safari & rural hospitality emergency beacon and dispatch console built for Kenyan National Parks. When mobile data fails in remote park sectors, safari driver-guides dial an **Africa's Talking (AT) USSD** service code (`*384*...#`). The Django backend processes the USSD state machine, persists the incident in **SQLite**, deduplicates repeat panic submissions, and dispatches an instant **SMS alert** (with park coordinates and gate metadata) to the central **Nairobi Operations Desk** via the `africastalking` SDK. Operators monitor and triage live incidents on a daylight-readable **React Operations Dashboard**.

> **Scope Boundary:** USSD + SMS only. Africa's Talking Voice API (calls, Voice XML) is strictly out of scope.

---

## 2. Monorepo Directory Structure
```text
/
├── backend/                  # Django 5 + DRF + SQLite + africastalking SDK
│   ├── config/               # Django settings, root URLs, WSGI/ASGI
│   ├── dispatch/             # Core app: models, USSD state machine, SMS service, REST APIs
│   ├── manage.py
│   ├── requirements.txt
│   ├── .env.example
│   └── db.sqlite3            # Portable SQLite database (gitignored after seed)
├── frontend/                 # React 19 + Vite + TypeScript + Tailwind CSS v4
│   ├── index.html
│   ├── src/
│   │   ├── pages/            # Landing (/), Demo Login (/login), Live Ops Console (/dashboard)
│   │   ├── components/       # USSD Phone Preview, Incident Feed, Triage Controls
│   │   └── lib/              # Typed API client (/api/*)
│   ├── package.json
│   ├── tsconfig.json
│   └── vite.config.ts        # Proxies /api/* -> http://127.0.0.1:8000
├── docs/                     # Phase 1 Specification Suite
│   ├── architecture.md
│   ├── schema.md
│   ├── api.md
│   ├── rules.md
│   └── styling guide.md
├── package.json              # Root workspace scripts (runs Vite on port 3000)
└── metadata.json
```

---

## 3. Component & Data Flows

### A. Live USSD Emergency Flow (Africa's Talking -> `ngrok` -> Django -> SQLite -> AT SMS)
1. **Safari Guide (Feature Phone / AT Simulator):** Dials USSD code (e.g., `*384*4582#`) on 2G/GSM without mobile data.
2. **Africa's Talking USSD Gateway:** Sends `HTTP POST` (`application/x-www-form-urlencoded`) to `https://<ngrok-domain>/api/webhooks/ussd/` with `sessionId`, `serviceCode`, `phoneNumber`, and `text`.
3. **Django USSD Webhook:**
   - Parses `text` split by `*` into a 3-step decision tree (`Incident Type` -> `Severity` -> `National Park & Gate`).
   - Returns `Content-Type: text/plain` starting with `CON ` (steps 1–3) or `END ` (submission complete).
   - On step 3 completion:
     - Looks up `phoneNumber` in `Guide` -> `Vehicle` (falls back to `UNREGISTERED_UNIT` if unknown).
     - Checks deduplication window (`3 minutes`, same `phoneNumber` + `incident_type` + `status=OPEN`).
     - Saves `Incident` with sequential `ticket_code` (`MSD-101`, `MSD-102`, ...) to `db.sqlite3`.
     - Calls AT SMS API to alert the central **Nairobi Operations Desk** (`NAIROBI_OPS_PHONE`) with park coordinates, gate/area metadata, severity, unit plate, and ticket code.
     - Records outcome (`SENT`, `SIMULATED`, or `FAILED`) in `SmsAlertLog`.

### B. Dashboard & Simulation Flow (React -> Vite Proxy -> Django -> SQLite)
1. **React Frontend (`:3000`):** Polls `GET /api/incidents/` every `4 seconds` (and loads `GET /api/fleet/`).
2. **Vite Dev Proxy:** Routes all `/api/*` requests to `http://127.0.0.1:8000` so frontend and backend share origin cleanly in development and preview.
3. **Interactive Demo & Pitch Tools:**
   - **Landing Page USSD Preview & Dashboard Simulator:** Calls `POST /api/ussd/simulate/` (JSON wrapper around the identical USSD state machine) or `POST /api/incidents/` to trigger realistic emergencies on stage without waiting for telco latency.
   - **Simulated Operator Login:** `/login` accepts any presenter email/password to establish a demo operator session in `sessionStorage` and redirect to `/dashboard` (which remains directly accessible for zero-friction pitching).

---

## 4. Environment & `ngrok` Setup

### Backend Environment (`/backend/.env`)
```env
DJANGO_SECRET_KEY=dev-marasafe-change-in-prod
DJANGO_DEBUG=True
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,.ngrok-free.app,.ngrok.io,*

# Africa's Talking Credentials (Sandbox or Live)
AT_USERNAME=sandbox
AT_API_KEY=your_africastalking_api_key
AT_USSD_CODE=*384*1234#
AT_SENDER_ID=

# Central Nairobi Operations Desk Recipient (E.164 format)
NAIROBI_OPS_PHONE=+254700000000

# Set True to bypass live AT HTTP call when offline / without credentials
AT_SIMULATION_MODE=True
```

### Local Tunneling (`ngrok`) for Africa's Talking Callbacks
Because Africa's Talking cannot reach `127.0.0.1` or `localhost`:
1. Start Django on port `8000`: `python manage.py runserver 0.0.0.0:8000`
2. Start `ngrok`: `ngrok http 8000`
3. Copy the HTTPS forwarding URL (e.g., `https://a1b2c3d4.ngrok-free.app`).
4. In the **Africa's Talking Sandbox Dashboard**:
   - Set **USSD Callback URL** to: `https://a1b2c3d4.ngrok-free.app/api/webhooks/ussd/`
   - (Optional) Set **SMS Delivery Report Callback URL** to: `https://a1b2c3d4.ngrok-free.app/api/webhooks/sms/delivery/`
5. Keep `DJANGO_ALLOWED_HOSTS` permissive for `.ngrok-free.app` and `CSRF_TRUSTED_ORIGINS` configured for `https://*.ngrok-free.app` so POST webhooks never fail Django host/CSRF validation.

---

## 5. Resilience & Fallback Strategy
- **Database Portability:** SQLite (`db.sqlite3`) requires zero external daemon or cloud provisioning.
- **SMS Fault Tolerance:** If `AT_SIMULATION_MODE=True`, credentials are missing, or the AT API times out/errors, the backend **never** fails the USSD session or HTTP request. It logs the exact SMS payload in `SmsAlertLog` with status `SIMULATED` or `FAILED` (`error_message` captured) and persists the `Incident` cleanly so the live dashboard updates immediately.
