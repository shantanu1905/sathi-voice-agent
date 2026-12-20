"""Tries a real Live connection with each candidate model and tells you which ones work.
Run: python -m scripts.probe_live_models
Put the first model marked OK into GEMINI_LIVE_MODEL in .env
"""
import asyncio

from app import config

CANDIDATES = [
    "gemini-live-1",
    "gemini-4-live",
    "gemini-3.8-live",
    "gemini-3.1-flash-live-preview",
    "gemini-2.5-flash-native-audio-preview-12-2025",
    "gemini-2.5-flash-native-audio-preview-09-2025",
    "gemini-live-2.5-flash-preview",
    "gemini-live-2.5-flash-native-audio",
    "gemini-live-2.5-flash-preview-native-audio-09-2025",
]
if config.LIVE_MODEL not in CANDIDATES:
    CANDIDATES.insert(0, config.LIVE_MODEL)


async def probe(client, model: str) -> str:
    try:
        async with client.aio.live.connect(model=model, config={"response_modalities": ["AUDIO"]}) as session:
            await session.send_realtime_input(text="Say hello in one short sentence.")

            async def first_message():
                async for msg in session.receive():
                    return msg

            await asyncio.wait_for(first_message(), timeout=15)
        return "OK"
    except asyncio.TimeoutError:
        return "connected, but no reply within 15s (may still work)"
    except Exception as exc:
        return f"FAILED: {type(exc).__name__}: {str(exc)[:160]}"


async def main() -> None:
    if not config.GEMINI_API_KEY:
        print("GEMINI_API_KEY is empty. Check your .env file.")
        return
    client = config.make_client()
    print("Key prefix:", config.GEMINI_API_KEY[:4] + "...", "| using Vertex:", config.USE_VERTEX, "\n")
    for model in CANDIDATES:
        print(f"{model:50s} {await probe(client, model)}")


if __name__ == "__main__":
    asyncio.run(main())
