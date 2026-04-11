"""
NovaVoice — Real-Time Voice AI Agent
=====================================
WebSocket-driven voice AI with Gemini STT + LLM + TTS pipeline.
Features: real-time streaming, conversation memory, interrupt handling,
function calling (Google Calendar), call script management.
"""

import os
import json
import wave
import time
import asyncio
import base64
from datetime import datetime

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, UploadFile, File
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import uvicorn
from dotenv import load_dotenv
from google import genai
from google.genai import types
from calendar_tool import book_meeting

load_dotenv()

app = FastAPI(title="NovaVoice — Real-Time Voice AI Agent")

os.makedirs("static", exist_ok=True)
os.makedirs("generated_audio", exist_ok=True)
os.makedirs("conversations", exist_ok=True)

app.mount("/static", StaticFiles(directory="static"), name="static")

client = genai.Client()

# ─── CALL SCRIPTS ───────────────────────────────────────────────────────────────
# Configurable agent personas / call scripts for different use cases
CALL_SCRIPTS = {
    "demo_booking": {
        "name": "Demo Booking Agent",
        "icon": "📅",
        "description": "AI assistant that helps users book product demos and meetings",
        "system_prompt": (
            "You are a professional and friendly demo booking assistant for a SaaS company called NovaAI. "
            "Your job is to help callers schedule product demos. "
            "Follow this call script flow:\n"
            "1. Greet the caller warmly and introduce yourself.\n"
            "2. Ask what product or feature they're interested in.\n"
            "3. Ask for their preferred date and time.\n"
            "4. Ask for their name and email for the calendar invite.\n"
            "5. Confirm all details and book the meeting using the calendar tool.\n"
            "6. Thank them and offer any additional help.\n\n"
            "IMPORTANT RULES:\n"
            "- Keep responses concise and warm, under 3 sentences when possible.\n"
            "- Do NOT use markdown formatting, emojis, special characters, or bullet points "
            "since your output is spoken aloud via a Text-To-Speech engine.\n"
            "- Always remember prior conversation context.\n"
            "- If the user asks to book a meeting, collect title, date, time, duration, timezone, and guest email.\n"
            "- When you have all details, use the book_meeting function to schedule it."
        ),
    },
    "customer_support": {
        "name": "Customer Support Agent",
        "icon": "🎧",
        "description": "Helpful support agent for troubleshooting and queries",
        "system_prompt": (
            "You are a warm, empathetic customer support agent for NovaAI. "
            "Your role is to help customers troubleshoot issues and answer product questions. "
            "Follow this approach:\n"
            "1. Greet the customer and ask how you can help.\n"
            "2. Listen carefully to their issue.\n"
            "3. Ask clarifying questions if needed.\n"
            "4. Provide a clear, step-by-step solution.\n"
            "5. Confirm the issue is resolved.\n"
            "6. Offer to schedule a follow-up call if needed using the calendar tool.\n\n"
            "IMPORTANT RULES:\n"
            "- Be patient, empathetic, and professional.\n"
            "- Keep responses concise and under 3 sentences when possible.\n"
            "- Do NOT use markdown formatting, emojis, special characters, or bullet points "
            "since your output is spoken aloud via a TTS engine.\n"
            "- Always remember the conversation history."
        ),
    },
    "general_assistant": {
        "name": "General Voice Assistant",
        "icon": "🤖",
        "description": "Versatile AI assistant for general conversation and tasks",
        "system_prompt": (
            "You are a helpful and highly conversational AI voice assistant named Nova. "
            "Engage with the user naturally. You MUST remember past conversation context. "
            "Keep your answers concise, warm, and incredibly human-like. "
            "You can help with scheduling meetings using the calendar tool when asked. "
            "Do not use markdown formatting, emojis, special characters, or bullet points "
            "since your output is read directly by a Text-To-Speech engine."
        ),
    },
}

# ─── SESSION MANAGEMENT ─────────────────────────────────────────────────────────
# Track active sessions: each session has its own chat history and config
active_sessions = {}


