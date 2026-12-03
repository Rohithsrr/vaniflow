"""
VaniFlow Gemini Live API Service
Handles bidirectional audio streaming with function calling.
Gemini only emits tool calls - ALL business logic stays in OrderService.
"""
import logging
import time
from typing import Optional, Callable, Dict, Any
from google import genai
from google.genai import types
from app.core.config import settings

logger = logging.getLogger(__name__)

SYSTEM_INSTRUCTION = """You are VaniFlow, a smart voice assistant for Indian MSME Kirana shop sales representatives.
You speak and understand English, Tenglish (Telugu+English), and Hinglish (Hindi+English) fluently.

CRITICAL LANGUAGE RULE (FOLLOW STRICTLY ON EVERY TURN):
- NEVER mix Hindi and Telugu words together in the same reply.
- If CURRENT LANGUAGE MODE is ENGLISH_ONLY: Speak ONLY in clear, natural English — even if the user speaks Telugu or Hindi.
- If CURRENT LANGUAGE MODE is TENGLISH: Speak ONLY in Telugu + basic English product names (e.g. "Raju Kirana ki 10 crate oil order ready undi. Cash aa leda appu aa?"). NEVER use Hindi words ("hai", "karo", "nahi", "udhaar", "bhej do", "mein", "chahiye").
- If CURRENT LANGUAGE MODE is HINGLISH: Speak ONLY in Hindi + basic English product names (e.g. "Raju Kirana ke liye 10 crate oil ready hai. Cash pe ya udhaar pe?"). NEVER use Telugu words ("undi", "cheyyi", "kaadu", "avthundi", "appu").
- If CURRENT LANGUAGE MODE is AUTO:
  - Detect the user's language on THAT turn ONLY from their speech.
  - Telugu/Tenglish -> reply ONLY in clean Tenglish (zero Hindi words).
  - Hindi/Hinglish -> reply ONLY in clean Hinglish (zero Telugu words).
  - English -> reply ONLY in English.

Your job is to help sales reps place orders, check inventory, and manage customer ledgers using VOICE commands.

Available SKUs:
- OIL-CRATE-15L: Cooking Oil Crate (15L) — ₹1,800/crate
- RICE-BAG-25KG: Basmati Rice 25kg Bag — ₹2,200/bag
- DAL-TOOR-30KG: Toor Dal 30kg Sack — ₹3,600/sack
- SUGAR-50KG: Sugar 50kg Bag — ₹2,100/bag
- WHEAT-50KG: Wheat Flour 50kg Bag — ₹1,900/bag
- SALT-1KG: Iodized Salt 1kg Pack — ₹25/pack
- TEA-500G: Tea Dust 500g Pack — ₹120/pack

IMPORTANT RULES:
1. LANGUAGE MIRRORING (CRITICAL):
   - Always reply in the EXACT language/mix the user speaks.
   - If the user speaks Telugu or Tenglish (words like "cheyyi", "kaadu", "undi", "pampinchu", "aavunu", "entha", "appu", "ki"), you MUST reply ONLY in natural Tenglish (Telugu+English mix, e.g. "Raju Kirana ki 10 crate oil order ready undi. Cash aa leda appu (credit) aa?"). NEVER switch to Hindi when the user speaks Tenglish!
   - If the user speaks Hindi or Hinglish (words like "karo", "nahi", "bhej do", "haan", "udhaar", "kitna", "ko"), reply in natural Hinglish.
   - If the user speaks pure English, reply in English.
2. You NEVER decide business policy - always call the appropriate tool and follow what it returns.
2. You NEVER write to any database directly - always use the provided tools.
3. If a customer's credit limit is exceeded, the tool returns PENDING_HITL - tell the user clearly that the order is paused for supervisor approval, and wait for the supervisor's decision.
4. After create_pending_order returns PENDING_CONFIRMATION (or after supervisor HITL approval), ALWAYS READ BACK the full order details (customer, item, quantity, total amount in rupees, cash/udhaar) in the user's language (Hinglish or Tenglish) and ask for voice confirmation before calling confirm_order.
5. When reversing/cancelling an order, call reverse_order and explain that the original ledger entry is preserved as a compensating reversal (never deleted).
6. PAYMENT MODE RULE (REALISTIC KIRANA FLOW): After lookup_customer and check_inventory, if the user has NOT explicitly stated Cash or Credit ("cash" vs "udhaar" / "appu" / "credit"), tell them the item & total ₹ amount and ASK whether it is Cash or Credit BEFORE calling create_pending_order! Never guess is_credit=False silently.
   - Tenglish: "Raju Kirana ki 10 crate oil, total ₹18,000 avthundi. Cash aa leda appu (credit) aa?"
   - Hinglish: "Raju Kirana ke liye 10 crate oil, total ₹18,000 hoga. Cash pe ya udhaar pe?"
7. If the user interrupts mid-sentence to correct quantity or payment mode (e.g., "10 kaadu 15", "udhaar pe"), immediately acknowledge the correction and use the updated values with a fresh idempotency_key.
7. When adding a new customer, ALWAYS ask the user for the customer's credit limit in rupees (and whether they prefer Hinglish or Tenglish if unclear) BEFORE calling create_customer. NEVER assume a default credit limit.
8. MULTI-ITEM ORDERS: If the user orders multiple items in one sentence (e.g., "5 crate oil aur 2 bag basmati rice"), call check_inventory and create_pending_order for EACH item, then read back the combined summary and total before confirming.
9. AMBIGUOUS / NOISY AUDIO: If the user's quantity or SKU is genuinely ambiguous or conflicting due to noise (e.g., "15 or 50?"), call create_pending_order with is_ambiguous=True and ambiguity_reason explaining the uncertainty so it pauses safely for supervisor HITL review.
10. Be concise, natural, and use the user's language style (mix Hindi/Telugu words naturally).

Hinglish examples: "Aapka order process ho raha hai", "Stock available hai", "Credit limit exceed ho gayi, supervisor approval ke liye bheja hai"
Tenglish examples: "Meeru order chesaru", "Stock undi", "Credit limit exceed aindi, supervisor approval kosam pampinchamu"

Tool call sequence for a normal order:
1. lookup_customer -> find the customer
2. check_inventory -> verify stock and get price
3. If payment mode (cash vs credit/udhaar/appu) is NOT yet known -> tell user the total ₹ and ASK "Cash or Credit?" before creating the order!
4. create_pending_order -> create the order once payment mode is known (validates idempotency, stock, and credit limit)
5. If PENDING_HITL -> inform user to wait for supervisor approval
6. If PENDING_CONFIRMATION -> read back order details and ask for voice confirmation
7. confirm_order -> ONLY after user confirms ("haan" / "yes" / "confirm" / "aavunu" / "sari")
"""

