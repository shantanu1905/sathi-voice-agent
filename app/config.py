"""Central settings. Everything you will want to change later lives here."""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from mcp import StdioServerParameters

load_dotenv()

ROOT = Path(__file__).resolve().parent.parent

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
LIVE_MODEL = os.getenv("GEMINI_LIVE_MODEL", "gemini-live-1")
VOICE = os.getenv("GEMINI_VOICE", "Zephyr")
GREET_ON_START = os.getenv("GREET_ON_START", "1") == "1"

# Default: Gemini Developer API (AI Studio key). Leave GEMINI_USE_VERTEX unset.
USE_VERTEX = os.getenv("GEMINI_USE_VERTEX", "").strip().lower() in ("1", "true")


def make_client():
    from google import genai
    if USE_VERTEX:
        return genai.Client(vertexai=True, api_key=GEMINI_API_KEY)
    # api_version="v1beta" is required: without it the Live connection can 404 on newer SDKs
    return genai.Client(api_key=GEMINI_API_KEY, http_options={"api_version": "v1beta"})

# Audio formats the Live API expects / produces
MIC_SAMPLE_RATE = 16000      # PCM16 mono in
SPEAKER_SAMPLE_RATE = 24000  # PCM16 mono out


def _server(script: str) -> StdioServerParameters:
    # Each MCP server is a separate process we talk to over stdio.
    return StdioServerParameters(
        command=sys.executable,
        args=[str(ROOT / "mcp_servers" / script)],
    )


# To add a capability: write a new MCP server and register it here. Nothing else changes.
# (Later you can point an entry at a remote/HTTP MCP server instead of a local script.)
MCP_SERVERS: dict[str, StdioServerParameters] = {
    "trains": _server("trains_server.py"),
    "hotels": _server("hotels_server.py"),
    "planner": _server("planner_server.py"),
}