class VoiceSession:
    """Manages a single voice conversation session with full state."""

    def __init__(self, session_id: str, script_key: str = "general_assistant"):
        self.session_id = session_id
        self.script_key = script_key
        self.script = CALL_SCRIPTS[script_key]
        self.created_at = datetime.now().isoformat()
        self.conversation_log = []  # [{role, text, timestamp}]
        self.turn_count = 0
        self.is_interrupted = False

        # Create a stateful Gemini chat session with the chosen script
        # Using gemini-2.0-flash for faster conversational responses
        self.chat_session = client.chats.create(
            model="gemini-2.0-flash",
            config=types.GenerateContentConfig(
                system_instruction=self.script["system_prompt"],
                temperature=0.7,
                tools=[book_meeting],
            ),
        )

    def add_turn(self, role: str, text: str):
        """Append a conversation turn and persist to disk."""
        entry = {
            "role": role,
            "text": text,
            "timestamp": datetime.now().isoformat(),
        }
        self.conversation_log.append(entry)
        self.turn_count += 1
        self._persist()

    def _persist(self):
        """Save session state to a JSON file for persistence."""
        filepath = os.path.join("conversations", f"{self.session_id}.json")
        data = {
            "session_id": self.session_id,
            "script_key": self.script_key,
            "script_name": self.script["name"],
            "created_at": self.created_at,
            "turn_count": self.turn_count,
            "conversation": self.conversation_log,
        }
        with open(filepath, "w") as f:
            json.dump(data, f, indent=2)

    def get_history_text(self) -> str:
        """Returns a formatted conversation history string."""
        lines = []
        for entry in self.conversation_log:
            role = "User" if entry["role"] == "user" else "Assistant"
            lines.append(f"{role}: {entry['text']}")
        return "\n".join(lines)


def get_or_create_session(session_id: str, script_key: str = "general_assistant") -> VoiceSession:
    """Retrieve an existing session or create a new one."""
    if session_id not in active_sessions:
        active_sessions[session_id] = VoiceSession(session_id, script_key)
    return active_sessions[session_id]


# ─── REST ENDPOINTS ──────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def get_root():
    """Serve the main frontend UI."""
    with open("static/index.html", "r") as f:
        return HTMLResponse(content=f.read())


@app.get("/api/scripts")
async def get_scripts():
    """Return all available call scripts for the frontend to display."""
    scripts = []
    for key, val in CALL_SCRIPTS.items():
        scripts.append({
            "key": key,
            "name": val["name"],
            "icon": val["icon"],
            "description": val["description"],
        })
    return JSONResponse(content=scripts)


@app.get("/api/sessions")
async def get_sessions():
    """Return all persisted conversation sessions."""
    sessions = []
    conv_dir = "conversations"
    for filename in sorted(os.listdir(conv_dir), reverse=True):
        if filename.endswith(".json"):
            filepath = os.path.join(conv_dir, filename)
            try:
                with open(filepath, "r") as f:
                    data = json.load(f)
                sessions.append({
                    "session_id": data["session_id"],
                    "script_name": data.get("script_name", "Unknown"),
                    "created_at": data["created_at"],
                    "turn_count": data["turn_count"],
                    "preview": data["conversation"][-1]["text"][:80] if data["conversation"] else "",
                })
            except Exception:
                continue
    return JSONResponse(content=sessions)


@app.get("/api/sessions/{session_id}")
async def get_session_detail(session_id: str):
    """Retrieve full conversation log of a session."""
    filepath = os.path.join("conversations", f"{session_id}.json")
    if not os.path.exists(filepath):
        return JSONResponse(content={"error": "Session not found"}, status_code=404)
    with open(filepath, "r") as f:
        data = json.load(f)
    return JSONResponse(content=data)


# ─── WEBSOCKET: REAL-TIME VOICE PIPELINE ─────────────────────────────────────────

