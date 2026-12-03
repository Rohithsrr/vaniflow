"""
VaniFlow WebSocket handler for Gemini Live API bidirectional audio.
"""
import asyncio
import base64
import logging
import time
from datetime import datetime, timezone
from typing import Dict, Optional
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from google import genai
from google.genai import types
from app.core.config import settings
from app.db.database import AsyncSessionLocal
from app.db.models import TelemetrySession
from app.services.order_service import OrderService
from app.services.gemini_service import TOOL_DECLARATIONS, SYSTEM_INSTRUCTION

logger = logging.getLogger(__name__)
ws_router = APIRouter()

# Active sessions registry: session_id -> dict(websocket, gemini_session, language_mode, last_activity)
active_sessions: Dict[str, dict] = {}


async def notify_session_hitl(session_id: str, hitl_result: dict):
    """Notify an active voice session when a supervisor resolves a HITL approval."""
    session_entry = active_sessions.get(session_id)
    if not session_entry:
        return

    websocket = session_entry.get("websocket")
    gemini_session = session_entry.get("gemini_session")
    action = hitl_result.get("action_taken", "approve")
    order_id = hitl_result.get("order_id")
    customer_name = hitl_result.get("customer_name", "Customer")
    sku = hitl_result.get("sku", "")
    qty = hitl_result.get("quantity", 0)
    total = hitl_result.get("total_amount", 0)

    if websocket:
        try:
            await websocket.send_json({
                "type": "hitl_resolved",
                "result": hitl_result,
            })
        except Exception as e:
            logger.warning(f"[{session_id}] Failed to send hitl_resolved to WS: {e}")

    if gemini_session:
        try:
            custom_notes = (hitl_result.get("custom_notes") or "").strip()
            note_instruction = (
                f' Supervisor note: "{custom_notes}". You MUST also convey this supervisor note clearly to the user.'
                if custom_notes else ""
            )
            if action == "approve":
                prompt = (
                    f"[SYSTEM NOTIFICATION: Supervisor has APPROVED order {order_id} for "
                    f"{customer_name} ({qty} x {sku}, total Rs {total:.0f}).{note_instruction} "
                    f"Read back the final order details in the active language and ask for voice confirmation to commit.]"
                )
            else:
                prompt = (
                    f"[SYSTEM NOTIFICATION: Supervisor has REJECTED order {order_id} for {customer_name}.{note_instruction} "
                    f"Inform the user politely in the active language.]"
                )
            await gemini_session.send_client_content(
                turns=types.Content(role="user", parts=[types.Part(text=prompt)]),
                turn_complete=True,
            )
        except Exception as e:
            logger.warning(f"[{session_id}] Failed to notify Gemini Live of HITL resolution: {e}")


async def handle_tool_call(
    tool_name: str,
    tool_args: dict,
    session_id: str,
    db: AsyncSession,
) -> dict:
    """Route tool calls from Gemini to deterministic OrderService."""
    svc = OrderService(db)
    start = time.monotonic()

    try:
        if tool_name == "create_customer":
            result = await svc.create_customer(
                name=tool_args.get("name", ""),
                phone=tool_args.get("phone"),
                language_preference=tool_args.get("language_preference", "hinglish"),
                credit_limit=float(tool_args.get("credit_limit", 50000.0)),
            )
        elif tool_name == "lookup_customer":
            result = await svc.lookup_customer(tool_args.get("name", ""))
        elif tool_name == "check_inventory":
            result = await svc.check_inventory(
                tool_args.get("sku", ""),
                tool_args.get("quantity", 1)
            )
        elif tool_name == "create_pending_order":
            result = await svc.create_pending_order(
                customer_id=tool_args["customer_id"],
                sku=tool_args["sku"],
                quantity=tool_args["quantity"],
                is_credit=tool_args.get("is_credit", False),
                session_id=session_id,
                idempotency_key=tool_args.get("idempotency_key"),
                is_ambiguous=tool_args.get("is_ambiguous", False),
                ambiguity_reason=tool_args.get("ambiguity_reason"),
            )
        elif tool_name == "confirm_order":
            result = await svc.confirm_order(tool_args["order_id"], session_id)
        elif tool_name == "reverse_order":
            result = await svc.reverse_order(tool_args["order_id"], session_id)
        else:
            result = {"error": f"Unknown tool: {tool_name}"}

        result["_backend_latency_ms"] = round((time.monotonic() - start) * 1000, 2)
        return result
    except Exception as e:
        logger.error(f"Tool call error [{tool_name}]: {e}", exc_info=True)
        return {"error": str(e), "tool": tool_name}


