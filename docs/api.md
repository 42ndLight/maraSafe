# MaraSafe Dispatch — API & Webhook Contracts

Base URL (Local / Vite Proxy): `/api` -> `http://127.0.0.1:8000/api`
Public Callback Base URL (`ngrok`): `https://<ngrok-subdomain>.ngrok-free.app/api`

---

## 1. USSD Integration: Webhook vs. REST JSON Design Note
Africa's Talking's USSD gateway **requires an HTTP POST webhook** that accepts `application/x-www-form-urlencoded` fields (`sessionId`, `serviceCode`, `phoneNumber`, `text`) and returns **plain text (`text/plain; charset=utf-8`)** prefixed strictly with `CON ` (continue session) or `END ` (close session). Returning JSON to AT's USSD callback will fail on live telco handsets and the AT Simulator.

To support **both** real Africa's Talking USSD callbacks and modern REST/JSON tooling cleanly:
1. `POST /api/webhooks/ussd/` — **Africa's Talking USSD Webhook** (returns `text/plain` `CON ` / `END `).
2. `POST /api/ussd/simulate/` — **REST JSON USSD Endpoint** (runs the identical state machine and returns structured JSON for the React interactive simulator & API tests).

---

## 2. Health Check

### `GET /api/health/`
Verifies Django, SQLite connectivity, and Africa's Talking mode.

**Response `200 OK` (`application/json`):**
```json
{
  "status": "ok",
  "service": "marasafe-dispatch",
  "database": "sqlite3",
  "simulation_mode": true,
  "timestamp": "2026-11-26T10:00:00Z"
}
```

---

## 3. Africa's Talking Webhooks

### `POST /api/webhooks/ussd/`
Receives USSD menu navigation requests from Africa's Talking (or `curl` via `ngrok`).
- **CSRF:** Exempt (`@csrf_exempt`).
- **Accepted Content-Types:** `application/x-www-form-urlencoded` (AT standard) and `application/json`.

**Request Payload (Form-encoded):**
| Field | Type | Required | Example |
| :--- | :--- | :--- | :--- |
| `sessionId` | `string` | Yes | `"ATUid_9f8a7b6c5d4e"` |
| `serviceCode` | `string` | Yes | `"*384*4582#"` |
| `phoneNumber` | `string` | Yes | `"+254712345678"` |
| `text` | `string` | No (empty on dial) | `""`, `"1"`, `"1*2"`, `"1*2*1"` |

**Responses (`200 OK`, `Content-Type: text/plain; charset=utf-8`):**

- **Step 1 (`text == ""`):**
```text
CON MaraSafe Dispatch
Select incident type:
1. Vehicle Breakdown
2. Medical / Security
3. Gate / Route Delay
```

- **Step 2 (`text == "1"`):**
```text
CON Select severity:
1. Critical (Immediate)
2. High (Urgent)
3. Medium (Standard)
00. Back
```

- **Step 3 (`text == "1*2"`):**
```text
CON Select park & gate:
1. Amboseli NP (Kimana)
2. Tsavo East NP (Voi)
3. Lake Nakuru NP (Lanet)
4. Nairobi NP (Main)
00. Back
```

- **Step 4 (`text == "1*2*1"`):**
```text
CON Enter vehicle plate (e.g. KDG 412A) or 0 if unknown:
00. Back
```

- **Final Submission (`text == "1*2*1*KDG 412A"`):**
```text
END Ticket MSD-105 logged.
Type: Vehicle Breakdown (HIGH)
Unit: KDG 412A
Loc: Amboseli NP (Kimana)
Nairobi Ops alerted.
```

- **Duplicate Submission Within 3 Minutes:**
```text
END Existing open ticket MSD-105 updated.
Nairobi Ops already alerted. Stay safe.
```

---

### `POST /api/webhooks/sms/delivery/` *(Optional AT Callback)*
Receives asynchronous delivery receipts from Africa's Talking SMS gateway.
- **CSRF:** Exempt (`@csrf_exempt`).
- **Request Payload (`application/x-www-form-urlencoded`):**
  - `id`: AT `messageId` (matches `SmsAlertLog.at_message_id`)
  - `status`: `"Success"`, `"Sent"`, `"Buffered"`, `"Rejected"`, `"Failed"`
  - `phoneNumber`: Recipient E.164 number
  - `failureReason`: Optional reason string

**Response `200 OK` (`application/json`):**
```json
{
  "received": true,
  "updated": true
}
```

---

## 4. REST JSON Endpoints

### `POST /api/ussd/simulate/`
JSON interface to the exact USSD state machine (used by the React phone preview & demo tools).