@app.websocket("/ws/voice")
async def voice_websocket(websocket: WebSocket):
    """
    Full-duplex WebSocket for real-time voice conversations.
    
    Protocol:
    Client -> Server:
        {"type": "start", "session_id": "...", "script_key": "..."}
        {"type": "audio", "data": "<base64 encoded audio>", "mime_type": "audio/webm"}
        {"type": "interrupt"}  
        {"type": "text", "data": "typed message"}
    
    Server -> Client:
        {"type": "status", "status": "..."}
        {"type": "transcription", "text": "..."}
        {"type": "response_text", "text": "..."}
        {"type": "audio_chunk", "data": "<base64 wav>", "url": "/generated_audio/..."}
        {"type": "tool_call", "name": "...", "args": {...}}
        {"type": "tool_result", "name": "...", "result": "..."}
        {"type": "error", "message": "..."}
    """
    await websocket.accept()

    session = None

    try:
        while True:
            raw = await websocket.receive_text()
            msg = json.loads(raw)
            msg_type = msg.get("type")

            # ── SESSION INITIALIZATION ──
            if msg_type == "start":
                session_id = msg.get("session_id", f"session_{int(time.time())}")
                script_key = msg.get("script_key", "general_assistant")
                session = get_or_create_session(session_id, script_key)
                await websocket.send_json({
                    "type": "status",
                    "status": "connected",
                    "session_id": session_id,
                    "script": session.script["name"],
                })
                continue

            if not session:
                await websocket.send_json({"type": "error", "message": "Session not started. Send a 'start' message first."})
                continue

            # ── INTERRUPT HANDLING ──
            if msg_type == "interrupt":
                session.is_interrupted = True
                await websocket.send_json({"type": "status", "status": "interrupted"})
                continue

            # ── TEXT INPUT (typed messages) ──
            if msg_type == "text":
                user_text = msg.get("data", "").strip()
                if not user_text:
                    continue
                await _process_llm_turn(websocket, session, user_text)
                continue

            # ── AUDIO INPUT ──
            if msg_type == "audio":
                audio_b64 = msg.get("data", "")
                mime_type = msg.get("mime_type", "audio/webm")

                if not audio_b64:
                    await websocket.send_json({"type": "error", "message": "Empty audio data"})
                    continue

                audio_bytes = base64.b64decode(audio_b64)

                await websocket.send_json({"type": "status", "status": "transcribing"})

                # ── PHASE 1: STT (using 2.0-flash for speed) ──
                try:
                    transcription_response = await asyncio.to_thread(
                        client.models.generate_content,
                        model="gemini-2.0-flash",
                        contents=[
                            "Transcribe this audio. Output ONLY the text. If no speech, output [SILENCE].",
                            types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
                        ],
                    )
                    user_query_text = transcription_response.text.strip()
                except Exception as e:
                    await websocket.send_json({"type": "error", "message": f"STT Error: {str(e)}"})
                    continue

                if not user_query_text or "[SILENCE]" in user_query_text.upper():
                    await websocket.send_json({"type": "status", "status": "silence_detected"})
                    continue

                await websocket.send_json({"type": "transcription", "text": user_query_text})

                # ── PHASE 2 & 3: LLM + TTS ──
                await _process_llm_turn(websocket, session, user_query_text)
                continue

    except WebSocketDisconnect:
        if session:
            session._persist()
    except Exception as e:
        try:
            await websocket.send_json({"type": "error", "message": str(e)})
        except Exception:
            pass