@ws_router.websocket("/ws/voice/{session_id}")
async def voice_websocket(websocket: WebSocket, session_id: str, language: str = "auto"):
    await websocket.accept()
    logger.info(f"[{session_id}] WebSocket connected (language={language})")

    language_mode = language if language in ("auto", "hinglish", "tenglish", "english") else "auto"
    db_session = None
    telemetry_record = None
    turn_start: Optional[float] = None

    try:
        db_session = AsyncSessionLocal()

        existing_tel = await db_session.execute(
            select(TelemetrySession).where(TelemetrySession.session_id == session_id)
        )
        telemetry_record = existing_tel.scalar_one_or_none()
        if telemetry_record:
            telemetry_record.is_active = True
            telemetry_record.ended_at = None
            telemetry_record.language_mode = language_mode
        else:
            telemetry_record = TelemetrySession(
                session_id=session_id,
                language_mode=language_mode,
            )
            db_session.add(telemetry_record)
        await db_session.commit()

        if settings.is_vertex_ai and settings.GOOGLE_CLOUD_PROJECT:
            client = genai.Client(
                vertexai=True,
                project=settings.GOOGLE_CLOUD_PROJECT,
                location=settings.GOOGLE_CLOUD_LOCATION,
            )
            translate_client = genai.Client(
                vertexai=True,
                project=settings.GOOGLE_CLOUD_PROJECT,
                location="global",
            )
        else:
            client = genai.Client(api_key=settings.GOOGLE_API_KEY)
            translate_client = client

        lang_hint = ""
        if language_mode == "hinglish":
            lang_hint = "\n\nCURRENT LANGUAGE MODE: HINGLISH. You MUST respond ONLY in Hinglish (Hindi+English mix)."
        elif language_mode == "tenglish":
            lang_hint = "\n\nCURRENT LANGUAGE MODE: TENGLISH. You MUST respond ONLY in Tenglish (Telugu+English mix, e.g., 'Meeru order chesaru', 'Confirm cheyyala?'). NEVER use Hindi."
        elif language_mode == "english":
            lang_hint = "\n\nCURRENT LANGUAGE MODE: ENGLISH_ONLY. You MUST respond ONLY in clear English, regardless of what language the user speaks."
        else:
            lang_hint = "\n\nCURRENT LANGUAGE MODE: AUTO. Detect whether the user is speaking Telugu/Tenglish, Hindi/Hinglish, or English and reply in that EXACT language. Never reply in Hindi if the user speaks Telugu/Tenglish."

        live_config = types.LiveConnectConfig(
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

        async with client.aio.live.connect(
            model=settings.GEMINI_LIVE_MODEL,
            config=live_config
        ) as gemini_session:
            active_sessions[session_id] = {
                "websocket": websocket,
                "gemini_session": gemini_session,
                "language_mode": language_mode,
                "last_activity": time.monotonic(),
            }

            async def send_to_client(msg: dict):
                try:
                    await websocket.send_json(msg)
                except Exception as e:
                    logger.warning(f"[{session_id}] Failed to send to client: {e}")

            async def translate_and_send(role: str, text: str):
                clean = text.strip()
                if not clean:
                    return
                try:
                    resp = await translate_client.aio.models.generate_content(
                        model="gemini-3.5-flash",
                        contents=(
                            "Translate this Indian kirana sales message (Telugu, Tenglish, Hindi, Hinglish, or English) "
                            "into a single concise English sentence. Output ONLY the English text—no quotes, no notes, no markdown.\n\n"
                            f"{clean}"
                        ),
                    )
                    english = (resp.text or "").strip().strip('"').strip("'")
                    if english and english.lower() != clean.lower():
                        await send_to_client({
                            "type": "transcript_translation",
                            "role": role,
                            "english": english,
                        })
                except Exception as e:
                    logger.warning(f"[{session_id}] Translation failed: {e}")

            user_turn_buf: list[str] = []
            agent_turn_buf: list[str] = []

            async def gemini_receive_loop():
                nonlocal turn_start
                while True:
                    async for response in gemini_session.receive():
                        if session_id in active_sessions:
                            active_sessions[session_id]["last_activity"] = time.monotonic()

                        content = response.server_content
                        if content:
                            if content.model_turn:
                                for part in content.model_turn.parts:
                                    if part.inline_data:
                                        audio_b64 = base64.b64encode(part.inline_data.data).decode()
                                        audio_secs = len(part.inline_data.data) / (24000 * 2)
                                        if telemetry_record:
                                            telemetry_record.audio_output_seconds += audio_secs
                                        await send_to_client({
                                            "type": "audio_output",
                                            "data": audio_b64,
                                            "mime_type": "audio/pcm;rate=24000",
                                        })

                            if content.input_transcription:
                                turn_start = time.monotonic()
                                chunk = content.input_transcription.text
                                if chunk:
                                    user_turn_buf.append(chunk)
                                await send_to_client({
                                    "type": "transcript_user",
                                    "text": chunk,
                                    "is_final": True,
                                })

                            if content.output_transcription:
                                if user_turn_buf:
                                    full_user = "".join(user_turn_buf)
                                    user_turn_buf.clear()
                                    asyncio.create_task(translate_and_send("user", full_user))
                                chunk = content.output_transcription.text
                                if chunk:
                                    agent_turn_buf.append(chunk)
                                await send_to_client({
                                    "type": "transcript_agent",
                                    "text": chunk,
                                    "is_final": True,
                                })

                            if content.interrupted:
                                agent_turn_buf.clear()
                                await send_to_client({"type": "interrupted"})
                                logger.info(f"[{session_id}] Barge-in detected")

                            if content.turn_complete:
                                if user_turn_buf:
                                    full_user = "".join(user_turn_buf)
                                    user_turn_buf.clear()
                                    asyncio.create_task(translate_and_send("user", full_user))
                                if agent_turn_buf:
                                    full_agent = "".join(agent_turn_buf)
                                    agent_turn_buf.clear()
                                    asyncio.create_task(translate_and_send("agent", full_agent))
                                if turn_start:
                                    latency = (time.monotonic() - turn_start) * 1000
                                    if telemetry_record:
                                        telemetry_record.turn_count = (telemetry_record.turn_count or 0) + 1
                                        telemetry_record.total_turn_latency_ms = (telemetry_record.total_turn_latency_ms or 0) + latency
                                    await send_to_client({
                                        "type": "turn_complete",
                                        "turn_latency_ms": round(latency, 2),
                                    })
                                    turn_start = None

                        if response.tool_call:
                            for fc in response.tool_call.function_calls:
                                tool_name = fc.name
                                tool_args = dict(fc.args) if fc.args else {}
                                tool_call_id = fc.id

                                if telemetry_record:
                                    telemetry_record.tool_call_count = (telemetry_record.tool_call_count or 0) + 1

                                await send_to_client({
                                    "type": "tool_call_start",
                                    "tool_name": tool_name,
                                    "args": tool_args,
                                    "tool_call_id": tool_call_id,
                                })

                                backend_start = time.monotonic()
                                tool_result = await handle_tool_call(tool_name, tool_args, session_id, db_session)
                                backend_latency = (time.monotonic() - backend_start) * 1000

                                if telemetry_record:
                                    telemetry_record.total_backend_latency_ms = (telemetry_record.total_backend_latency_ms or 0) + backend_latency
                                    if tool_result.get("status") == "CONFIRMED":
                                        telemetry_record.orders_completed = (telemetry_record.orders_completed or 0) + 1
                                    elif tool_result.get("status") == "ERROR":
                                        telemetry_record.orders_failed = (telemetry_record.orders_failed or 0) + 1

                                await send_to_client({
                                    "type": "tool_call_result",
                                    "tool_name": tool_name,
                                    "result": tool_result,
                                    "backend_latency_ms": round(backend_latency, 2),
                                    "tool_call_id": tool_call_id,
                                })

                                await gemini_session.send_tool_response(
                                    function_responses=[
                                        types.FunctionResponse(
                                            id=tool_call_id,
                                            name=tool_name,
                                            response=tool_result,
                                            scheduling=types.FunctionResponseScheduling.WHEN_IDLE,
                                        )
                                    ]
                                )

                                if tool_result.get("status") == "PENDING_HITL":
                                    await send_to_client({
                                        "type": "hitl_required",
                                        "order_id": tool_result.get("order_id"),
                                        "customer_name": tool_result.get("customer_name"),
                                        "total_amount": tool_result.get("total_amount"),
                                        "credit_shortfall": tool_result.get("credit_shortfall"),
                                        "hitl_reason": tool_result.get("hitl_reason"),
                                    })

                        try:
                            await db_session.commit()
                        except Exception:
                            pass

            receive_task = asyncio.create_task(gemini_receive_loop())

            async def check_idle():
                while session_id in active_sessions:
                    await asyncio.sleep(30)
                    last = active_sessions.get(session_id, {}).get("last_activity", time.monotonic())
                    if time.monotonic() - last > settings.SESSION_IDLE_TIMEOUT_SECONDS:
                        logger.info(f"[{session_id}] Idle timeout - closing session")
                        await send_to_client({"type": "session_timeout", "reason": "5-minute idle timeout"})
                        receive_task.cancel()
                        break

            idle_task = asyncio.create_task(check_idle())

            try:
                while True:
                    data = await websocket.receive_json()
                    msg_type = data.get("type")
                    if session_id in active_sessions:
                        active_sessions[session_id]["last_activity"] = time.monotonic()

                    if msg_type == "audio_input":
                        audio_b64 = data.get("data", "")
                        if audio_b64:
                            audio_bytes = base64.b64decode(audio_b64)
                            audio_secs = len(audio_bytes) / (16000 * 2)
                            if telemetry_record:
                                telemetry_record.audio_input_seconds += audio_secs
                            await gemini_session.send_realtime_input(
                                audio=types.Blob(data=audio_bytes, mime_type="audio/pcm;rate=16000")
                            )

                    elif msg_type == "audio_stream_end":
                        await gemini_session.send_realtime_input(audio_stream_end=True)

                    elif msg_type == "set_language":
                        language_mode = data.get("language", "auto")
                        if session_id in active_sessions:
                            active_sessions[session_id]["language_mode"] = language_mode
                        if telemetry_record:
                            telemetry_record.language_mode = language_mode
                        if language_mode == "tenglish":
                            lang_msg = "[SYSTEM: User selected Tenglish mode. From now on, reply ONLY in Tenglish (Telugu+English mix), NEVER Hindi.]"
                        elif language_mode == "hinglish":
                            lang_msg = "[SYSTEM: User selected Hinglish mode. From now on, reply ONLY in Hinglish (Hindi+English mix).]"
                        elif language_mode == "english":
                            lang_msg = "[SYSTEM: User selected English-Only mode. From now on, reply ONLY in clear English, even if the user speaks Telugu or Hindi.]"
                        else:
                            lang_msg = "[SYSTEM: User selected Auto mode. Detect whether the user speaks Telugu/Tenglish, Hindi/Hinglish, or English and reply in that EXACT language. Never reply in Hindi if the user speaks Telugu.]"
                        await gemini_session.send_client_content(
                            turns=types.Content(role="user", parts=[types.Part(text=lang_msg)]),
                            turn_complete=False,
                        )
                        await send_to_client({"type": "language_set", "language": language_mode})

                    elif msg_type == "ping":
                        await send_to_client({"type": "pong", "session_id": session_id})

                    elif msg_type == "get_telemetry":
                        if telemetry_record:
                            tc = telemetry_record.turn_count or 1
                            tkc = telemetry_record.tool_call_count or 1
                            avg_turn = (telemetry_record.total_turn_latency_ms or 0) / tc
                            avg_backend = (telemetry_record.total_backend_latency_ms or 0) / tkc
                            cost = ((telemetry_record.audio_input_seconds or 0) * (0.005 / 60.0)) + \
                                   ((telemetry_record.audio_output_seconds or 0) * (0.018 / 60.0))
                            await send_to_client({
                                "type": "telemetry",
                                "data": {
                                    "session_id": session_id,
                                    "audio_input_seconds": round(telemetry_record.audio_input_seconds or 0, 2),
                                    "audio_output_seconds": round(telemetry_record.audio_output_seconds or 0, 2),
                                    "tool_call_count": telemetry_record.tool_call_count or 0,
                                    "orders_completed": telemetry_record.orders_completed or 0,
                                    "orders_failed": telemetry_record.orders_failed or 0,
                                    "turn_count": telemetry_record.turn_count or 0,
                                    "avg_turn_latency_ms": round(avg_turn, 2),
                                    "avg_backend_latency_ms": round(avg_backend, 2),
                                    "estimated_cost_usd": round(cost, 6),
                                }
                            })

                    elif msg_type == "text_input":
                        text = data.get("text", "")
                        if text:
                            turn_start = time.monotonic()
                            await send_to_client({
                                "type": "transcript_user",
                                "text": text,
                                "is_final": True,
                            })
                            asyncio.create_task(translate_and_send("user", text))
                            await gemini_session.send_realtime_input(text=text)

            except WebSocketDisconnect:
                logger.info(f"[{session_id}] Client disconnected")
            finally:
                receive_task.cancel()
                idle_task.cancel()
                try:
                    await asyncio.gather(receive_task, idle_task, return_exceptions=True)
                except Exception:
                    pass

    except Exception as e:
        logger.error(f"[{session_id}] WebSocket error: {e}", exc_info=True)
        try:
            await websocket.send_json({"type": "error", "message": str(e)})
        except Exception:
            pass
    finally:
        active_sessions.pop(session_id, None)
        if db_session:
            if telemetry_record:
                telemetry_record.is_active = False
                telemetry_record.ended_at = datetime.now(timezone.utc)
                try:
                    await db_session.commit()
                except Exception:
                    pass
            await db_session.close()
        logger.info(f"[{session_id}] Session cleaned up")
