
import os
import asyncio
import pyaudio

from dotenv import load_dotenv
from google import genai
from google.genai import types


# ==========================================
# CONFIGURATION
# ==========================================

load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")

if not API_KEY:
    raise ValueError("GEMINI_API_KEY not found in .env")

MODEL = "gemini-live-1"

FORMAT = pyaudio.paInt16
CHANNELS = 1

INPUT_RATE = 16000
OUTPUT_RATE = 24000

CHUNK_SIZE = 1024

# Prevent excessive audio buffering
QUEUE_SIZE = 20


# ==========================================
# GEMINI CLIENT
# ==========================================

client = genai.Client(
    api_key=API_KEY,
    http_options={
        "api_version": "v1beta"
    }
)


# ==========================================
# AUDIO INITIALIZATION
# ==========================================

pya = pyaudio.PyAudio()

mic_stream = None
speaker_stream = None

audio_queue = asyncio.Queue(maxsize=QUEUE_SIZE)


# ==========================================
# MICROPHONE
# ==========================================

async def start_microphone():

    global mic_stream

    device = pya.get_default_input_device_info()

    print(f"\nMicrophone: {device['name']}")

    mic_stream = await asyncio.to_thread(
        pya.open,
        format=FORMAT,
        channels=CHANNELS,
        rate=INPUT_RATE,
        input=True,
        input_device_index=int(device["index"]),
        frames_per_buffer=CHUNK_SIZE
    )

    print("Microphone started successfully!")


async def listen_microphone():

    print("\nListening... Speak now!")

    while True:

        data = await asyncio.to_thread(
            mic_stream.read,
            CHUNK_SIZE,
            exception_on_overflow=False
        )

        # Avoid indefinitely blocking microphone capture
        if audio_queue.full():
            try:
                audio_queue.get_nowait()
            except asyncio.QueueEmpty:
                pass

        await audio_queue.put(data)


# ==========================================
# SEND AUDIO TO GEMINI
# ==========================================

async def send_audio(session):

    print("Audio streaming started.")

    while True:

        data = await audio_queue.get()

        await session.send_realtime_input(
            audio=types.Blob(
                data=data,
                mime_type="audio/pcm;rate=16000"
            )
        )


# ==========================================
# RECEIVE GEMINI RESPONSE
# ==========================================

async def receive_audio(session):

    print("Gemini response listener started.")

    async for response in session.receive():

        content = response.server_content

        if not content:
            continue

        # User speech transcription
        if content.input_transcription:

            text = content.input_transcription.text

            if text:
                print(f"\nYou: {text}")

        # Gemini response transcription
        if content.output_transcription:

            text = content.output_transcription.text

            if text:
                print(f"\nGemini: {text}")

        # Play generated audio
        if content.model_turn:

            for part in content.model_turn.parts:

                if part.inline_data:

                    audio_data = part.inline_data.data

                    await asyncio.to_thread(
                        speaker_stream.write,
                        audio_data
                    )

        # Response completed
        if content.turn_complete:
            print("\nListening for your next question...")


# ==========================================
# SESSION CONFIGURATION
# ==========================================

def get_live_config():

    return types.LiveConnectConfig(

        response_modalities=["AUDIO"],

        input_audio_transcription=
            types.AudioTranscriptionConfig(),

        output_audio_transcription=
            types.AudioTranscriptionConfig(),

        system_instruction=(
            "You are a friendly real-time AI voice assistant. "
            "Listen carefully to the user. "
            "Respond naturally and conversationally. "
            "Keep answers concise unless asked for details. "
            "Do not repeat the user's question."
        ),

        speech_config=types.SpeechConfig(

            voice_config=types.VoiceConfig(

                prebuilt_voice_config=
                    types.PrebuiltVoiceConfig(
                        voice_name="Zephyr"
                    )

            )

        ),

        # Gemini automatically detects speech activity.
        realtime_input_config=
            types.RealtimeInputConfig(
                automatic_activity_detection=
                    types.AutomaticActivityDetection(
                        disabled=False
                    )
            )
    )


# ==========================================
# RUN VOICE ASSISTANT
# ==========================================

async def main():

    global speaker_stream

    tasks = []

    try:

        print("\nInitializing audio devices...")

        await start_microphone()

        speaker_stream = await asyncio.to_thread(
            pya.open,
            format=FORMAT,
            channels=CHANNELS,
            rate=OUTPUT_RATE,
            output=True,
            frames_per_buffer=CHUNK_SIZE
        )

        print("Speaker initialized.")

        print("\nConnecting to Gemini Live...")

        config = get_live_config()

        async with client.aio.live.connect(
            model=MODEL,
            config=config
        ) as session:

            print("\nConnected successfully!")
            print("Speak into your microphone.")
            print("Press CTRL+C to stop.\n")

            # Create independent asynchronous tasks
            tasks = [

                asyncio.create_task(
                    listen_microphone(),
                    name="Microphone"
                ),

                asyncio.create_task(
                    send_audio(session),
                    name="AudioSender"
                ),

                asyncio.create_task(
                    receive_audio(session),
                    name="GeminiReceiver"
                )

            ]

            # Monitor all tasks
            done, pending = await asyncio.wait(
                tasks,
                return_when=asyncio.FIRST_COMPLETED
            )

            # Detect unexpected task termination
            for task in done:

                if task.cancelled():
                    continue

                error = task.exception()

                if error:
                    print(
                        f"\n{task.get_name()} failed: {error!r}"
                    )
                    raise error

                else:
                    raise RuntimeError(
                        f"{task.get_name()} stopped unexpectedly."
                    )

    except asyncio.CancelledError:

        print("\nAssistant cancelled.")

        raise

    except Exception as e:

        print("\nAssistant encountered an error:")
        print(repr(e))

    finally:

        print("\nCleaning up...")

        for task in tasks:

            if not task.done():
                task.cancel()

        if tasks:

            await asyncio.gather(
                *tasks,
                return_exceptions=True
            )

        if mic_stream:

            if mic_stream.is_active():
                mic_stream.stop_stream()

            mic_stream.close()

        if speaker_stream:

            if speaker_stream.is_active():
                speaker_stream.stop_stream()

            speaker_stream.close()

        pya.terminate()

        print("Assistant stopped.")


# ==========================================
# ENTRY POINT
# ==========================================

if __name__ == "__main__":

    try:

        asyncio.run(main())

    except KeyboardInterrupt:

        print("\nStopping voice assistant...")
