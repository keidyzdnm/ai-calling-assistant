import wave
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

# Set up the wave file to save the output efficiently (as per user template)
def wave_file(filename, pcm, channels=1, rate=24000, sample_width=2):
    with wave.open(filename, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sample_width)
        wf.setframerate(rate)
        wf.writeframes(pcm)

def main():
    client = genai.Client()
    
    # --- FLOW INIT: Load the Audio ---
    print("Loading input audio from test_recording_16k.wav...")
    # We must read the file securely with its full standard '.wav' RIFF headers 
    # instead of stripped PCM frames, otherwise Gemini hears garbage static!
    with open("test_recording_16k.wav", "rb") as f:
        full_wav_byte_data = f.read()
    
    # --- STEP 1: Speech-to-Text (Transcription) ---
    print("\n--- STEP 1: Converting Audio to Text ---")
    try:
        transcription_response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=[
                "Please transcribe exactly what is said in this audio file. If you do not hear speech, strictly output [NO SPEECH DETECTED]. Output ONLY the transcription text.",
                types.Part.from_bytes(data=full_wav_byte_data, mime_type="audio/wav")
            ]
        )
        user_query_text = transcription_response.text.strip()
        print(f"User Query Transcribed: \"{user_query_text}\"")
        
        # Export the user input transcription reliably to a file
        transcription_filename = "user_query_transcription.txt"
        with open(transcription_filename, "w") as f:
            f.write(user_query_text)
        print(f"✅ STT Transcription elegantly exported to '{transcription_filename}'")
        
    except Exception as e:
        print(f"Error during audio transcription step: {e}")
        return

    # --- STEP 2: LLM Processing with System Prompt ---
    print("\n--- STEP 2: Processing as Voice Assistant ---")
    try:
        voice_assistant_instruction = (
            "You are a helpful and conversational voice assistant. "
            "You have to prepare a script answering the user query. "
            "This script will be used directly for a Text-To-Speech (TTS) engine, "
            "so write it as a natural, spoken response. Do not use markdown formatting, "
            "emojis, special characters, or bullet points since they can't be spoken. "
            "Make it sound warm, concise, and human."
        )

        assistant_response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=user_query_text,
            config=types.GenerateContentConfig(
                system_instruction=voice_assistant_instruction,
                temperature=0.7 
            )
        )
        
        script_text = assistant_response.text.strip()
        print(f"Generated Assistant Script:\n\n{script_text}\n")
        
        output_filename = "assistant_script_output.txt"
        with open(output_filename, "w") as f:
            f.write(script_text)
            
    except Exception as e:
        print(f"Error during assistant processing step: {e}")
        return

    # --- STEP 3: Text-To-Speech Output Generation ---
    print("\n--- STEP 3: Converting Voice Script into Audio (TTS) ---")
    try:
        # Triggering the TTS generation directly from the isolated Voice Script using the user's template
        tts_response = client.models.generate_content(
            model="gemini-2.5-flash-preview-tts",
            contents=script_text,
            config=types.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=types.SpeechConfig(
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(
                            voice_name='Kore', # Engaging the chosen Persona
                        )
                    )
                ),
            )
        )
        
        # Accessing the purely synthesized payload
        audio_pcm_data = tts_response.candidates[0].content.parts[0].inline_data.data
        
        # Outputting utilizing the specific user provided `wave_file` utility function
        file_name = 'out.wav'
        wave_file(file_name, audio_pcm_data)
        
        print(f"✅ Success! Assistant Voice Response dynamically saved natively to '{file_name}'!")
        
    except Exception as e:
        print(f"Error during Text-To-Speech generation step: {e}")

if __name__ == "__main__":
    main()
