# Live Voice AI Agent (WhatsApp Assistant)

A real-time, voice-controlled WhatsApp AI assistant built using Python, FastAPI, Neonize, JavaScript, and Google's Gemini Live API. The application enables users to speak naturally through their microphone to send, read, reply to, react to, and delete WhatsApp messages—as well as generate images—hands-free while receiving real-time spoken responses and live incoming message alerts.

## Features

- **Real-time Voice Interaction & Audio Streaming:** Bidirectional microphone audio capture and playback via WebSockets, Web Audio API, and AudioWorklet with barge-in interruption handling.
- **Two-Step Safe Messaging:** Resolves spoken contact names using fuzzy matching (`RapidFuzz`), reads back the exact resolved contact and message, and requires explicit voice confirmation before sending.
- **Live Incoming Message Alerts & Unread Summaries:** Announces newly arrived WhatsApp messages out loud while the mic is active and reads queued unread messages on request.
- **Quoted Replies & Emoji Reactions:** Supports threaded quote-replies to specific messages and instant voice-triggered emoji reactions to the latest received message.
- **Live Typing Status & Message Revocation:** Displays `"typing..."` in the recipient's WhatsApp chat while preparing a message and allows unsending (`Delete for Everyone`) the most recently sent message by voice.
- **Voice-Triggered Image Generation:** Generates images from spoken prompts using Google's Nano Banana 2.1 model (`gemini-nano-banana-2.1`) and saves them automatically into `generated_images/`.
- **Automatic Error & Disconnect Recovery:** Safely shuts down microphone capture and resets the UI if the WebSocket connection closes or encounters an error.

## Technologies Used

- Python 3
- FastAPI & Uvicorn
- Google Gemini Live API & Image Generation (`google-genai`)
- Neonize (WhatsApp Web client)
- RapidFuzz (fuzzy contact matching)
- JavaScript, HTML5 & CSS3
- WebSockets & Web Audio API (`AudioWorklet`)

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
├── whatsapp_tool.py
├── image_tool.py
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

Open `http://127.0.0.1:8000` in your browser and click **Start** to begin talking to your assistant.

## Author

**Kanakanandham**  

Developed to explore real-time AI voice interaction, low-latency audio streaming, WebSockets, Gemini Live API function calling, and WhatsApp automation.