class AudioProcessor extends AudioWorkletProcessor {

    constructor() {
        super()
        this.targetSampleRate = 16000;
    }

    downsampleTo16k(samples, inputRate) {
        if (inputRate === this.targetSampleRate) {
            return samples
        }
        const ratio = inputRate/this.targetSampleRate
        const outputLength = Math.floor(samples.length / ratio)
        const result = new Float32Array(outputLength)
        for (let i = 0; i < outputLength; i++) {
            const srcIndex = i * ratio;
            const low = Math.floor(srcIndex);
            const high = Math.min(low + 1, samples.length - 1);
            const frac = srcIndex - low;
            result[i] = samples[low] * (1 - frac) + samples[high] * frac;
        }
        return result
    }

    process(inputs) {
        const input = inputs[0]
        if (input.length > 0) {
            const audioSamples = this.downsampleTo16k(input[0], sampleRate)
            this.port.postMessage(audioSamples.slice())
        }
        return true;
    }
}
registerProcessor("audio-processor", AudioProcessor)