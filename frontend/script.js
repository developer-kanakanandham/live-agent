let socket;
let micStream;
let audioContext;
let microphoneSource;
let audioProcessor;

let audioBuffer = [];

const TARGET_SAMPLES = 1600;

let nextPlayTime = 0;

let activeSource = []

const startButton = document.getElementById("startButton")
const muteButton = document.getElementById("muteButton")
const cameraButton = document.getElementById("cameraButton")
const cameraPreview = document.getElementById("cameraPreview")
const frameCanvas = document.getElementById("frameCanvas")
const chatStream = document.getElementById("chatStream")
const clearChatButton = document.getElementById("clearChatButton")
const languageSelect = document.getElementById("languageSelect")
const chatForm = document.getElementById("chatForm")
const chatInput = document.getElementById("chatInput")
const sendTextButton = document.getElementById("sendTextButton")

let isRunning = false;
let isMuted = false;
let cameraStream = null
let videoInterval = null
let isCameraOn = false
let currentBubble = null

function playPCM(arrayBuffer, sampleRate) {

    if (!audioContext || typeof arrayBuffer === "string") {
        return
    }

    // Convert received bytes into 16-bit PCM samples
    const pcmSamples = new Int16Array(arrayBuffer);

    // Create an audio buffer
    // An AudioBuffer is a browser audio container that can hold audio samples for playback.
    const audioBuffer = audioContext.createBuffer(1, pcmSamples.length, sampleRate)

    // Get the audio channel
    const channelData = audioBuffer.getChannelData(0);

    // Convert Int16 samples into Float32 samples
    for (let i = 0; i < pcmSamples.length; i++) {
        channelData[i] = pcmSamples[i] / 32768;
    }

    // Create an audio source. This creates a node that can play our AudioBuffer.
    const source = audioContext.createBufferSource();

    activeSource.push(source);
    source.onended = function () {
        activeSource = activeSource.filter(s => s !== source)
    }

    source.buffer = audioBuffer;
    source.connect(audioContext.destination)

    // Schedule Playback
    if (nextPlayTime < audioContext.currentTime) {
        nextPlayTime = audioContext.currentTime
    }

    source.start(nextPlayTime);

    nextPlayTime += audioBuffer.duration

}

function stopAudioPlayback() {
    activeSource.forEach(function (source) {
        try {
            source.stop()
        }
        catch (error) {}
    })
    activeSource = []
    if (audioContext) {
        nextPlayTime = audioContext.currentTime
    }
}


