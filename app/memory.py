"""Memory hooks. Today: a JSON file per call. Later: replace the bodies with Postgres/Redis.

The rest of the app only calls these two functions, so swapping storage is a local change.
"""
import json
from datetime import datetime, timezone

from app.config import ROOT

CALLS_DIR = ROOT / "data" / "calls"


async def load_context(user_id: str | None) -> str:
    """Return a short text summary of what we know about this caller (goes into the prompt).

    TODO (Postgres): look up the user by phone hash, then return profile facts,
    the active trip, the last call summary and open items (~200 tokens).
    """
    return ""


async def save_call(call_id: str, transcript: list[dict], tool_log: list[dict]) -> None:
    """Persist what happened on the call.

    TODO (Postgres): insert into calls / call_turns, then run a background job that summarises
    the call and writes profile_facts and memories (see schema.sql).
    """
    if not transcript and not tool_log:
        return
    CALLS_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "call_id": call_id,
        "saved_at": datetime.now(timezone.utc).isoformat(),
        "transcript": transcript,
        "tool_log": tool_log,
    }
    (CALLS_DIR / f"{call_id}.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False))
