<p align="center">
  <h1 align="center">📞 AI Calling Assistant — Real-Time Voice AI Agent</h1>
  <p align="center">
    A production-grade, real-time voice AI calling assistant powered by the <strong>Gemini Live API</strong>.<br>
    Native voice-to-voice • Zero backend • Function calling • Interrupt handling
  </p>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Gemini_Live_API-4285F4?style=for-the-badge&logo=google&logoColor=white" alt="Gemini Live API">
  <img src="https://img.shields.io/badge/WebSocket-010101?style=for-the-badge&logo=socketdotio&logoColor=white" alt="WebSocket">
  <img src="https://img.shields.io/badge/Vanilla_JS-F7DF1E?style=for-the-badge&logo=javascript&logoColor=black" alt="JavaScript">
  <img src="https://img.shields.io/badge/Single_File-FF6B6B?style=for-the-badge" alt="Single File">
</p>

---

## 📖 Overview

**NovaVoice** is a real-time voice AI assistant that lets you have natural, spoken conversations with Google's Gemini AI — directly in your browser.

**How it works:** You speak into your microphone → your voice streams live to Gemini → Gemini responds with voice in real-time → you hear it instantly. No waiting, no delays.

**Real-world use case:** A voice-based calling assistant that can book demos, check availability, and handle customer conversations — just like a human receptionist.

```
You: "Hi, I want to book a demo for tomorrow at 5 PM"
AI:  "Sure! Let me check availability for tomorrow..."
     *calls check_availability tool*
AI:  "Tomorrow at 5 PM is available. Could I get your name to confirm the booking?"
You: "Akash Tripathi"
AI:  *calls book_demo tool*
AI:  "Perfect! Demo booked for Akash Tripathi, tomorrow at 5 PM. You'll receive a confirmation shortly!"
```

---

## ✨ Features

### Must-Have (All Implemented ✅)
- ✅ **Real-time conversation** — Native voice-to-voice via WebSocket
- ✅ **Streaming response** — Token-by-token text + chunked audio playback
- ✅ **Conversation memory** — Stateful Gemini Live session + local history
- ✅ **System prompt** — Editable, injected at session start

### Bonus Features (All Implemented ⭐)
- ⭐ **Interrupt handling** — Barge-in: speak while AI is talking to interrupt
- ⭐ **Function calling** — `book_demo()` + `check_availability()` tools
- ⭐ **Tool usage** — Automatic execution with UI feedback cards
- ⭐ **Call script handling** — 3 switchable personas (Demo Booking / Support / General)

### Additional Features
- 🎵 **Waveform visualizer** — Real-time frequency bars from mic input
- 🌙 **Premium dark UI** — Glassmorphism, gradient accents, animated orbs
- ⌨️ **Text fallback** — Type messages when mic isn't available
- 🔑 **Client-side API key** — No backend server needed
- 📱 **Responsive** — Works on desktop and mobile browsers

---

## 🛠️ Tech Stack

| Component | Technology | Purpose |
|-----------|-----------|---------|
| **AI Model** | Gemini 3.1 Flash Live Preview | Real-time voice + text reasoning |
| **Protocol** | WebSocket (`BidiGenerateContent`) | Bidirectional audio streaming |
| **Audio Input** | Web Audio API (`ScriptProcessor`) | Capture mic as PCM 16kHz |
| **Audio Output** | Web Audio API (`AudioBufferSource`) | Play Gemini's PCM 24kHz response |
| **Frontend** | Vanilla HTML + CSS + JS | Zero dependencies, single file |
| **Backend** | None | Everything runs in the browser |

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────┐
│                     BROWSER (Chrome)                     │
│                                                          │
│  ┌──────────┐    PCM 16kHz     ┌──────────────────────┐ │
│  │  🎤 Mic  │ ───────────────► │                      │ │
│  └──────────┘   realtimeInput  │   Gemini Live API    │ │
│                    .audio      │   (WebSocket)        │ │
│  ┌──────────┐    PCM 24kHz     │                      │ │
│  │  🔊 Spkr │ ◄─────────────  │  gemini-3.1-flash-   │ │
│  └──────────┘   modelTurn      │  live-preview        │ │
│                  .inlineData   │                      │ │
│  ┌──────────┐                  │  ┌────────────────┐  │ │
│  │  💬 Chat │ ◄──── text ────  │  │ Function Calls │  │ │
│  └──────────┘  transcriptions  │  │ book_demo()    │  │ │
│                                │  │ check_avail()  │  │ │
│                                └──┴────────────────┘  │ │
└─────────────────────────────────────────────────────────┘
```

**Step-by-step flow:**

1. **Connect** — Browser opens a WebSocket to `wss://generativelanguage.googleapis.com/.../BidiGenerateContent`
2. **Setup** — Sends model config (system prompt, tools, voice settings)
3. **Listen** — Mic captures audio as raw PCM (16kHz, 16-bit, mono)
4. **Stream** — Audio chunks are base64-encoded and sent via `realtimeInput.audio`
5. **Process** — Gemini processes speech in real-time (no separate STT step)
6. **Respond** — Gemini streams back PCM audio (24kHz) + text transcriptions
7. **Play** — Browser decodes and plays audio chunks with Web Audio API
8. **Tools** — If Gemini decides to call a function, it sends a `toolCall` → we execute it locally → send `toolResponse` back