async function startAgent() {
    const selectedLang = languageSelect.value || "English"
    socket = new WebSocket(`ws://127.0.0.1:8000/ws?lang=${encodeURIComponent(selectedLang)}`)
    socket.binaryType = "arraybuffer";
    await new Promise(function (resolve, reject) {
        const timeout = setTimeout(() => {
            socket.close();
            reject(new Error("Server connection timed out. Make sure app.py is running."));
        }, 5000);

        socket.onopen = function () {
            clearTimeout(timeout);
            resolve();
        };
        socket.onerror = function () {
            clearTimeout(timeout);
            reject(new Error("WebSocket connection failed."));
        };
    });
    console.log("Websocket Connected.")

    socket.onmessage = async function (event) {
        if (typeof event.data === "string") {

            if (event.data === "INTERRUPTED") {
                console.log("Stopping previous message");
                stopAudioPlayback()
                currentBubble = null
                return;
            }

            if (event.data.startsWith("ERROR:")) {
                console.error("Server error:", event.data);
                await stopAgent();
                return;
            }

            const msg = JSON.parse(event.data)

            if (msg.type === "turn_complete") {
                currentBubble = null
                return
            }

            if (msg.type === "whatsapp_event") {
                appendWhatsAppCard(msg);
                return;
            }

            if (msg.type === "transcript" && msg.text) {
                updateChatTranscript(msg.sender, msg.text)
            }
            return;
        }

        // Otherwise, this is Gemini audio data
        playPCM(event.data, 24000);
    };

    socket.onclose = async function () {
        console.log("WebSocket closed — stopping mic and resetting UI.");
        if (isRunning) {
            await stopAgent();
        }
    };

    socket.onerror = async function (err) {
        console.error("WebSocket error:", err);
        if (isRunning) {
            await stopAgent();
        }
    };

    micStream = await navigator.mediaDevices.getUserMedia(
        {
            audio: {
                echoCancellation: true,
                noiseSuppression: true,
                autoGainControl: true
            }
        })

    audioContext = new AudioContext( {sampleRate: 16000});
    await audioContext.resume()


    await audioContext.audioWorklet.addModule("audio_processor.js");

    microphoneSource = audioContext.createMediaStreamSource(micStream);

    audioProcessor = new AudioWorkletNode(audioContext, "audio-processor");

    // Receive samples continuosly, executes in a loop, never ends until we stop
    audioProcessor.port.onmessage = function (event) {
        const audioSamples = event.data;
        // Returns the "audioProcessor.port.onmessage = function (event)" when isMuted = true and this function executes again in loop.
        if (isMuted) {
            return;
        }


        const pcmSamples = new Int16Array(audioSamples.length);
        for (let i = 0; i < audioSamples.length; i++) {
            let sample = Math.max(-1, Math.min(1, audioSamples[i]));
            pcmSamples[i] = sample < 0
                ? sample * 32768
                : sample * 32767;
        }

        for (let i = 0; i < pcmSamples.length; i++) {
            audioBuffer.push(pcmSamples[i])
        }

        // Sending 1600 samples as a packet as Google said, because each sample sending cause many requests
        while (audioBuffer.length >= TARGET_SAMPLES) {
            const packetSamples = audioBuffer.splice(0, TARGET_SAMPLES)
            const audioPacket = Int16Array.from(packetSamples);
            if (socket && socket.readyState === WebSocket.OPEN) {
                socket.send(audioPacket.buffer);
            }
        }

    };

    const silentGain = audioContext.createGain()
    silentGain.gain.value = 0

    microphoneSource.connect(audioProcessor);
    audioProcessor.connect(silentGain);
    silentGain.connect(audioContext.destination)

    if (!socket || socket.readyState !== WebSocket.OPEN) {
        await stopAgent();
        return;
    }

    isRunning = true;
    startButton.classList.add("active");
    startButton.querySelector(".btn-text").textContent = "Stop Session";
    startButton.title = "Stop";
    muteButton.disabled = false;
    cameraButton.disabled = false;
    languageSelect.disabled = true;
    chatInput.disabled = false;
    chatInput.placeholder = "Type a message...";
    sendTextButton.disabled = false;
    document.getElementById("statusText").textContent = "Live";

    console.log("Microphone audio processing started")
}


async function stopAgent() {
    const wasRunning = isRunning
    isRunning = false
    isMuted = false
    if (micStream) {
        micStream.getTracks().forEach(function (track) {
            track.stop()
        });
        micStream = null
    }
    if (audioContext && audioContext.state !== "closed") {
        await audioContext.close();
    }
    audioContext = null
    if (socket && socket.readyState === WebSocket.OPEN) {
        socket.close();
    }
    audioBuffer = []
    nextPlayTime = 0
    activeSource = []
    socket = null
    currentBubble = null

    if (wasRunning && chatStream.children.length > 0) {
        const divider = document.createElement("div")
        divider.className = "session-divider"
        divider.textContent = "Session ended"
        chatStream.appendChild(divider)
        chatStream.scrollTop = chatStream.scrollHeight
    }

    startButton.classList.remove("active");
    startButton.querySelector(".btn-text").textContent = "Start Session";
    startButton.title = "Start";
    muteButton.disabled = true;
    muteButton.classList.remove("active");
    muteButton.title = "Mute";
    await stopCamera();
    cameraButton.disabled = true;
    languageSelect.disabled = false;
    chatInput.value = "";
    chatInput.style.height = "auto"
    chatInput.disabled = true;
    chatInput.placeholder = "Start session to type a message...";
    sendTextButton.disabled = true;
    document.getElementById("statusText").textContent = "Idle";

    console.log("microphone Stopped.");
}


