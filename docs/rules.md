# MaraSafe Dispatch — Business & Domain Rules

## 1. Incident Taxonomy
All incidents map to one of three canonical categories:

| USSD Choice | Enum Key | Display Label | Operational Meaning |
| :--- | :--- | :--- | :--- |
| `1` | `VEHICLE_BREAKDOWN` | Vehicle Breakdown | Mechanical failure, bogged 4x4, puncture, or fuel issue inside park |
| `2` | `MEDICAL_SECURITY` | Medical / Security | Guest/staff injury, wildlife encounter, poaching/security alert |
| `3` | `GATE_ROUTE_DELAY` | Gate / Route Delay | Flooded drift, impassable track, gate blockage, or convoy delay |

---

## 2. Guide-Selected Severity Rules
Severity is **selected directly by the guide** during USSD Step 2 (not inferred automatically), ensuring human context from the field drives Nairobi Ops triage:

| USSD Choice | Enum Key | Label | Meaning |
| :--- | :--- | :--- | :--- |
| `1` | `CRITICAL` | Critical | Immediate life/safety threat or stranded guests in remote sector |
| `2` | `HIGH` | High | Urgent operational disruption requiring rapid dispatch |
| `3` | `MEDIUM` | Medium | Standard route delay or non-urgent recovery |

---

## 3. USSD 3-Step Navigation & Session Rules
Africa's Talking passes cumulative `*`-delimited user inputs in `text` (e.g. `""` -> `"1"` -> `"1*2"` -> `"1*2*1"`).

1. **Step 1 (`len(parts) == 0`):** Prompt for Incident Type (`1`, `2`, `3`).
   - Invalid input -> `CON Invalid option. Select incident type:\n1. Vehicle Breakdown\n2. Medical / Security\n3. Gate / Route Delay`
2. **Step 2 (`len(parts) == 1`):** Prompt for Severity (`1`, `2`, `3`).
   - Invalid input -> `CON Invalid severity.\n1. Critical (Immediate)\n2. High (Urgent)\n3. Medium (Standard)`
3. **Step 3 (`len(parts) == 2`):** Prompt for Numbered National Park & Gate (`1`..`N`, minimum 3 real Kenyan National Parks: Amboseli, Tsavo East, Lake Nakuru, Nairobi).
   - Invalid input -> Re-display numbered park list with `CON Invalid park selection...`.
4. **Submission (`len(parts) == 3`):**
   - Validate all 3 selections (`type`, `severity`, `park_location`).
   - Create (or deduplicate) the `Incident`, trigger central Nairobi Ops SMS, and return `END` with the human-readable `ticket_code` (`MSD-101`).
   - If `len(parts) > 3`, reject cleanly with `END Invalid session input. Please redial.`

*(Zero-typo rule: No free-text entry is required on USSD so stressed guides on basic handsets never fail due to spelling errors.)*

---

## 4. Unregistered Caller Handling
- Incoming `phoneNumber` is normalized to E.164 (`+254...`).
- If `phoneNumber` matches an active `Guide` record:
  - `guide` is linked, `vehicle` is linked (if assigned), `unit_label` is set to `vehicle.plate_number` (e.g., `"KDG 412A"`), and `is_unregistered_unit = False`.
- If `phoneNumber` is **not** found in SQLite:
  - The USSD report is **still accepted immediately** (zero friction in emergencies).
  - `guide = None`, `vehicle = None`, `unit_label = "UNREGISTERED_UNIT"`, and `is_unregistered_unit = True`.
  - `caller_phone` is preserved on the `Incident` and included in the SMS alert so Nairobi Ops can call back or verify the driver.

---

## 5. SMS Recipient Routing & Payload Rules
- **Single Central Recipient:** Every newly created incident dispatches an SMS alert **only to the central Nairobi Operations Desk** (`ResponderContact` marked `is_primary=True, is_active=True`, falling back to `NAIROBI_OPS_PHONE` from `.env`).
- **Triage Metadata in SMS:** Because routing happens centrally in Nairobi, the SMS **must** include:
  - `ticket_code` (`MSD-105`)
  - `severity` & `incident_type`
  - `unit_label` (`KDG 412A` or `UNREGISTERED_UNIT`)
  - `caller_phone`
  - `park_location.short_code` / Park & Gate name + **GPS coordinates** (`lat, lon`)
  - Timestamp (`HH:MM EAT`)
- **Example SMS (<160 chars target):**
  `MARASAFE [CRITICAL] MSD-105 | Medical/Security | Unit: KDG 412A (+254712345678) | Amboseli NP-Kimana Gate (-2.6527,37.2606) @ 13:05 EAT`
- **Fault Tolerance:** Failures or missing credentials log `SIMULATED` or `FAILED` in `SmsAlertLog` and never block `Incident` persistence or USSD `END` confirmation.

---

## 6. Ticket ID & Status Lifecycle Rules
- **Sequential Human Ticket Codes:** Generated deterministically starting at `MSD-101` (`MSD-101`, `MSD-102`, ... based on max existing sequence or `100 + pk`).
- **Allowed Status Transitions:**
  - `OPEN` -> `DISPATCHED` (sets `dispatched_at = now()`)
  - `OPEN` -> `RESOLVED` (sets `resolved_at = now()` — fast close for false alarms/minor delays)
  - `DISPATCHED` -> `RESOLVED` (sets `resolved_at = now()`)
  - Disallowed: `RESOLVED` -> `OPEN` or `DISPATCHED` (returns `400 Bad Request`).

---

## 7. Duplicate-Submission Guardrail
When mobile signal drops mid-USSD, guides often redial immediately.
- **Window:** `3 minutes` (`180 seconds`) prior to `now()`.
- **Match Key:** Same `caller_phone` + same `incident_type` + `status == "OPEN"`.
- **Action on Duplicate Hit:**
  1. Do **not** create a second `Incident` row.
  2. Increment `duplicate_hits` on the existing open `Incident` (and upgrade `severity` only if the new submission is more severe, e.g., `HIGH` -> `CRITICAL`).
  3. **Suppress duplicate SMS blasts** to the Nairobi Operations Desk (log a `SUPPRESSED` audit note or avoid re-sending SMS).
  4. Return `END Existing open ticket <ticket_code> updated. Nairobi Ops already alerted. Stay safe.`
