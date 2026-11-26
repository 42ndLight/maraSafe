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

## 3. USSD Navigation & Session Rules
Africa's Talking passes cumulative `*`-delimited user inputs in `text` (e.g. `""` -> `"1"` -> `"1*2"` -> `"1*2*1"` -> `"1*2*1*KDG 412A"`).

1. **Step 1 (`len(parts) == 0`):** Prompt for Incident Type (`1`, `2`, `3`).
   - Invalid input -> `CON Invalid option. Select incident type:\n1. Vehicle Breakdown\n2. Medical / Security\n3. Gate / Route Delay`
2. **Step 2 (`len(parts) == 1`):** Prompt for Severity (`1`, `2`, `3`).
   - Invalid input -> `CON Invalid severity.\n1. Critical (Immediate)\n2. High (Urgent)\n3. Medium (Standard)`
3. **Step 3 (`len(parts) == 2`):** Prompt for Numbered National Park & Gate (`1`..`N`: Amboseli, Tsavo East, Lake Nakuru, Nairobi).
   - Invalid input -> Re-display numbered park list with `CON Invalid park selection...`.
4. **Step 4 (`len(parts) == 3`):** Prompt for Vehicle Plate Number (manual entry, e.g., `KDG 412A`, or `0` to skip/auto-resolve from caller number):
   - `CON Enter vehicle plate (e.g. KDG 412A) or 0 if unknown:`
5. **Submission (`len(parts) == 4`):**
   - Validate selections (`type`, `severity`, `park_location`, `plate`).
   - Create (or deduplicate) the `Incident`, trigger central Nairobi Ops SMS, and return `END` with the human-readable `ticket_code` (`MSD-101`).
   - If `len(parts) > 4`, reject cleanly with `END Invalid session input. Please redial.`

---

## 4. Unregistered Caller & Vehicle Plate Handling
- Incoming `phoneNumber` is normalized to E.164 (`+254...`).
- Manually entered `reported_plate` (if not `"0"`) is normalized uppercase (e.g., `"KDG 412A"`).
- System checks `Guide` by `phoneNumber` and `Vehicle` by `reported_plate` (falling back to `guide.vehicle` if `0` was entered):
  - If a registered `Vehicle` is matched, `vehicle` is linked, `unit_label = vehicle.plate_number`, and `is_unregistered_unit = False`.
  - If no seeded `Vehicle` matches, the report is **still accepted immediately**: `unit_label = reported_plate` (or `"UNREGISTERED_UNIT"` if `0`/blank) and `is_unregistered_unit = True`.
  - `caller_phone` is preserved on the `Incident` and included in the SMS alert so Nairobi Ops can call back or verify the driver.

---

## 5. SMS Recipient Routing & Payload Rules
- **Central Operations Alert (On Creation):** Every newly created incident dispatches an SMS alert **to the central Nairobi Operations Desk** (`ResponderContact` marked `is_primary=True, is_active=True`, falling back to `NAIROBI_OPS_PHONE` from `.env`).
- **Guide Confirmation SMS (On `DISPATCHED`):** When an operator transitions a ticket to `DISPATCHED`, `notify_guide` defaults to `True`, sending an SMS back to `caller_phone` with the ticket code, ETA (`15`, `30`, or `45` mins), and dispatch note so the guide knows help is on the way.
- **Triage Metadata in Nairobi Ops SMS:** Includes `ticket_code`, `severity`, `incident_type`, `unit_label`, `caller_phone`, Park & Gate name + **GPS coordinates** (`lat, lon`), and timestamp (`HH:MM EAT`).
- **Fault Tolerance:** Failures or missing credentials log `SIMULATED` or `FAILED` in `SmsAlertLog` and never block `Incident` persistence or USSD `END` confirmation.

---

## 6. Ticket ID & Status Lifecycle Rules
- **Sequential Human Ticket Codes:** Generated deterministically starting at `MSD-101` (`MSD-101`, `MSD-102`, ... based on max existing sequence or `100 + pk`).
- **Allowed Status Transitions:**
  - `OPEN` -> `DISPATCHED` (sets `dispatched_at = now()`, saves `dispatch_notes` and `eta_minutes` in `{15, 30, 45}`)
  - `OPEN` -> `RESOLVED` (sets `resolved_at = now()`)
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