async function startCamera() {
    const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 768 }, height: { ideal: 768 }, facingMode: "environment" }
    });
    if (!isRunning) {
        stream.getTracks().forEach(track => track.stop());
        return;
    }
    cameraStream = stream;
    cameraPreview.srcObject = cameraStream;
    cameraPreview.style.display = "block";
    isCameraOn = true;
    cameraButton.classList.add("active")

    const ctx = frameCanvas.getContext("2d")

    videoInterval = setInterval(() => {
        if (!isRunning || !socket || socket.readyState !== WebSocket.OPEN) return;
        if (cameraPreview.videoWidth === 0) return;

        const maxDim = 768;
        // To resize the image while maintaining its original aspect ratio.
        // We don't want to send unnecessarily large images to the AI.
        // scale as a multiplier that determines how much of the original image dimensions we want to keep.
        // 1 - 100% of original dimensions, 0.5 - 50% of original dimensions, 0.25 - 25% of original dimensions
        // Here the scale is 0.4 according to the calculation.
        const scale = Math.min(1, maxDim / Math.max(cameraPreview.videoWidth, cameraPreview.videoHeight))
        frameCanvas.width = Math.round(cameraPreview.videoWidth * scale);
        frameCanvas.height = Math.round(cameraPreview.videoHeight * scale);

        ctx.drawImage(cameraPreview, 0, 0, frameCanvas.width, frameCanvas.height)

        const base64Jpeg = frameCanvas.toDataURL("image/jpeg", 0.7).split(",")[1]
        socket.send(JSON.stringify({type: "video", data: base64Jpeg}));
    }, 1000);

}


async function stopCamera() {
    isCameraOn = false
    if (videoInterval) {
        clearInterval(videoInterval)
        videoInterval = null
    }
    if (cameraStream) {
        cameraStream.getTracks().forEach(track => track.stop())
        cameraStream = null
    }
    cameraPreview.srcObject = null
    cameraPreview.style.display = "none";
    cameraButton.classList.remove("active")
}


function updateChatTranscript(sender, text) {
    if (!currentBubble || currentBubble.dataset.sender !== sender) {
        const isUser = sender === "User"
        const msgDiv = document.createElement("div")
        msgDiv.className = `message ${isUser ? "user-message" : "ai-message"}`

        const tag = document.createElement("span")
        tag.className = "sender-tag"
        tag.textContent = isUser ? "You" : "AI"

        const bubble = document.createElement("div")
        bubble.className = "bubble"
        bubble.dataset.sender = sender

        msgDiv.appendChild(tag)
        msgDiv.appendChild(bubble)
        chatStream.appendChild(msgDiv)

        currentBubble = bubble
    }
    if (text.startsWith(currentBubble.textContent)) {
        currentBubble.textContent = text
    }
    else {
        currentBubble.textContent += text
    }
    chatStream.scrollTop = chatStream.scrollHeight
}


