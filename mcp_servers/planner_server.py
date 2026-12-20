"""MCP server #3: planner utilities. Cost maths (so the LLM never does arithmetic) and notes.

Notes are stored in data/notes.json: a stand-in for the Postgres memory tables.
"""
import json
import math
from datetime import datetime, timezone
from pathlib import Path

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("planner")

NOTES_FILE = Path(__file__).resolve().parent.parent / "data" / "notes.json"


def _load() -> list[dict]:
    if NOTES_FILE.exists():
        return json.loads(NOTES_FILE.read_text())
    return []


@mcp.tool()
def estimate_trip_cost(
    travelers: int,
    nights: int,
    train_fare_per_person: int,
    hotel_per_night: int,
    food_per_person_per_day: int = 600,
    local_transport_per_day: int = 500,
    round_trip: bool = True,
    buffer_percent: int = 10,
) -> dict:
    """Estimate total trip cost in INR. Rooms are computed as ceil(travelers / 2).
    Use this for any budget or total question instead of doing arithmetic yourself."""
    days = nights + 1
    rooms = math.ceil(travelers / 2)
    transport = train_fare_per_person * travelers * (2 if round_trip else 1)
    stay = hotel_per_night * nights * rooms
    food = food_per_person_per_day * travelers * days
    local = local_transport_per_day * days
    subtotal = transport + stay + food + local
    buffer = round(subtotal * buffer_percent / 100)
    return {
        "currency": "INR",
        "assumptions": {"travelers": travelers, "nights": nights, "rooms": rooms, "round_trip": round_trip},
        "breakdown": {
            "train_tickets": transport,
            "hotel": stay,
            "food": food,
            "local_transport": local,
            "buffer": buffer,
        },
        "total": subtotal + buffer,
    }


@mcp.tool()
def save_note(text: str) -> dict:
    """Save a short note the caller wants remembered (a preference, a decision or a to-do)."""
    notes = _load()
    notes.append({"text": text, "saved_at": datetime.now(timezone.utc).isoformat()})
    NOTES_FILE.parent.mkdir(parents=True, exist_ok=True)
    NOTES_FILE.write_text(json.dumps(notes, indent=2, ensure_ascii=False))
    return {"saved": True, "total_notes": len(notes)}


@mcp.tool()
def list_notes(limit: int = 5) -> dict:
    """List the most recent saved notes."""
    notes = _load()
    return {"notes": notes[-limit:], "total_notes": len(notes)}


if __name__ == "__main__":
    mcp.run()