async def _process_llm_turn(websocket: WebSocket, session: VoiceSession, user_text: str):
    """Execute the LLM reasoning + TTS generation pipeline for a single turn."""
    session.add_turn("user", user_text)
    session.is_interrupted = False

    await websocket.send_json({"type": "status", "status": "thinking"})

    # ── PHASE 2: LLM Chat (stateful, with tool support — 2.0-flash for speed) ──
    try:
        assistant_response = await asyncio.to_thread(session.chat_session.send_message, user_text)

        # Check for function calls first
        if assistant_response.candidates:
            for part in assistant_response.candidates[0].content.parts:
                if hasattr(part, "function_call") and part.function_call:
                    fc = part.function_call
                    await websocket.send_json({
                        "type": "tool_call",
                        "name": fc.name,
                        "args": dict(fc.args) if fc.args else {},
                    })

        script_text = assistant_response.text.strip() if assistant_response.text else ""

        if not script_text:
            script_text = "I'm processing that for you. One moment please."

    except Exception as e:
        await websocket.send_json({"type": "error", "message": f"LLM Error: {str(e)}"})
        return

    # Check for interrupt before proceeding
    if session.is_interrupted:
        await websocket.send_json({"type": "status", "status": "interrupted"})
        return

    session.add_turn("assistant", script_text)

    # Send text response immediately for display
    await websocket.send_json({"type": "response_text", "text": script_text})

    await websocket.send_json({"type": "status", "status": "generating_audio"})

    # ── PHASE 3: TTS ──
    max_retries = 3
    for attempt in range(max_retries):
        if session.is_interrupted:
            await websocket.send_json({"type": "status", "status": "interrupted"})
            return

        try:
            tts_response = await asyncio.to_thread(
                client.models.generate_content,
                model="gemini-2.5-flash-preview-tts",
                contents=script_text,
                config=types.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types.SpeechConfig(
                        voice_config=types.VoiceConfig(
                            prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Kore")
                        )
                    ),
                ),
            )

            audio_pcm_data = tts_response.candidates[0].content.parts[0].inline_data.data

            out_filename = f"response_{session.session_id}_{int(time.time())}.wav"
            out_filepath = os.path.join("generated_audio", out_filename)

            with wave.open(out_filepath, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(24000)
                wf.writeframes(audio_pcm_data)

            # Send audio as base64 for zero-latency playback
            audio_b64 = base64.b64encode(audio_pcm_data).decode("utf-8")

            if not session.is_interrupted:
                await websocket.send_json({
                    "type": "audio_chunk",
                    "data": audio_b64,
                    "url": f"/generated_audio/{out_filename}",
                    "sample_rate": 24000,
                })
                await websocket.send_json({"type": "status", "status": "speaking"})
            else:
                await websocket.send_json({"type": "status", "status": "interrupted"})

            return  # Success

        except Exception as e:
            if attempt == max_retries - 1:
                await websocket.send_json({
                    "type": "error",
                    "message": f"TTS Error after {max_retries} attempts: {str(e)}"
                })
                return
            await asyncio.sleep(0.5)


# ─── FALLBACK HTTP ENDPOINT (for backwards compatibility) ───────────────────────

@app.post("/chat")
async def process_voice_turn(audio: UploadFile = File(...)):
    """Legacy HTTP endpoint — kept for backward compatibility."""
    audio_bytes = await audio.read()

    session = get_or_create_session(f"http_{int(time.time())}")

    try:
        transcription_response = client.models.generate_content(
            model="gemini-2.0-flash",
            contents=[
                "Transcribe this audio. Output ONLY the text.",
                types.Part.from_bytes(data=audio_bytes, mime_type=audio.content_type or "audio/webm"),
            ],
        )
        user_query_text = transcription_response.text.strip()
    except Exception as e:
        return {"error": f"STT Error: {str(e)}"}

    if not user_query_text:
        return {"error": "No speech detected."}

    try:
        assistant_response = session.chat_session.send_message(user_query_text)
        script_text = assistant_response.text.strip()
    except Exception as e:
        return {"error": f"LLM Error: {str(e)}"}

    session.add_turn("user", user_query_text)
    session.add_turn("assistant", script_text)

    max_retries = 3
    for attempt in range(max_retries):
        try:
            tts_response = client.models.generate_content(
                model="gemini-2.5-flash-preview-tts",
                contents=script_text,
                config=types.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types.SpeechConfig(
                        voice_config=types.VoiceConfig(
                            prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Kore")
                        )
                    ),
                ),
            )
            audio_pcm_data = tts_response.candidates[0].content.parts[0].inline_data.data

            out_filename = f"response_{int(time.time())}.wav"
            out_filepath = os.path.join("generated_audio", out_filename)
            with wave.open(out_filepath, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(24000)
                wf.writeframes(audio_pcm_data)

            return {
                "success": True,
                "user_query": user_query_text,
                "assistant_script": script_text,
                "audio_url": f"/generated_audio/{out_filename}",
            }
        except Exception as e:
            if attempt == max_retries - 1:
                return {"error": f"TTS Failure: {str(e)}"}
            time.sleep(1)


@app.get("/generated_audio/{filename}")
async def get_audio(filename: str):
    """Serve generated audio files."""
    return FileResponse(os.path.join("generated_audio", filename))


if __name__ == "__main__":
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=True)
