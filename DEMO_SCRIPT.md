# VaniFlow — 3-Minute Winning Demo Recording Script & Checklist
**Team VaaniX | PS 02: Voice-Driven Agentic Workflow Automation**

---

## Pre-Recording Checklist (2 Minutes Before Recording)

1. **Reset Demo State**:
   - Open the app (`http://localhost:5173/` or your Cloud Run URL).
   - Go to **DB Inspector** tab → click **Reset Demo** so `Raju Kirana` has `₹38,000 / ₹50,000` used (`₹12,000` available) and `OIL-CRATE-15L` has `120` in stock.
   - Switch the Right Panel back to **Execution Trace** tab.
2. **Audio Setup**:
   - Wear **headphones/earbuds** (prevents speaker audio from looping into the mic).
   - Set **Language Mode** to **`Auto (HI/TE)`** (or **`Tenglish`** for Steps 1–2, then **`Auto`**).
   - Optional: Have a YouTube/phone clip of *"Indian street market / kirana shop background noise"* ready at low-to-medium volume, **AND** toggle **Street Noise Simulator ON** in the Left Panel (25–30%) so judges see both synthetic and real ambient noise handling.
3. **Screen Layout**:
   - Record full browser window at `1920x1080` or `1280x800` so both the **Field Voice App (Left)** and **Supervisor Dashboard (Right)** are clearly visible.

---

## 0:00 – 0:25 | Hook & Architecture (25 sec)
**Action**: Click **Connect** → show `Live Session Active` green badge.

**What to Say (to the camera/mic narration)**:
> *"Hi, I'm Rohith from Team VaaniX. This is VaniFlow — a vernacular voice-to-action workflow engine built on Gemini 3.8 Live API on Vertex AI, FastAPI, and PostgreSQL for Indian MSME kirana field reps."*
> *"Notice two things: on the left is our hands-free field voice app with a live Street Noise Simulator turned ON; on the right is our Supervisor Dashboard showing real-time tool traces, HITL approvals, and measured cost-per-order telemetry. Gemini never writes SQL — FastAPI deterministically validates every rule."*

---

## 0:25 – 0:55 | Step 1 & 2: Tenglish Order + Mid-Sentence Barge-In Under Noise (30 sec)
**Action**:
- Ensure **Street Noise Simulator** is **ON** (`25%`).
- Click **Start Recording**.

**Speak in Tenglish**:
> *"Raju Kirana ki 10 crate oil order cheyyi."*

**Wait ~1 second as VaniFlow starts speaking its reply, then INTERRUPT mid-sentence (Barge-In)**:
> *"Wait, 10 kaadu, 15 crates! Udhaar pe!"* (or *"15 crates, appu meeda!"*)

**What Judges See**:
- `⚡ BARGE-IN` marker in the Live Transcript (agent audio stops immediately).
- Agent switches cleanly to the corrected quantity (`15 crates`, `₹27,000`, on credit).
- In **Execution Trace**: `Customer Lookup (PASS)` → `Stock Check (PASS)` → `Create Order` with `IDEMPOTENCY_CHECK (PASS)` → `CREDIT_LIMIT_CHECK (PAUSED_FOR_HITL)` because `₹27,000 > ₹12,000` available credit!

---

## 0:55 – 1:35 | Step 3, 4 & 5: Policy Pause & 1-Click HITL Approval (40 sec)
*(Note: If your 15-crate `appu` order already triggered `HITL Queue (1)`, point straight to it! If you did 5 crates cash first, place a 20-crate udhaar order now to trigger it.)*

**Action**:
1. Point out the orange **`1 Awaiting Approval`** badge in the header and the **`CREDIT_LIMIT_CHECK: PAUSED_FOR_HITL`** step in **Execution Trace**.
2. Click the **`HITL Queue (1)`** tab.
3. Point to the card showing **Raju Kirana**, **₹27,000** (or **₹36,000**), and **CREDIT LIMIT BREACH**.
4. Click **`Approve & Commit`**.

**What to Say**:
> *"Instead of letting the AI hallucinate or bypass credit policy, FastAPI paused this order in `PENDING_APPROVAL`. As the supervisor, I click **Approve & Commit** once — watch how the backend immediately resumes the live Gemini voice session."*

**What Judges Hear**:
- VaniFlow automatically speaks back in Tenglish/Hinglish reading out the approved order and asking for final voice confirmation.

---

## 1:35 – 2:05 | Step 6: Spoken Read-Back & Commit in Hinglish/Tenglish (30 sec)
**Action**:
- Speak into the mic to confirm:
  > *"Aavunu, confirm cheyyi"* (or *"Haan, confirm karo"*)
- Switch Right Panel to **`DB Inspector`** tab.

**What Judges See**:
- Agent calls `confirm_order` → order status transitions to **`CONFIRMED`**.
- In **DB Inspector**:
  - **Orders**: `Raju Kirana | OIL-CRATE-15L | 15 | ₹27,000 | Udhaar | CONFIRMED`
  - **Inventory**: `OIL-CRATE-15L` stock dropped from `120` to `105`.
  - **Customers (Credit)**: `Raju Kirana` credit used increased (`₹38,000 → ₹65,000`).

---

## 2:05 – 2:35 | Step 7: Transaction-Safe Compensating Reversal ("Undo") (30 sec)
**Action**:
- Stay on **`DB Inspector`** tab so judges watch the tables update live.
- Speak in Hinglish (shows bilingual switching in the same session!):
  > *"Ye order cancel kar do"*

**What Judges See & What to Say**:
- Agent calls `reverse_order` and confirms aloud.
- Point to **DB Inspector**:
  > *"Look at the Orders table — we NEVER delete the committed ledger row. The original order stays immutable with status **`REVERSED`**, inventory is restored back to **`120`**, credit is restored to **`₹38,000`**, and **`ORDER_REVERSED`** is recorded in the Audit Log."*

---

## 2:35 – 3:00 | Measured Telemetry & Closing (25 sec)
**Action**:
- Click the **`Telemetry`** tab.

**What to Say**:
> *"Finally, here is our live measured telemetry — real turn-taking latency, sub-100ms FastAPI backend validation, total audio input/output seconds, and measured cost per completed order in rupees and USD — validating our unit economics on Google Cloud Run and Vertex AI. Thank you!"*