**Request `application/json`:**
```json
{
  "sessionId": "SIM_001",
  "phoneNumber": "+254712345678",
  "text": "1*2*1"
}
```

**Response `200 OK` (`application/json`):**
```json
{
  "action": "END",
  "message": "Ticket MSD-105 logged.\nType: Vehicle Breakdown (HIGH)\nLoc: Amboseli NP - Kimana Gate\nNairobi Ops alerted.",
  "raw": "END Ticket MSD-105 logged.\nType: Vehicle Breakdown (HIGH)\nLoc: Amboseli NP - Kimana Gate\nNairobi Ops alerted.",
  "incident": {
    "id": 5,
    "ticket_code": "MSD-105",
    "status": "OPEN",
    "sms_status": "SIMULATED"
  }
}
```

---

### `GET /api/incidents/`
Lists incidents ordered newest-first with optional query filters.

**Query Parameters:**
- `status`: `OPEN` | `DISPATCHED` | `RESOLVED`
- `severity`: `CRITICAL` | `HIGH` | `MEDIUM`
- `incident_type`: `VEHICLE_BREAKDOWN` | `MEDICAL_SECURITY` | `GATE_ROUTE_DELAY`
- `q`: Search by `ticket_code`, `unit_label`, `caller_phone`, or `location_summary`

**Response `200 OK` (`application/json`):**
```json
{
  "summary": {
    "total": 5,
    "open": 2,
    "dispatched": 1,
    "resolved": 2,
    "critical_active": 1
  },
  "results": [
    {
      "id": 5,
      "ticket_code": "MSD-105",
      "incident_type": "VEHICLE_BREAKDOWN",
      "severity": "HIGH",
      "status": "OPEN",
      "source_channel": "USSD",
      "caller_phone": "+254712345678",
      "unit_label": "KDG 412A",
      "is_unregistered_unit": false,
      "guide_name": "Joseph Ole Sankale",
      "park_location": {
        "id": 1,
        "park_name": "Amboseli National Park",
        "sector_gate": "Kimana Gate",
        "short_code": "AMBO-KIM",
        "latitude": "-2.652700",
        "longitude": "37.260600"
      },
      "location_summary": "Amboseli National Park - Kimana Gate (-2.652700, 37.260600)",
      "duplicate_hits": 0,
      "dispatch_notes": "",
      "sms_logs": [
        {
          "id": 5,
          "recipient_name": "Nairobi Operations Desk",
          "recipient_phone": "+254700112233",
          "status": "SENT",
          "at_message_id": "ATXid_12345",
          "created_at": "2026-11-26T10:02:14Z"
        }
      ],
      "created_at": "2026-11-26T10:02:14Z",
      "dispatched_at": null,
      "resolved_at": null
    }
  ]
}
```

---

### `POST /api/incidents/`
Creates an incident directly via JSON (used by the Dashboard "Simulate USSD Incident" button or manual desk entry) and triggers the same deduplication & Nairobi Ops SMS flow.

**Request `application/json`:**
```json
{
  "incident_type": "MEDICAL_SECURITY",
  "severity": "CRITICAL",
  "park_location_id": 2,
  "caller_phone": "+254799887766",
  "source_channel": "SIMULATOR",
  "dispatch_notes": ""
}
```

**Response `201 Created` (or `200 OK` if deduplicated):** Returns the serialized `Incident` object including `sms_logs` and `deduplicated: boolean`.

---

### `PATCH /api/incidents/<id>/status/`
Transitions incident status, attaches operator triage notes & ETA, and optionally notifies the reporting guide via SMS (`notify_guide` defaults to `true`).

**Request `application/json`:**
```json
{
  "status": "DISPATCHED",
  "dispatch_notes": "Ranger response team alerted from Voi Gate.",
  "eta_minutes": 15,
  "notify_guide": true
}
```

**Valid `eta_minutes` presets:** `15`, `30`, `45` (optional on `DISPATCHED`).
**Response `200 OK`:** Updated serialized `Incident` (including any newly logged Guide SMS in `sms_logs`).
**Response `400 Bad Request`:** Returned on invalid state transition (e.g., `RESOLVED` -> `OPEN`) or invalid `status`/`eta_minutes`.

---

### `GET /api/fleet/`
Returns seeded Kenyan National Park locations, registered vehicles, guides, and central operations desk contact metadata for dashboard filters and simulator controls.

**Response `200 OK` (`application/json`):**
```json
{
  "parks": [],
  "vehicles": [],
  "guides": [],
  "responders": []
}
```
