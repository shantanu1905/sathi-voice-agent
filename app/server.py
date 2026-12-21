"""FastAPI app: serves the demo page and a WebSocket that carries one voice call.

WebSocket protocol (browser <-> server)
    browser -> server : binary frames = 16 kHz PCM16 mono microphone audio
    server -> browser : binary frames = 24 kHz PCM16 mono agent audio
                        text frames   = JSON events {"type": user|agent|tool_call|tool_result|
                                                     tool_trace|interrupted|turn_complete|error, ...}
"""
import asyncio
import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket
from fastapi.responses import FileResponse

from app import config, memory
from app.live_agent import LiveVoiceAgent
from app.mcp_hub import MCPHub

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("server")


@asynccontextmanager
async def lifespan(app: FastAPI):
    hub = MCPHub(config.MCP_SERVERS)  # one shared set of MCP processes for all calls
    await hub.start()
    app.state.hub = hub
    log.info("Tools loaded: %s", ", ".join(hub.tool_names))
    yield
    await hub.stop()


app = FastAPI(title="Yatra voice agent", lifespan=lifespan)


@app.get("/")
async def index():
    return FileResponse(config.ROOT / "static" / "index.html")


@app.get("/health")
async def health():
    return {"ok": True, "model": config.LIVE_MODEL, "tools": app.state.hub.tool_names}


@app.websocket("/ws")
async def voice_call(ws: WebSocket):
    await ws.accept()
    call_id = uuid.uuid4().hex[:12]

    if not config.GEMINI_API_KEY:
        await ws.send_json({"type": "error", "message": "GEMINI_API_KEY is not set (see .env.example)."})
        await ws.close()
        return

    audio_in: asyncio.Queue = asyncio.Queue()

    async def send_audio(data: bytes) -> None:
        await ws.send_bytes(data)

    async def send_event(event: dict) -> None:
        await ws.send_json(event)

    async def read_browser() -> None:
        try:
            while True:
                msg = await ws.receive()
                if msg["type"] == "websocket.disconnect":
                    break
                if msg.get("bytes"):
                    await audio_in.put(msg["bytes"])
        finally:
            await audio_in.put(None)  # tells the agent the caller is gone

    # Wire MCPHub live trace events to this WebSocket if MCPHub supports on_trace
    app.state.hub.on_trace = send_event

    # Later: identify the caller (phone hash) and pass real context from memory.load_context()
    agent = LiveVoiceAgent(app.state.hub, caller_context=await memory.load_context(None))
    reader = asyncio.create_task(read_browser())
    try:
        await agent.run(audio_in, send_audio, send_event)
    except Exception as exc:
        log.exception("Call %s failed", call_id)
        message = f"{type(exc).__name__}: {exc}"
        if "404" in str(exc):
            message = (
                f"Gemini rejected the connection (HTTP 404) for model '{config.LIVE_MODEL}'. "
                "Check GEMINI_LIVE_MODEL and that the client uses api_version v1beta (app/config.py). "
                "Try: python -m scripts.probe_live_models"
            )
        try:
            await ws.send_json({"type": "error", "message": message})
        except Exception:
            pass
    finally:
        app.state.hub.on_trace = None
        reader.cancel()
        await memory.save_call(call_id, agent.transcript, agent.tool_log)
        try:
            await ws.close()
        except Exception:
            pass