---

## 🚀 Setup Guide (Beginner Friendly)

### Prerequisites

You need:
- **Google Chrome** browser (recommended for best Web Audio API support)
- **Python 3** (just to run a simple file server — no packages needed)
- **Gemini API Key** (free)

### Step 1: Get a Gemini API Key (Free)

1. Go to [Google AI Studio](https://aistudio.google.com/apikey)
2. Sign in with your Google account
3. Click **"Create API Key"**
4. Copy the key (starts with `AIza...`)

### Step 2: Clone the Repository

```bash
git clone https://github.com/YOUR_USERNAME/novavoice-realtime-agent.git
cd novavoice-realtime-agent
```

### Step 3: Set Up Environment Variables

```bash
# Copy the example env file
cp .env.example .env

# Open .env and paste your API key
# Replace "your-gemini-api-key-here" with your actual key
```

> **Note:** The `.env` file is only needed for the legacy Python backend (`app.py`). The main `index.html` app asks for the key in the browser UI.

### Step 4: Run the Application

```bash
# Start a simple file server
python3 -m http.server 8000
```

### Step 5: Open in Chrome

```
http://127.0.0.1:8000/index.html
```

### Step 6: Start Talking!

1. **Paste your API key** in the field at the top
2. Wait for the **green dot** (Connected)
3. **Click the microphone button** 🎙️
4. **Speak!** — Say "Hi, I want to book a demo"
5. **Listen** — Gemini responds with voice in real-time

**Expected output:**
- Green connection dot ✅
- "Connected to Gemini Live" system message
- Real-time voice conversation
- Transcriptions appear as chat bubbles

---

## 📁 Folder Structure

```
novavoice-realtime-agent/
│
├── index.html              # 🎯 MAIN APP — Single-file voice agent (Gemini Live API)
│
├── app.py                  # 📦 Legacy Python backend (FastAPI + WebSocket)
├── calendar_tool.py        # 📅 Google Calendar integration module
├── gemini_voice_test.py    # 🧪 CLI test script (STT → LLM → TTS pipeline)
├── voice_chat.py           # 🎤 CLI voice chat with silence detection
├── voice_input.py          # 🎙️ Audio recording utility (PyAudio)
│
├── static/                 # 🎨 Legacy frontend (for app.py backend)
│   ├── index.html
│   ├── script.js
│   └── style.css
│
├── .env.example            # 🔑 Environment variable template
├── .gitignore              # 🚫 Git exclusions
├── requirements.txt        # 📋 Python dependencies (for legacy backend)
└── README.md               # 📖 This file
```

### Which file should I look at?

- **Just want to use the app?** → Open `index.html` in Chrome
- **Want to understand the WebSocket protocol?** → Read the JS in `index.html` (search for `connectGemini`)
- **Want a Python backend approach?** → Check `app.py`
- **Want CLI voice chat?** → Run `voice_chat.py`

---

## 💡 Example Usage

### Voice Mode (Primary)
1. Click 🎙️ mic button
2. Say: *"Hi, I want to book a demo for tomorrow at 2 PM"*
3. AI will ask for your name, check availability, and book it

### Text Mode (Fallback)
1. Type in the text input: `Can you check if Monday is available?`
2. Press Enter
3. AI responds with voice + text

### Switch Call Scripts
- **📅 Demo Booking** — Professional booking assistant
- **🎧 Support** — Customer support agent
- **🤖 General** — Free-form conversational AI

### Interrupt the AI
- Click the **✕ button** while AI is speaking
- Or press **Escape** key
- Or just **start talking** — barge-in works automatically

---

## 🔐 Security Notes

> ⚠️ **Never commit API keys to Git!**

- The `.env` file contains your secrets and is excluded via `.gitignore`
- The `index.html` asks for the API key at runtime (not stored in code)
- `credentials.json` and `token.json` (Google OAuth) are also excluded
- For production, use [ephemeral tokens](https://github.com/google-gemini/gemini-live-api-examples/tree/main/gemini-live-ephemeral-tokens-websocket) instead of raw API keys

---

## 🗺️ Future Improvements

- [ ] Ephemeral token authentication (secure backend token exchange)
- [ ] OpenAI Realtime API as a second provider
- [ ] Real Google Calendar integration (OAuth flow)
- [ ] Session persistence (save/load conversations)
- [ ] Multi-language voice support
- [ ] WebRTC for lower latency audio
- [ ] Deploy to Vercel/Netlify (static hosting)

---

## 📚 References

- [Gemini Live API Documentation](https://ai.google.dev/gemini-api/docs/live)
- [Official Live API Examples (GitHub)](https://github.com/google-gemini/gemini-live-api-examples)
- [BidiGenerateContent WebSocket Reference](https://ai.google.dev/api/multimodal-live)
- [Web Audio API (MDN)](https://developer.mozilla.org/en-US/docs/Web/API/Web_Audio_API)

---

## 📄 License

This project is for educational and demonstration purposes.

---

<p align="center">
  Built with ❤️ using Gemini Live API
</p>
