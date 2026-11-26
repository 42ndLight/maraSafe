# MaraSafe Dispatch — Visual Styling & UI Design Guide

## 1. Design Philosophy: Clean Daylight Outdoor-Readable Theme
Safari dispatchers, lodge desks, and field managers often view screens in bright daylight or sun-lit offices. MaraSafe Dispatch uses a **high-contrast daylight editorial-utility aesthetic**—crisp paper-white surfaces, deep slate ink, subtle hairline borders, and disciplined semantic accents—avoiding dark-mode neon tropes or cluttered card-in-card chrome.

---

## 2. Color System (60-30-10 Budget)

### 60% Neutral Canvas
- **Page Canvas:** `#F8FAFC` (crisp daylight slate-white)
- **Primary Elevated Surface:** `#FFFFFF` (cards, incident rows, USSD simulator frame)
- **Subtle Inset Surface:** `#F1F5F9` (table headers, segmented filter tracks, input wells)

### 30% Structural Surfaces & Typography
- **Primary Ink:** `#0F172A` (high-contrast >= 14:1 on white)
- **Secondary Ink:** `#475569` (labels, metadata, park names)
- **Muted Ink:** `#64748B` (timestamps, placeholders)
- **Hairline Borders:** `#E2E8F0` (`1px solid` — single elevation depth; never double-nested cards or thick left accent bars)

### 10% High-Intent & Semantic Accents
- **Primary Action (Savanna Ranger Teal):** `#0F766E` (hover `#115E59`) — primary CTAs (`Open Live Ops Console`, `Dispatch Unit`, `Simulate USSD Incident`).
- **Secondary Accent (Warm Ochre):** `#B45309` — highlight indicators & USSD beacon accents.

### Semantic Severity & Status Badges (Color + Explicit Text Label Always)
Never rely on color alone. Every badge renders an explicit uppercase/title label with high WCAG AA contrast:

| Token | Background | Text | Border | Usage |
| :--- | :--- | :--- | :--- | :--- |
| `CRITICAL` | `#FEF2F2` | `#B91C1C` | `#FECACA` | Immediate medical/security emergencies |
| `HIGH` | `#FFFBEB` | `#B45309` | `#FDE68A` | Urgent vehicle breakdown / stranded guests |
| `MEDIUM` | `#F0F9FF` | `#0369A1` | `#BAE6FD` | Gate / route delays |
| `OPEN` | `#FEF2F2` | `#991B1B` | `#FECACA` | Awaiting Nairobi Ops triage |
| `DISPATCHED` | `#FFFBEB` | `#92400E` | `#FDE68A` | Recovery/ranger team en route |
| `RESOLVED` | `#ECFDF5` | `#065F46` | `#A7F3D0` | Incident closed |
| `SMS SENT` / `SIMULATED` | `#F0FDFA` | `#0F766E` | `#99F6E4` | Africa's Talking SMS audit proof |

---

## 3. Typography (2+1 Font Rule)
- **Display & Headings:** `Plus Jakarta Sans` (Weights `600`, `700`; `tracking-tight`, `text-wrap: balance`)
- **Body & Controls:** `DM Sans` (Weights `400`, `500`, `600`; `15px–16px` body, `1.5–1.6` line-height)
- **Telemetry, Ticket Codes, Coordinates & Phone Numbers:** `JetBrains Mono` with `font-variant-numeric: tabular-nums` for vertical alignment in tables and SMS logs.

---

## 4. Layout & Component Rules

### Top Navigation Bar (Strict 3-Zone Contract)
1. **Left (Brand Zone):** Single clean text wordmark `MaraSafe Dispatch` (no subtitle tags or status dots attached).
2. **Center (Nav Links):** Concise single-line links (`How USSD Works`, `National Parks`, `Live Console`, `Demo Login`).
3. **Right (Primary CTA):** Single action button (`Open Live Ops Console` on `/`; `Simulate USSD Incident` on `/dashboard`).

### Zero-Pill Metadata & Card Discipline
- **Static metadata** (park name, timestamps, phone numbers, coordinates) is rendered as clean unboxed text separated by typographic middots (`·`), **not** pill sandwiches.
- **Interactive filters** (`All`, `Open`, `Dispatched`, `Resolved`) use clean segmented `<button>` controls inside a `#F1F5F9` track.
- **No decorative pulsing dots**, no `//` code-comment headings, and no thick `border-l-4` accent stripes.

---

## 5. Page Architecture

### 1. Landing Page (`/`)
- **Hero Split (Desktop 1440px, `items-stretch`):**
  - **Left:** Clear headline (`Emergency safari dispatch when mobile data drops`), concise explanation of USSD -> Nairobi Ops SMS triage, and primary CTA (`Open Live Ops Console`) + secondary link (`Operator Demo Login`).
  - **Right:** Interactive **USSD Feature-Phone Preview** demonstrating the exact 3-step `*384*4582#` menu flow (`Type` -> `Severity` -> `Kenyan National Park`) wired to `POST /api/ussd/simulate/`.
- **Coverage & Proof Row:** Full-width 4-column strip showing the 4 seeded Kenyan National Parks (`Amboseli`, `Tsavo East`, `Lake Nakuru`, `Nairobi`), their gates, and GPS coordinates.
- **Operational Flow (01–03):** Clean numbered editorial steps explaining `01. Dial USSD Offline`, `02. Central Nairobi SMS Alert`, `03. Live Console Triage`.

### 2. Simulated Operator Login (`/login`)
- Publicly accessible hackathon demo login form accepting any email and password, explaining clearly that it simulates an operator session and leads straight to `/dashboard`.

### 3. Live Operations Dashboard (`/dashboard`)
- **Publicly Accessible:** Works directly with zero mandatory auth gate; displays current demo operator name if signed in via `/login`.
- **Top Summary Strip:** 4-column tabular KPI row (`Open Incidents`, `Critical Active`, `Dispatched`, `Resolved`).
- **Action Toolbar:** Search input, Status segmented filter (`All`, `Open`, `Dispatched`, `Resolved`), Severity filter, Auto-poll indicator (`Every 4s`), and **"Simulate USSD Incident"** trigger modal/drawer.
- **Main Workspace:** Clean single-elevation incident list/table showing `Ticket ID`, `Type & Severity`, `Park & Coordinates`, `Unit / Caller`, `SMS Alert Proof` (`Nairobi Ops`), and inline triage actions (`Dispatch` with note input, `Resolve`).

---

## 6. Mobile Responsiveness
- Minimum touch target `44px × 44px` on mobile controls.
- Sticky header capped well under `15%` of mobile viewport height.
- Incident table gracefully collapses into clean single-column stacked incident rows below `768px` without horizontal overflow.
