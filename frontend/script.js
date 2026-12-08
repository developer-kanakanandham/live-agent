let micStream;
let audioContext;
let microphoneSource;
let audioProcessor;
let audioBuffer = [];

const TARGET_SAMPLES = 1600;

let nextPlayTime = 0;

let socket;

let activeSource = []

const startButton = document.getElementById("startButton")
const muteButton = document.getElementById("muteButton")

let isRunning = false;
let isMuted = false;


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


async function startAgent() {
    socket = new WebSocket("ws://127.0.0.1:8000/ws")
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
                activeSource.forEach(function (source) {
                    try {
                        source.stop();
                    } catch (error) {}
                });
                activeSource = [];
                if (audioContext) {
                    nextPlayTime = audioContext.currentTime;
                }
                return;
            }

            if (event.data.startsWith("ERROR:")) {
                console.error("Server error:", event.data);
                await stopAgent();
                return;
            }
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
    console.log("Microphone audio processing started")
}


async function stopAgent() {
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

    startButton.classList.remove("active")
    startButton.title = "Start"
    muteButton.disabled = true
    muteButton.classList.remove("active")
    muteButton.title = "Mute"

    console.log("microphone Stopped.");
}


startButton.addEventListener("click", async function () {

    // Prevents double clicks while connecting
    startButton.disabled = true;
    try {
        if (isRunning === false) {
            try {
                await startAgent();

                isRunning = true;
                startButton.classList.add("active");
                startButton.title = "Stop";

                muteButton.disabled = false;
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