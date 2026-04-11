import wave
import pyaudio
import numpy as np
from dotenv import load_dotenv
from google import genai
from google.genai import types
from calendar_tool import book_meeting

load_dotenv()

def record_audio(filename="user_input.wav", max_seconds=30, silence_timeout=5, rate=16000, silence_threshold=800):
    """Securely captures microphone audio with active silence detection."""
    p = pyaudio.PyAudio()
    stream = p.open(format=pyaudio.paInt16, channels=1, rate=rate, input=True, frames_per_buffer=1024)
    print(f"\n🔴 [Mic is Active] - Listening up to {max_seconds}s (Will auto-stop after {silence_timeout}s of silence)...")
    
    frames = []
    silent_chunks = 0
    chunks_per_second = rate / 1024
    max_silent_chunks = int(silence_timeout * chunks_per_second)
    max_total_chunks = int(max_seconds * chunks_per_second)
    
    # exception_on_overflow=False prevents dropping audio on high CPU loads
    for _ in range(max_total_chunks):
        data = stream.read(1024, exception_on_overflow=False)
        frames.append(data)
        
        # Analyze the volume block to detect actual silence
        audio_data = np.frombuffer(data, dtype=np.int16)
        volume = np.max(np.abs(audio_data))
        
        if volume < silence_threshold:
            silent_chunks += 1
        else:
            silent_chunks = 0
            
        if silent_chunks >= max_silent_chunks:
            print(f"⏳ {silence_timeout}s of silence detected. Stopping recording smoothly.")
            break
            
    print("🟢 [Mic Closed] - Processing...\n")
    stream.stop_stream()
    stream.close()
    p.terminate()
    
    with wave.open(filename, 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(p.get_sample_size(pyaudio.paInt16))
        wf.setframerate(rate)
        wf.writeframes(b''.join(frames))

def play_audio(filename="assistant_output.wav"):
    """Plays back the assistant's voice through your speakers."""
    with wave.open(filename, 'rb') as wf:
        p = pyaudio.PyAudio()
        stream = p.open(format=p.get_format_from_width(wf.getsampwidth()),
                        channels=wf.getnchannels(),
                        rate=wf.getframerate(),
                        output=True)
        chunk = 1024
        data = wf.readframes(chunk)
        print("🔊 Playing Voice Response...")
        while len(data) > 0:
            stream.write(data)
            data = wf.readframes(chunk)
        stream.stop_stream()
        stream.close()
        p.terminate()

def tts_save_audio(filename, pcm, channels=1, rate=24000, sample_width=2):
    """Saves the output Gemini TTS pcm stream to a wav file."""
    with wave.open(filename, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sample_width)
        wf.setframerate(rate)
        wf.writeframes(pcm)

def main():
    client = genai.Client()
    
    # Initialize the ongoing conversation! This stores history completely automatically.
    print("Initiating Memory Banks & System Context...")
    voice_assistant_instruction = (
        "You are a helpful and highly conversational AI voice assistant. "
        "Engage with the user naturally. You MUST remember past conversation context. "
        "Keep your answers concise, warm, and incredibly human-like. "
        "Do not use markdown formatting, emojis, special characters, or bullet points "
        "since your output is read directly by a Text-To-Speech engine."
    )
    
    # Active Gemini Chat Session holds historical context between requests natively
    chat_session = client.chats.create(
        model="gemini-2.5-flash",
        config=types.GenerateContentConfig(
            system_instruction=voice_assistant_instruction,
            temperature=0.7,
            tools=[book_meeting] # Injects the Native Python Google Calendar Tool!
        )
    )
    
    print("✅ System Ready! Stateful Voice Assistant is online.\n")
    print("=" * 60)
    
    turn_count = 1
    input_wav = "user_input.wav"
    output_wav = "assistant_output.wav"
    
    while True:
        try:
            print(f"--- Conversation Turn {turn_count} ---")
            
            # --- INPUT: Trigger via terminal to begin recording ---
            input("⌨️  Press [ENTER] to start recording your voice...")
            record_audio(filename=input_wav, max_seconds=30, silence_timeout=5)
            
            # --- PHASE 1: Transcribe (STT) ---
            with open(input_wav, "rb") as f:
                full_wav_byte_data = f.read()
                
            transcription_response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=[
                    "Please transcribe exactly what is said. If you do not hear speech, strictly output [SILENCE]. Output ONLY the transcription text.",
                    types.Part.from_bytes(data=full_wav_byte_data, mime_type="audio/wav")
                ]
            )
            user_query_text = transcription_response.text.strip()
            
            if "[SILENCE]" in user_query_text.upper():
                print("⚠️  No speech detected. Skipping turn...\n")
                continue
                
            print(f"🗣️  You: \"{user_query_text}\"")
            
            # --- PHASE 2: LLM Chat Processing (History is injected naturally here) ---
            assistant_response = chat_session.send_message(user_query_text)
            script_text = assistant_response.text.strip()
            print(f"🤖 Assistant Internal Script: \"{script_text}\"\n")
            
            # --- LOGGING: Dynamically append the STT / TTS script traces to a conversation log ---
            with open("conversation_history.txt", "a") as log_file:
                log_file.write(f"User: {user_query_text}\n")
                log_file.write(f"Assistant: {script_text}\n\n")
            
            # --- PHASE 3: Text-To-Speech Generation (TTS) ---
            tts_response = client.models.generate_content(
                model="gemini-2.5-flash-preview-tts",
                contents=script_text,
                config=types.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types.SpeechConfig(
                        voice_config=types.VoiceConfig(
                            prebuilt_voice_config=types.PrebuiltVoiceConfig(
                                voice_name='Kore', 
                            )
                        )
                    ),
                )
            )
            
            # Extract pure AI Voice Payload
            audio_pcm_data = tts_response.candidates[0].content.parts[0].inline_data.data
            tts_save_audio(output_wav, audio_pcm_data)
            
            # --- OUTPUT: Speak the payload back to the user ---
            play_audio(output_wav)
            
            print("-" * 60)
            turn_count += 1
            
        except KeyboardInterrupt:
            print("\n\n🛑 Voice Assistant Connection Terminated cleanly. Goodbye!")
            break
        except Exception as e:
            print(f"\n⚠️  An error occurred in the pipeline: {e}")
            break

if __name__ == "__main__":
    main()
