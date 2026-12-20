"""MCP server #1: trains. Returns deterministic MOCK data (same query -> same answer).

Replace the bodies with a real railway API later; keep the tool names and arguments the same.
"""
import hashlib
import random

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("trains")

CLASSES = {"SL": 1.0, "3A": 2.4, "2A": 3.4, "1A": 5.5}
TRAIN_NAMES = ["Rajdhani Express", "Intercity Superfast", "Jan Shatabdi", "Garib Rath", "Duronto Express"]


def _rng(*parts: str) -> random.Random:
    digest = hashlib.md5("|".join(p.lower().strip() for p in parts).encode()).hexdigest()
    return random.Random(int(digest, 16))


def _hhmm(minutes: int) -> str:
    minutes %= 24 * 60
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


@mcp.tool()
def search_trains(origin: str, destination: str, date: str) -> dict:
    """Search trains between two cities on a date (YYYY-MM-DD). Returns up to 3 trains with
    departure/arrival times, duration and fare per class. Demo data, not live."""
    rng = _rng(origin, destination, date)
    base_fare = rng.randint(250, 700)
    trains = []
    for i in range(3):
        depart = rng.randint(5 * 60, 22 * 60)
        duration = rng.randint(5 * 60, 14 * 60)
        trains.append(
            {
                "train_number": str(rng.randint(10000, 22999)),
                "name": TRAIN_NAMES[(i + rng.randint(0, 4)) % len(TRAIN_NAMES)],
                "departs": _hhmm(depart),
                "arrives": _hhmm(depart + duration),
                "duration_hours": round(duration / 60, 1),
                "fare_inr": {cls: round(base_fare * mult) for cls, mult in CLASSES.items()},
            }
        )
    trains.sort(key=lambda t: t["departs"])
    return {"origin": origin, "destination": destination, "date": date, "trains": trains, "source": "mock"}


@mcp.tool()
def check_seat_availability(train_number: str, date: str, travel_class: str = "3A") -> dict:
    """Check seat availability for a train number, date (YYYY-MM-DD) and class (SL, 3A, 2A, 1A).
    Demo data, not live."""
    rng = _rng(train_number, date, travel_class)
    seats = rng.choice([0, 0, 4, 12, 27, 45])
    status = f"AVAILABLE {seats}" if seats else f"WAITLIST {rng.randint(1, 30)}"
    return {
        "train_number": train_number,
        "date": date,
        "class": travel_class.upper(),
        "status": status,
        "source": "mock",
    }


if __name__ == "__main__":
    mcp.run()  # stdio transport
