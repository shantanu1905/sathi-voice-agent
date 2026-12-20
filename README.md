# Yatra: Gemini Live voice agent + MCP tools (starter template)

A browser voice call to a Gemini Live agent that uses three MCP servers (trains, hotels, planner).
Travel data is deterministic **mock data**; the structure is what you extend.

```
Browser mic/speaker ──WebSocket──> FastAPI (app/server.py)
                                      │
                               LiveVoiceAgent (app/live_agent.py) <──> Gemini Live API
                                      │ function calls
                                  MCPHub (app/mcp_hub.py)
                        ┌─────────────┼──────────────┐
                  trains_server   hotels_server   planner_server   (mcp_servers/, stdio)
```

## Run

```bash
python -m venv venv && source venv/bin/activate     # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                  # add GEMINI_API_KEY
python -m scripts.check_mcp                           # offline test of the MCP layer (no key needed)
uvicorn app.server:app --reload
```
Open http://localhost:8000, click **Start call**, and use headphones.

Try: "Find trains from Nagpur to Pune on January 15th" · "Is there a 3A seat on that first train?" ·
"Hotels in Pune under 3000 for 3 nights" · "What will it cost for 2 people?" · "Save a note that I prefer window seats."

## Where to extend

| You want to... | Change this |
|---|---|
| Add a capability (flights, places, weather) | New file in `mcp_servers/` + one line in `app/config.py`. Tool names must be unique. |
| Use real data | Replace the function bodies in an MCP server; keep names and arguments. |
| Change personality/rules | `app/prompts.py` |
| Remember callers (Postgres/Redis) | Implement `load_context()` / `save_call()` in `app/memory.py` (schema in `schema.sql`) |
| Switch model or voice | `GEMINI_LIVE_MODEL`, `GEMINI_VOICE` in `.env` |
| Put it on a phone line (Twilio) | `LiveVoiceAgent` only needs an audio-in queue and two send callbacks. Write a new transport (see below). |

### Twilio later
Keep `mcp_hub.py`, `prompts.py`, `memory.py` and the MCP servers. Two options:
1. **Agent Connect / Media Streams + Gemini Live:** a new WebSocket handler that converts Twilio's 8 kHz mu-law audio to 16 kHz PCM for `audio_in` and back for `send_audio`.
2. **Conversation Relay:** Twilio does speech-to-text and text-to-speech, so swap the Live session for a text Gemini model with the same MCP tools. Reuse `MCPHub.function_declarations` and `hub.call`.

## Notes
- **Connection:** the client is created with `api_version="v1beta"` (see `config.make_client`). Without it the Live connection can fail with `HTTP 404` on newer SDK versions.
- **MCP version:** pinned to `mcp<2`. Version 2 renamed `FastMCP` to `MCPServer` and changed other APIs.
- **Model names change.** `gemini-live-1` is confirmed working; if it stops, run `python -m scripts.probe_live_models`.
- `app/live_agent.py` is the only file that talks to the Live API. If a Live API option changes (voice, VAD, session length limits), it's in `_build_config()`.
- Each call spawns no new MCP processes: one shared set is started at app boot (`lifespan`).
- Free-tier Gemini usage may be used by Google to improve products: don't test with real callers' personal data.
