import pyaudio
import wave
import queue

class AudioInputGenerator:
    """
    A class to capture microphone audio in real-time.
    Perfect for streaming audio directly to Voice AI models (like Whisper, Gemini Live, etc).
    Default settings: 16kHz, 16-bit PCM, Mono.
    """
    def __init__(self, rate=16000, chunk=1024, channels=1):
        self.rate = rate
        self.chunk = chunk
        self.channels = channels
        self.format = pyaudio.paInt16
        self.q = queue.Queue()
        self.audio = pyaudio.PyAudio()
        self.stream = None

    def _callback(self, in_data, frame_count, time_info, status):
        """This callback is called by PyAudio for each audio block."""
        self.q.put(in_data)
        return (None, pyaudio.paContinue)

    def stream_audio(self):
        """
        Generator that yields continuous audio chunks from the microphone.
        You can pass the output of this directly to streaming AI APIs.
        """
        self.stream = self.audio.open(
            format=self.format,
            channels=self.channels,
            rate=self.rate,
            input=True,
            frames_per_buffer=self.chunk,
            stream_callback=self._callback
        )
        print(f"🎙️ Microphone started at {self.rate}Hz!")
        print("Listening... (Press Ctrl+C to stop)")

        try:
            while True:
                # Yield data as soon as it's available in the queue
                chunk = self.q.get()
                yield chunk
        except KeyboardInterrupt:
            print("\n⏹️ Microphone streaming stopped by user.")
        finally:
            self.stop()

    def stop(self):
        """Cleans up the audio stream and PyAudio object."""
        if self.stream is not None:
            self.stream.stop_stream()
            self.stream.close()
            self.stream = None
        self.audio.terminate()


if __name__ == "__main__":
    # Example Usage: Record exactly 5 seconds of audio and save it to a WAV file
    # This verifies that the 16,000 Hz audio capture is working correctly.
    
    streamer = AudioInputGenerator(rate=16000)
    audio_generator = streamer.stream_audio()
    
    frames = []
    chunk_count = 0
    # Calculate how many chunks we need for 5 seconds
    max_chunks = int(16000 / streamer.chunk * 5)
    
    print("Recording 5 seconds of test audio...")
    
    try:
        for audio_chunk in audio_generator:
            frames.append(audio_chunk)
            chunk_count += 1
            
            # Print a simple progress indicator
            if chunk_count % 15 == 0:
                print(".", end="", flush=True)
                
            if chunk_count >= max_chunks:
                break
    finally:
        streamer.stop()
        print() # newline
        
    if frames:
        # Save the captured chunks to a .wav file at 16kHz
        filename = "test_recording_16k.wav"
        wf = wave.open(filename, 'wb')
        wf.setnchannels(streamer.channels)
        wf.setsampwidth(pyaudio.PyAudio().get_sample_size(streamer.format))
        wf.setframerate(streamer.rate)
        wf.writeframes(b''.join(frames))
        wf.close()
        print(f"✅ Successfully saved test recording to '{filename}'.")
        print("You can play this file to verify the microphone input quality.")
