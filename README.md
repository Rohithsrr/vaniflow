# VaniFlow 🎙️
### Voice-Driven Agentic Workflow Automation for Indian MSME Kirana Shops
**Team VaaniX** | PS 02: Voice-Driven Agentic Workflow Automation

Built on **Google Gemini 3.8 Live API** (Vertex AI) + **FastAPI** + **PostgreSQL** + **React + TypeScript + Tailwind CSS**

---

## 🏆 What It Does

VaniFlow is a **vernacular voice-first order management system** for Indian kirana shop sales reps. Sales reps speak naturally in **Hinglish** (Hindi+English) or **Tenglish** (Telugu+English) to place orders, check stock, and manage the customer ledger — completely hands-free.

Key innovations:
- **Real-time barge-in**: Rep interrupts the AI mid-sentence to correct themselves
- **Deterministic AI/DB separation**: Gemini emits only structured tool calls; ALL business logic runs in FastAPI
- **Idempotency protection**: Prevents duplicate orders from noisy audio retries
- **Human-in-the-Loop (HITL)**: Credit-limit breaches pause safely for supervisor 1-click approval
- **Compensating reversals**: Cancel orders without ever deleting ledger rows — full audit trail
- **Street Noise Simulator**: Proves acoustic resilience during live judging

---

## 🗂️ Monorepo Structure

```
vaniflow/
├── backend/              # Python 3.12 + FastAPI + SQLAlchemy
│   ├── app/
│   │   ├── api/          # REST routes + WebSocket handler
│   │   ├── core/         # Config & settings
│   │   ├── db/           # Database models + seed data
│   │   ├── schemas/      # Pydantic schemas
│   │   └── services/     # OrderService (deterministic logic)
│   ├── tests/            # pytest test suite
│   └── main.py           # FastAPI entry point
├── frontend/             # React + TypeScript + Vite + Tailwind
│   └── src/
│       ├── components/   # UI components
│       ├── hooks/        # useVoiceSession (WebSocket + Audio)
│       ├── lib/          # API client
│       └── types/        # TypeScript types
└── deploy/               # Docker + GCP scripts
```

---

## ⚡ Local Development (5 minutes)

