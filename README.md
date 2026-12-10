# LiveAgent — Real-Time Multimodal AI Assistant

A real-time, voice- and vision-enabled AI assistant built with Python, FastAPI, JavaScript, and Google's Gemini Live API. LiveAgent combines low-latency bidirectional voice conversation, live camera object understanding, voice-triggered image generation, and hands-free WhatsApp messaging in a single browser interface.

## Features

- **Real-Time Voice Interaction & Audio Streaming:** Bidirectional microphone capture and spoken audio playback over WebSockets using the Web Audio API (`AudioWorklet`) with barge-in interruption support.
- **Live Camera Vision Understanding:** Streams webcam frames at 1 FPS alongside live audio so the assistant can see and identify objects, text, or scenes shown to the camera in real time.
- **Voice-Triggered Image Generation:** Generates images from spoken prompts using Google's Nano Banana 2.1 model (`gemini-nano-banana-2.1`) and saves them automatically into `generated_images/`.
- **Hands-Free WhatsApp Integration:**
  - **Two-Step Safe Messaging:** Resolves spoken contact names using fuzzy matching (`RapidFuzz`), reads back the resolved recipient and message, and requires explicit voice confirmation before sending.
  - **Live Incoming Alerts & Unread Summaries:** Announces newly arrived WhatsApp messages while the microphone is active and reads queued unread messages on request.
  - **Quoted Replies, Reactions & Revocation:** Supports threaded quote-replies, instant emoji reactions, live `"typing..."` indicators, and unsending (`Delete for Everyone`) the most recently sent message by voice.
- **Automatic Error & Disconnect Recovery:** Safely shuts down microphone and camera streams and resets the UI if the WebSocket connection closes or encounters an error.

## Technologies Used

- Python 3
- FastAPI & Uvicorn
- Google Gemini Live API & Image Generation (`google-genai`)
- Neonize (WhatsApp Web client)
- RapidFuzz (fuzzy contact matching)
- JavaScript, HTML5 & CSS3
- WebSockets, Canvas API & Web Audio API (`AudioWorklet`)

## Project Structure

```text
LiveAgent/
│
├── frontend/
│   ├── audio_processor.js
│   ├── gemini-svg.svg
│   ├── index.html
│   ├── script.js
│   └── style.css
│
├── app.py
├── gemini_live.py
├── image_tool.py
├── whatsapp_tool.py
├── contacts.example.json
├── requirements.txt
└── .gitignore
```

## Installation and Setup

### 1. Clone the Repository

```bash
git clone [https://github.com/YOUR_USERNAME/YOUR_REPO_NAME.git](https://github.com/YOUR_USERNAME/YOUR_REPO_NAME.git)
cd LiveAgent
```

### 2. Create and Activate a Virtual Environment

```bash
python -m venv .venv
```

Activate the environment on Windows:

```bash
.venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables & Contacts

1. Create a `.env` file in the project root and add your Gemini API key:
   ```env
   GEMINI_API_KEY=your_gemini_api_key_here
   ```
2. Copy `contacts.example.json` to `contacts.json` (your contacts will also sync automatically into `contacts.json` once WhatsApp connects):
   ```bash
   copy contacts.example.json contacts.json
   ```

*(Keep `.env`, `contacts.json`, `my_session.sqlite3`, and `generated_images/` private—they are excluded via `.gitignore`.)*

### 5. Run the Application

Start the server:

```bash
python app.py
```

On the first run, scan the QR code printed in the terminal using **WhatsApp > Linked Devices** on your phone to generate `my_session.sqlite3`.

### 6. Access the Application

Open `http://127.0.0.1:8000` in your browser, click **Start** to begin a live voice session, and click **Camera** whenever you want to share your webcam feed.

## Author

**Kanakanandham**  

Developed to explore real-time multimodal AI systems, low-latency audio/video streaming, WebSockets, Gemini Live API tool calling, and third-party messaging integrations.