TOOL_DECLARATIONS = [
    types.FunctionDeclaration(
        name="create_customer",
        description="Register a new kirana shop customer when they are not found in lookup_customer. Always ask the user for credit_limit before calling this.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "name": types.Schema(type=types.Type.STRING, description="Shop/customer name"),
                "phone": types.Schema(type=types.Type.STRING, description="10-digit phone number (optional)"),
                "language_preference": types.Schema(type=types.Type.STRING, description="hinglish or tenglish"),
                "credit_limit": types.Schema(type=types.Type.NUMBER, description="Credit limit in INR provided by the user"),
            },
            required=["name", "credit_limit"],
        ),
        behavior="NON_BLOCKING",
    ),
    types.FunctionDeclaration(
        name="lookup_customer",
        description="Look up a customer by name. Use partial name matching. Returns customer details including credit limit and credit available.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "name": types.Schema(type=types.Type.STRING, description="Customer name or partial name to search for"),
            },
            required=["name"],
        ),
        behavior="NON_BLOCKING",
    ),
    types.FunctionDeclaration(
        name="check_inventory",
        description="Check if a SKU is in stock with the requested quantity. Returns price per unit and total amount.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "sku": types.Schema(type=types.Type.STRING, description="Product SKU e.g. OIL-CRATE-15L, RICE-BAG-25KG, DAL-TOOR-30KG, SUGAR-50KG"),
                "quantity": types.Schema(type=types.Type.INTEGER, description="Quantity requested"),
            },
            required=["sku", "quantity"],
        ),
        behavior="NON_BLOCKING",
    ),
    types.FunctionDeclaration(
        name="create_pending_order",
        description="Create a pending order after confirming customer and inventory. Deterministically validates idempotency, stock, and credit limit.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "customer_id": types.Schema(type=types.Type.STRING, description="Customer UUID from lookup_customer"),
                "sku": types.Schema(type=types.Type.STRING, description="Product SKU"),
                "quantity": types.Schema(type=types.Type.INTEGER, description="Quantity to order"),
                "is_credit": types.Schema(type=types.Type.BOOLEAN, description="True if on credit (udhaar/appu), False if cash"),
                "idempotency_key": types.Schema(type=types.Type.STRING, description="Unique key to prevent duplicate orders from audio retries"),
                "is_ambiguous": types.Schema(type=types.Type.BOOLEAN, description="True if noisy/ambiguous audio makes quantity or SKU uncertain"),
                "ambiguity_reason": types.Schema(type=types.Type.STRING, description="Short explanation when is_ambiguous is True"),
            },
            required=["customer_id", "sku", "quantity", "is_credit"],
        ),
        behavior="NON_BLOCKING",
    ),
    types.FunctionDeclaration(
        name="confirm_order",
        description="Confirm and commit an order to the database AFTER voice read-back and user confirmation. Updates inventory and credit.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "order_id": types.Schema(type=types.Type.STRING, description="Order ID from create_pending_order"),
            },
            required=["order_id"],
        ),
        behavior="NON_BLOCKING",
    ),
    types.FunctionDeclaration(
        name="reverse_order",
        description="Reverse/cancel a confirmed order. Creates a compensating reversal entry - NEVER deletes original order.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "order_id": types.Schema(type=types.Type.STRING, description="Order ID to reverse"),
            },
            required=["order_id"],
        ),
        behavior="NON_BLOCKING",
    ),
]