### Prerequisites
- Python 3.12+
- Node.js 20+
- A **Google AI Studio API key** (free at [aistudio.google.com](https://aistudio.google.com/apikey))

### 1. Backend Setup

```bash
cd backend
python -m venv venv
# Windows:
venv\Scripts\activate
# Mac/Linux:
source venv/bin/activate

pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env and set: GOOGLE_API_KEY=your_key_here

# Start the backend
uvicorn main:app --reload --port 8000
```

The backend starts at http://localhost:8000
- API docs: http://localhost:8000/docs
- Health: http://localhost:8000/api/v1/health
- DB auto-seeds with realistic Indian kirana data on first run

### 2. Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

Frontend starts at http://localhost:5173

---

## 🧪 Running Tests

```bash
cd backend
pytest tests/ -v
```

**Test Coverage:**
- ✅ Idempotency duplicate prevention
- ✅ Stock check (sufficient / insufficient)
- ✅ Credit limit breach → `PENDING_APPROVAL` state
- ✅ HITL approve / reject / modify quantity
- ✅ Compensating reversal (original row preserved + audit log)
- ✅ Customer lookup (fuzzy matching)

---

## ☁️ GCP Deployment (Demo Setup)

### Cost Guardrails
| Resource | Config | Est. Cost |
|----------|--------|-----------|
| Cloud Run | min=0, max=2, cpu=1, mem=512Mi | ~$0 idle, ~$0.10/hr active |
| Cloud SQL | db-f1-micro PostgreSQL | ~$0.015/hr |
| Vertex AI | Gemini 3.8 Live audio | ~$0.001/sec input, $0.004/sec output |
| **Demo Total** | 2-3 hr demo session | **~$5-15 USD** |
| **Hard Ceiling** | Well under limit | **< $80 USD** |

### Setup Commands

```bash
# 1. Set your project
export PROJECT_ID=your-gcp-project-id
gcloud config set project $PROJECT_ID

# 2. Enable Vertex AI
gcloud services enable aiplatform.googleapis.com

# 3. Deploy (builds image, creates Cloud SQL, deploys Cloud Run)
bash deploy/deploy_gcp.sh

# 4. After demo - ALWAYS run teardown to stop charges!
bash deploy/teardown_gcp.sh
```

### Environment Variables (Cloud Run)
- `USE_VERTEX_AI=true` — Use Vertex AI instead of API key
- `GOOGLE_CLOUD_PROJECT=your-project-id`
- `DATABASE_URL=postgresql+asyncpg://...` — Cloud SQL connection
- `SESSION_IDLE_TIMEOUT_SECONDS=300` — 5-min idle timeout (cost guardrail)

---

## 🎬 7-Step Live Demo Script (3 Minutes)

### Setup
1. Open VaniFlow at the demo URL
2. Click **Connect** to start voice session
3. Enable the **Street Noise Simulator** (proves acoustic resilience)

---

**STEP 1: Normal Order (Hinglish)**
> Say: *"Raju Kirana ko 10 crate oil bhej do"*

Watch the **Execution Trace** panel show:
- 👤 Customer Lookup → PASS
- 📦 Stock Check → PASS
- 💳 Credit Check → PASS
- Order status: `PENDING_CONFIRMATION`

---

**STEP 2: Barge-In & Correction**
> As agent starts reading back, interrupt with: *"Wait, 10 nahi, 15 crates. Udhaar pe."*

Watch transcript show `⚡ BARGE-IN` and agent immediately accepts the correction.

---

**STEP 3: Execution Trace** *(automatic)*

Judges see the full step-by-step validation in the Trace panel:
- Idempotency key check
- Stock verification
- Credit limit evaluation

---

**STEP 4: Credit Limit Breach**
> Say: *"Raju Kirana ko 20 crate oil udhaar pe do"*

(Raju Kirana is near credit limit — 20 crates × ₹1800 = ₹36,000 exceeds available credit)

HITL tab lights up with orange alert. Transaction pauses safely in `PENDING_APPROVAL`.

---

**STEP 5: 1-Click HITL Approval**

Switch to **HITL Queue** tab. Click **Approve & Commit**.

Agent automatically resumes and reads back the approval in the voice session.

---

**STEP 6: Voice Confirmation & Commit**

Agent reads back: *"Raju Kirana ke liye 20 crate cooking oil, udhaar pe, total ₹36,000. Confirm karna hai?"*

> Say: *"Haan, confirm karo"*

Watch **DB Inspector** show:
- Order status: `CONFIRMED`
- Inventory decremented
- Customer credit updated

---

**STEP 7: Compensating Reversal**
> Say: *"Ye order cancel kar do"* / *"Cancel that order"*

Watch DB Inspector show:
- **Original order row: `REVERSED`** (never deleted!)
- Reversal ledger entry created
- Audit log entry recorded
- Inventory and credit restored

---

## 🏗️ Architecture

```
                    ┌─────────────────────────────────────────────┐
                    │           React Frontend (5173)             │
                    │  Left: Voice App    Right: Supervisor HITL  │
                    └──────────────┬─────────────────────────────-┘
                                   │ WebSocket (PCM audio 16kHz)
                                   │ REST (dashboard, HITL actions)
                    ┌──────────────▼──────────────────────────────┐
                    │          FastAPI Backend (8000)             │
                    │                                             │
                    │  WebSocket Handler ──► Gemini 3.8 Live API │
                    │       ↓                    ↓ tool_calls     │
                    │  OrderService (deterministic business logic) │
                    │  - lookup_customer   (fuzzy name match)     │
                    │  - check_inventory   (stock validation)      │
                    │  - create_pending_order (idempotency+credit) │
                    │  - confirm_order     (commit to DB)          │
                    │  - reverse_order     (compensating reversal) │
                    └───────────────────┬─────────────────────────┘
                                        │ SQLAlchemy async
                    ┌───────────────────▼──────────────────────────┐
                    │  SQLite (local dev) / PostgreSQL (GCP)       │
                    │  Tables: orders, inventory, customers,        │
                    │          ledger_entries, audit_logs,          │
                    │          telemetry_sessions                   │
                    └──────────────────────────────────────────────┘
```

### AI vs Deterministic Separation (Critical Design Principle)

| Responsibility | Gemini Live API | FastAPI OrderService |
|----------------|-----------------|----------------------|
| Listen to Hinglish/Tenglish speech | ✅ | ❌ |
| Understand intent, extract entities | ✅ | ❌ |
| Decide credit limit policy | ❌ | ✅ |
| Write to database | ❌ | ✅ |
| Check idempotency | ❌ | ✅ |
| Validate stock levels | ❌ | ✅ |
| Generate spoken response | ✅ | ❌ |
| Handle barge-in / interruption | ✅ | ❌ |

---

## 🔑 Sample Data (Auto-Seeded)

**Customers:**
| Name | Credit Limit | Used | Available |
|------|-------------|------|-----------|
| Raju Kirana | ₹50,000 | ₹38,000 | ₹12,000 |
| Sri Lakshmi Stores | ₹75,000 | ₹20,000 | ₹55,000 |
| Balaji Mart | ₹1,00,000 | ₹55,000 | ₹45,000 |

**SKUs:**
| SKU | Product | Price |
|-----|---------|-------|
| OIL-CRATE-15L | Cooking Oil Crate (15L) | ₹1,800 |
| RICE-BAG-25KG | Basmati Rice 25kg Bag | ₹2,200 |
| DAL-TOOR-30KG | Toor Dal 30kg Sack | ₹3,600 |
| SUGAR-50KG | Sugar 50kg Bag | ₹2,100 |
| WHEAT-50KG | Wheat Flour 50kg Bag | ₹1,900 |

---

## 📊 Telemetry & Unit Economics

The dashboard tracks **real, measured** metrics (never hardcoded):

| Metric | Description |
|--------|-------------|
| Turn-Taking Latency | Time from user speech end → agent audio start |
| Backend Processing Latency | FastAPI tool execution time (sub-100ms) |
| Audio Input Seconds | Total mic audio sent to Gemini |
| Audio Output Seconds | Total agent speech generated |
| Cost per Session | (input_sec × $0.001) + (output_sec × $0.004) |

---

## 👥 Team VaaniX

Built with ❤️ for the **Build with Gemini Hackathon**
PS 02: Voice-Driven Agentic Workflow Automation

**Tech Stack:**
- Google Gemini 3.8 Live API (Vertex AI)
- FastAPI + SQLAlchemy + aiosqlite/asyncpg
- React 18 + TypeScript 5 + Vite + Tailwind CSS
- Cloud Run (cost-optimized) + Cloud SQL PostgreSQL

---

*"Kirana ki awaaz, technology ki taakat"* 🛒🎙️
