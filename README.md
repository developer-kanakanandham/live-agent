# LiveAgent — Real-Time Multimodal Voice, Vision & WhatsApp AI Assistant

**LiveAgent** is a real-time, full-stack multimodal AI assistant powered by the **Gemini Live API**, **FastAPI**, **WebSockets**, and **WhatsApp (`neonize`)**. It combines low-latency two-way voice streaming, live camera vision, typed chat fallback, multilingual responses, and hands-free WhatsApp automation inside a transparent glassmorphism web interface.

---

## Key Features

- **Real-Time Two-Way Voice Streaming:** Captures 16 kHz PCM microphone audio via an `AudioWorklet` processor and plays back 24 kHz PCM AI voice responses (`Sulafat` voice) with instant barge-in (`INTERRUPTED`) handling.
- **Live Transcription & Dual-Mode Chat:** Displays real-time streaming transcriptions grouped into **You** and **AI** bubbles, supports typed text messages alongside voice, marks completed calls with a `Session ended` divider, and includes a one-click clear-chat button.
- **Multilingual Support:** Select from 10 languages (**English, Telugu, Hindi, Tamil, Kannada, Malayalam, Spanish, French, German, Japanese**) before starting a session so Gemini greets, speaks, confirms actions, and announces messages in your chosen language from the first turn.
- **Live Camera Vision:** Streams resized JPEG frames (up to 768 px at 1 FPS) over the WebSocket with sliding-window context compression so Gemini can see and describe objects in real time without session timeouts.
- **Hands-Free WhatsApp Integration:**
  - **Safe Two-Step Messaging:** Resolves contact names with fuzzy matching (`rapidfuzz`), triggers a live typing indicator (`composing`), reads back the resolved recipient and message for confirmation, and sends only after explicit approval.
  - **Quoted Replies:** Supports direct quote-replies to recent incoming messages.
  - **Live Incoming Alerts:** Queues incoming messages while active and announces them aloud once Gemini finishes its current speaking turn.
  - **Unread & Last Message Check:** Summarizes unread messages or reads the latest received message on demand.
  - **Emoji Reactions & Unsend:** Reacts to the last received message with Unicode emojis or revokes/deletes the last sent message.
- **AI Image Generation:** Generates and saves images to `generated_images/` via voice or text commands.

---

## Project Structure

```text
LiveAgent/
├── app.py                     # FastAPI server, WebSocket bridge, and Gemini Live tool execution loop
├── gemini_live.py             # Gemini Live client setup, system instructions, tool schemas, and language builder
├── whatsapp_tool.py           # Neonize WhatsApp client, contact sync/resolution, and messaging actions
├── image_tool.py              # Image generation and local file saving helper
├── contacts.example.json      # Example structure for synced WhatsApp contacts
├── .env                       # Environment variables (GEMINI_API_KEY) — ignored by Git
├── .gitignore                 # Excludes secrets, SQLite session files, contacts, and generated media
└── frontend/
    ├── index.html             # Two-column glassmorphism UI, language selector, camera preview, and chat input
    ├── style.css              # Transparent starfield background, glass panels, and responsive bubble styling
    ├── script.js              # WebSocket client, audio/video capture, PCM playback, and transcript state
    └── audio_processor.js     # AudioWorkletNode for 16 kHz microphone PCM frame capture
```

---

## Prerequisites

- **Python 3.10+**
- **Google Gemini API Key** with access to the Gemini Live API
- **WhatsApp Account** (linked via QR code scan on first run)
- A modern Chromium-based browser (Chrome or Edge) with microphone and camera permissions

---

## Installation & Setup

1. **Clone the repository:**
   ```bash
   git clone <your-repo-url>
   cd LiveAgent
   ```

2. **Create and activate a virtual environment:**
   ```bash
   python -m venv .venv
   # Windows
   .venv\Scripts\activate
   # macOS / Linux
   source .venv/bin/activate
   ```

3. **Install dependencies:**
   ```bash
   pip install fastapi uvicorn websockets python-dotenv google-genai neonize rapidfuzz
   ```

4. **Configure environment variables:**
   Create a `.env` file in the project root:
   ```env
   GEMINI_API_KEY=your_gemini_api_key_here
   ```

---

## Running the Application

1. **Start the FastAPI server:**
   ```bash
   python app.py
   ```
   - On the first launch, scan the QR code printed in your terminal using **WhatsApp > Linked Devices** on your phone.
   - Once connected, your contacts automatically sync to `contacts.json`.

2. **Open the web interface:**
   Navigate to `http://127.0.0.1:8000/` (redirects automatically to `/frontend/`).

3. **Start a session:**
   - Choose your preferred language from the top-right dropdown.
   - Click **Start Session** and allow microphone access.
   - Speak naturally, type in the bottom chat bar, or toggle **Camera** to share live video.

---

## Example Voice & Text Commands

- *"Send a WhatsApp message to Mom saying I'll be home by 8 PM."*
- *"Yes, send it."* / *"Cancel that."*
- *"Do I have any unread messages?"*
- *"What was the last message I received?"*
- *"Reply to that message saying sounds good."*
- *"React with a thumbs up."*
- *"Delete the last message I sent."*
- *"Generate a picture of a futuristic glass workspace at night."*
- *"What am I holding in front of the camera?"*

---

## Security & Privacy Notes

Before pushing to GitHub, ensure the following local files remain in `.gitignore`:
- `.env` (contains your `GEMINI_API_KEY`)
- `*.sqlite3*` (contains your authenticated WhatsApp session)
- `contacts.json` (contains synced phone numbers and WhatsApp LIDs)
- `generated_images/` (locally saved AI-generated images)

## Author

**Kanakanandham**  

Developed to explore real-time multimodal AI systems, low-latency audio/video streaming, WebSockets, Gemini Live API tool calling, and third-party messaging integrations.