function appendWhatsAppCard(msg) {

    // Close any active voice bubble so speech before and after stays separate
    currentBubble = null

    const card = document.createElement("div")
    card.className = `wa-card wa-${msg.action}`;

    const header = document.createElement("div")
    header.className = `wa-card-header`

    if (msg.action === "incoming") {
        header.textContent = `WhatsApp • Incoming from ${msg.sender}`
    }
    else if (msg.action === "prepared") {
        const label = msg.quoted ? "Draft Quoted Reply for" : "Draft Message for";
        header.textContent = `WhatsApp • ${label} ${msg.recipient} (Awaiting Confirmation)`;
    }
    else if (msg.action === "sent") {
        const label = msg.quoted ? "Quoted Reply sent to" : "Sent to";
        header.textContent = `WhatsApp • ${label} ${msg.recipient}`
    }
    else if (msg.action === "deleted") {
        header.textContent = `WhatsApp • Deleted for ${msg.recipient || "recipient"}`
    }
    else if (msg.action === "reacted") {
        header.textContent = msg.emoji
            ? `WhatsApp • Reacted ${msg.emoji} to ${msg.sender || "message"}`
            : `WhatsApp • Removed reaction from ${msg.sender || "message"}`;
    }
    else if (msg.action === "last_received") {
        header.textContent = `WhatsApp • Last Received from ${msg.sender}`;
    }
    else if (msg.action === "error") {
        header.textContent = "WhatsApp • Action Failed";
    }

    const body = document.createElement("div")
    body.className = "wa-card-text"
    body.textContent = msg.text || ""

    card.appendChild(header)
    card.appendChild(body)
    chatStream.appendChild(card)
    chatStream.scrollTop = chatStream.scrollHeight
}



startButton.addEventListener("click", async function () {

    // Prevents double clicks while connecting
    startButton.disabled = true;
    try {
        if (isRunning === false) {
            try {
                await startAgent();
            }
            catch (error) {
                console.error("Failed to start agent:", error);
                await stopAgent();
                alert("Could not start microphone: " + error.message);
            }
        } else {
            await stopAgent();
        }
    } finally {
        startButton.disabled = false;
    }
})


muteButton.addEventListener("click", function () {
    isMuted = !isMuted

    // Clearing the audioBuffer Because when we SpokeUp and clicking Mute, the audioBuffer may collect samples lesser than 1600 or
    // there is a chance that the packet sent to gemini by the buffer has some leftover samples that are not greater than or equal to 1600.
    // So after we clicked Unmute, the new audio samples mix up and added to the audioBuffer and send to the Gemini.
    // So we clearing it when Mute button is clicked
    audioBuffer = []
    if (isMuted) {
        muteButton.classList.add("active")
        muteButton.title = "Unmute"
    }
    else {
        muteButton.classList.remove("active")
        muteButton.title = "Mute"
    }
})

cameraButton.addEventListener("click", async () => {
    if (!isRunning) return;
    if (!isCameraOn) {
        try {
            await startCamera()
        }
        catch (error) {
            alert("Could not access camera: " + error.message)
        }
    }
    else {
        await stopCamera()
    }
})

clearChatButton.addEventListener("click", () => {
    chatStream.innerHTML = "";
    currentBubble = null;
})

chatForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const text = chatInput.value.trim()
    if (!text || !isRunning || !socket || socket.readyState !== WebSocket.OPEN) {
        return;
    }

    // Cut off any currently playing AI audio immediately
    stopAudioPlayback()

    // Close any open bubble so the typed message starts its own clean bubble
    currentBubble = null
    updateChatTranscript("User", text);
    currentBubble = null

    socket.send(JSON.stringify({type: "text", text}))
    chatInput.value = ""
    chatInput.style.height = "auto"
})

chatInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault()
        chatForm.requestSubmit()
    }
})

chatInput.addEventListener("input", () => {
    chatInput.style.height = "auto"
    chatInput.style.height = `${Math.min(chatInput.scrollHeight, 120)}px`
})

window.addEventListener("beforeunload", () => {
    isRunning = false;
    if (audioProcessor) {
        audioProcessor.disconnect();
    }
    if (micStream) {
        micStream.getTracks().forEach(track => track.stop());
    }
    if (audioContext && audioContext.state !== "closed") {
        audioContext.close();
    }
    if (socket && socket.readyState === WebSocket.OPEN) {
        socket.close(1000, "Page reload");
    }
});