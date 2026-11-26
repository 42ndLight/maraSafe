# MaraSafe Dispatch — SQLite Database Schema

**Database Engine:** SQLite 3 (`backend/db.sqlite3`) via Django ORM (`django.db.backends.sqlite3`).

---

## 1. Entity Relationship Overview
- `Vehicle` **1 — N** `Guide` (a safari vehicle may have one or more assigned driver-guides; `null` allowed for pool vehicles).
- `Vehicle` **1 — N** `Incident` (nullable FK for `UNREGISTERED_UNIT` callers).
- `Guide` **1 — N** `Incident` (nullable FK for `UNREGISTERED_UNIT` callers).
- `ParkLocation` (or structured preset table/model) **1 — N** `Incident` — stores the real Kenyan National Parks, gates/sectors, and GPS coordinates included in SMS triage metadata.
- `Incident` **1 — N** `SmsAlertLog` — full audit trail of every outbound SMS alert (and optional delivery status callback) sent to the central Nairobi Operations Desk or guide.
- `ResponderContact` — stores the central Nairobi Operations Desk recipient(s) alerted on new incidents.

---

## 2. Tables & Columns

### Table: `dispatch_parklocation` (`ParkLocation`)
Preset zero-typo Kenyan National Park sectors selectable on USSD Step 3.

| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | `PK, AUTO` | |
| `ussd_option` | `VARCHAR(4)` | `UNIQUE, NOT NULL` | e.g., `"1"`, `"2"`, `"3"`, `"4"` |
| `park_name` | `VARCHAR(100)` | `NOT NULL` | e.g., `"Amboseli National Park"` |
| `sector_gate` | `VARCHAR(100)` | `NOT NULL` | e.g., `"Kimana Gate"` |
| `short_code` | `VARCHAR(24)` | `UNIQUE, NOT NULL` | e.g., `"AMBO-KIM"` (used in SMS) |
| `latitude` | `DECIMAL(9,6)` | `NOT NULL` | e.g., `-2.652700` |
| `longitude` | `DECIMAL(9,6)` | `NOT NULL` | e.g., `37.260600` |
| `is_active` | `BOOLEAN` | `DEFAULT TRUE` | Controls USSD menu visibility |

---

### Table: `dispatch_vehicle` (`Vehicle`)
Registered safari fleet vehicles.

| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | `PK, AUTO` | |
| `plate_number` | `VARCHAR(20)` | `UNIQUE, NOT NULL, INDEX` | e.g., `"KDG 412A"` |
| `call_sign` | `VARCHAR(30)` | `NOT NULL` | e.g., `"Mara Cruiser 04"` |
| `vehicle_type` | `VARCHAR(50)` | `NOT NULL` | e.g., `"4x4 Land Cruiser Extended"` |
| `home_park` | `FK -> ParkLocation` | `NULL, SET_NULL` | Default operating park |
| `is_active` | `BOOLEAN` | `DEFAULT TRUE` | |
| `created_at` | `DATETIME` | `AUTO_NOW_ADD` | |

---

### Table: `dispatch_guide` (`Guide`)
Registered driver-guides mapped by E.164 phone number for instant USSD caller identification.

| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | `PK, AUTO` | |
| `full_name` | `VARCHAR(100)` | `NOT NULL` | e.g., `"Joseph Ole Sankale"` |
| `phone_number` | `VARCHAR(20)` | `UNIQUE, NOT NULL, INDEX` | E.164, e.g., `"+254712345678"` |
| `vehicle` | `FK -> Vehicle` | `NULL, SET_NULL` | Assigned safari unit |
| `lodge_partner` | `VARCHAR(100)` | `BLANK` | e.g., `"Ol Tukai Lodge"` |
| `is_active` | `BOOLEAN` | `DEFAULT TRUE` | |
| `created_at` | `DATETIME` | `AUTO_NOW_ADD` | |

---

### Table: `dispatch_respondercontact` (`ResponderContact`)
Central operations desk contact(s) notified by SMS.

| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | `PK, AUTO` | |
| `name` | `VARCHAR(100)` | `NOT NULL` | e.g., `"Nairobi Operations Desk"` |
| `role` | `VARCHAR(50)` | `NOT NULL` | e.g., `"CENTRAL_OPS"` |
| `phone_number` | `VARCHAR(20)` | `NOT NULL` | E.164 format |
| `is_primary` | `BOOLEAN` | `DEFAULT TRUE` | Primary central desk flag |
| `is_active` | `BOOLEAN` | `DEFAULT TRUE` | |

---

### Table: `dispatch_incident` (`Incident`)
Core emergency & operational incident log.

| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | `PK, AUTO` | |
| `ticket_code` | `VARCHAR(16)` | `UNIQUE, NOT NULL, INDEX` | Sequential human ID, e.g., `"MSD-101"` |
| `incident_type` | `VARCHAR(30)` | `NOT NULL, INDEX` | `VEHICLE_BREAKDOWN`, `MEDICAL_SECURITY`, `GATE_ROUTE_DELAY` |
| `severity` | `VARCHAR(20)` | `NOT NULL, INDEX` | `CRITICAL`, `HIGH`, `MEDIUM` (guide-selected in USSD) |
| `status` | `VARCHAR(20)` | `NOT NULL, INDEX, DEFAULT 'OPEN'` | `OPEN`, `DISPATCHED`, `RESOLVED` |
| `source_channel` | `VARCHAR(20)` | `NOT NULL, DEFAULT 'USSD'` | `USSD`, `SIMULATOR`, `DASHBOARD` |
| `caller_phone` | `VARCHAR(20)` | `NOT NULL, INDEX` | Raw E.164 phone from USSD or API |
| `reported_plate` | `VARCHAR(20)` | `BLANK` | Manually entered vehicle plate (e.g., `"KDG 412A"`) |
| `unit_label` | `VARCHAR(40)` | `NOT NULL` | Vehicle plate (e.g., `"KDG 412A"`) or `"UNREGISTERED_UNIT"` |
| `is_unregistered_unit` | `BOOLEAN` | `DEFAULT FALSE` | `True` when caller phone & plate are unseeded |
| `guide` | `FK -> Guide` | `NULL, SET_NULL` | Matched guide if registered |
| `vehicle` | `FK -> Vehicle` | `NULL, SET_NULL` | Matched vehicle if registered |
| `park_location` | `FK -> ParkLocation` | `NULL, PROTECT` | Selected Kenyan National Park & gate |
| `location_summary` | `VARCHAR(160)` | `NOT NULL` | Denormalized display, e.g., `"Amboseli NP - Kimana Gate (-2.6527, 37.2606)"` |
| `ussd_session_id` | `VARCHAR(100)` | `BLANK, INDEX` | AT `sessionId` for traceability |
| `duplicate_hits` | `INTEGER` | `DEFAULT 0` | Incremented when repeat USSD submission hits dedup window |
| `dispatch_notes` | `TEXT` | `BLANK` | Operator triage note |
| `eta_minutes` | `INTEGER` | `NULL` | Operator-selected ETA (`15`, `30`, or `45` mins) on dispatch |
| `created_at` | `DATETIME` | `AUTO_NOW_ADD, INDEX` | |
| `dispatched_at` | `DATETIME` | `NULL` | Timestamp when moved to `DISPATCHED` |
| `resolved_at` | `DATETIME` | `NULL` | Timestamp when moved to `RESOLVED` |

**Composite Index:** `(caller_phone, incident_type, status, created_at)` to accelerate 3-minute deduplication checks.

---

### Table: `dispatch_smsalertlog` (`SmsAlertLog`)
Audit log for every Africa's Talking SMS dispatch attempt and delivery receipt.

| Column | Type | Constraints | Notes |
| :--- | :--- | :--- | :--- |
| `id` | `INTEGER` | `PK, AUTO` | |
| `incident` | `FK -> Incident` | `CASCADE, NOT NULL` | Parent incident |
| `recipient_type` | `VARCHAR(20)` | `NOT NULL, DEFAULT 'RESPONDER'` | `RESPONDER` (Nairobi Ops) or `GUIDE` (status update) |
| `recipient_name` | `VARCHAR(100)` | `NOT NULL` | e.g., `"Nairobi Operations Desk"` or Guide name |
| `recipient_phone` | `VARCHAR(20)` | `NOT NULL` | E.164 number |
| `message_body` | `TEXT` | `NOT NULL` | Exact SMS text dispatched |
| `status` | `VARCHAR(20)` | `NOT NULL, INDEX` | `SENT`, `SIMULATED`, `DELIVERED`, `FAILED`, `SUPPRESSED` |
| `at_message_id` | `VARCHAR(100)` | `BLANK, INDEX` | Africa's Talking `messageId` (e.g., `"ATXid_..."`) |
| `error_message` | `TEXT` | `BLANK` | Captured exception / failureReason if failed |
| `created_at` | `DATETIME` | `AUTO_NOW_ADD` | |
| `updated_at` | `DATETIME` | `AUTO_NOW` | Updated by optional SMS delivery webhook |

---

## 3. Seed Data Blueprint (`seed_marasafe`)
The idempotent management command `python manage.py seed_marasafe` seeds:
- **4 Real Kenyan National Parks (`ParkLocation`):**
  1. `Amboseli National Park` — `Kimana Gate` (`-2.652700, 37.260600`)
  2. `Tsavo East National Park` — `Voi Gate` (`-3.396100, 38.556100`)
  3. `Lake Nakuru National Park` — `Lanet Gate` (`-0.312500, 36.118900`)
  4. `Nairobi National Park` — `Main Gate` (`-1.337200, 36.779400`)
- **4 Registered Safari Vehicles (`Vehicle`):** e.g., `KDG 412A`, `KDM 809Q`, `KDJ 215M`, `KDL 904Z`
- **4 Registered Driver-Guides (`Guide`):** Mapped to Kenyan `+2547...` numbers (leaving unseeded numbers to demonstrate `UNREGISTERED_UNIT` handling)
- **1 Central Responder (`ResponderContact`):** `Nairobi Operations Desk` (`NAIROBI_OPS_PHONE` from `.env` or `+254700112233` default)
- **4–5 Sample Historical/Active Incidents + `SmsAlertLog` entries:** Ready for instant Stage Demo visualization.