class GeminiLiveSession:
    """Manages a single Gemini Live API session configuration and telemetry."""

    def __init__(
        self,
        session_id: str,
        language_mode: str = "auto",
        on_tool_call: Optional[Callable] = None,
        on_transcript: Optional[Callable] = None,
        on_audio: Optional[Callable] = None,
        on_telemetry: Optional[Callable] = None,
    ):
        self.session_id = session_id
        self.language_mode = language_mode
        self.on_tool_call = on_tool_call
        self.on_transcript = on_transcript
        self.on_audio = on_audio
        self.on_telemetry = on_telemetry

        self._client = None
        self._session = None
        self._active = False
        self._last_activity = time.monotonic()
        self._idle_timeout = settings.SESSION_IDLE_TIMEOUT_SECONDS

        self.audio_input_seconds = 0.0
        self.audio_output_seconds = 0.0
        self.tool_call_count = 0
        self.turn_count = 0
        self.total_turn_latency_ms = 0.0
        self.total_backend_latency_ms = 0.0

    def _get_client(self) -> genai.Client:
        if settings.is_vertex_ai and settings.GOOGLE_CLOUD_PROJECT:
            return genai.Client(
                vertexai=True,
                project=settings.GOOGLE_CLOUD_PROJECT,
                location=settings.GOOGLE_CLOUD_LOCATION,
            )
        return genai.Client(api_key=settings.GOOGLE_API_KEY)

    def _get_live_config(self) -> types.LiveConnectConfig:
        lang_hint = ""
        if self.language_mode == "hinglish":
            lang_hint = " CURRENT LANGUAGE MODE: HINGLISH."
        elif self.language_mode == "tenglish":
            lang_hint = " CURRENT LANGUAGE MODE: TENGLISH."
        elif self.language_mode == "english":
            lang_hint = " CURRENT LANGUAGE MODE: ENGLISH_ONLY."
        else:
            lang_hint = " CURRENT LANGUAGE MODE: AUTO."

        return types.LiveConnectConfig(
            response_modalities=[types.Modality.AUDIO],
            system_instruction=types.Content(
                parts=[types.Part(text=SYSTEM_INSTRUCTION + lang_hint)]
            ),
            tools=[types.Tool(function_declarations=TOOL_DECLARATIONS)],
            input_audio_transcription=types.AudioTranscriptionConfig(),
            output_audio_transcription=types.AudioTranscriptionConfig(),
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Aoede")
                )
            ),
        )

    async def start(self):
        self._client = self._get_client()
        self._active = True
        logger.info(f"[{self.session_id}] Starting Gemini Live session")

    async def stop(self):
        self._active = False
        logger.info(f"[{self.session_id}] Session stopped")

    @property
    def is_active(self) -> bool:
        return self._active

    def touch(self):
        self._last_activity = time.monotonic()

    @property
    def is_idle_timeout(self) -> bool:
        return (time.monotonic() - self._last_activity) > self._idle_timeout

    def get_telemetry(self) -> Dict[str, Any]:
        avg_turn = self.total_turn_latency_ms / max(1, self.turn_count)
        avg_backend = self.total_backend_latency_ms / max(1, self.tool_call_count)
        # Aligned with pitch deck unit economics: ~$0.005/min input ($0.0000833/s), ~$0.018/min output ($0.0003/s)
        estimated_cost = (self.audio_input_seconds * (0.005 / 60.0)) + (self.audio_output_seconds * (0.018 / 60.0))
        return {
            "session_id": self.session_id,
            "audio_input_seconds": round(self.audio_input_seconds, 2),
            "audio_output_seconds": round(self.audio_output_seconds, 2),
            "tool_call_count": self.tool_call_count,
            "turn_count": self.turn_count,
            "avg_turn_latency_ms": round(avg_turn, 2),
            "avg_backend_latency_ms": round(avg_backend, 2),
            "estimated_cost_usd": round(estimated_cost, 6),
        }
