"""MCP server #2: hotels. Deterministic MOCK data.

Later: call a real hotel API, or hand off to the outbound "call the hotel" agent
(add a tool like request_hotel_call(hotel_name, phone, questions) that queues a job).
"""
import hashlib
import random

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("hotels")

STYLES = [
    ("Grand Residency", "mid-range", 1.0),
    ("Heritage Inn", "mid-range", 1.15),
    ("Budget Stay", "budget", 0.55),
    ("Riverside Palace", "luxury", 2.6),
    ("Backpackers Hub", "budget", 0.35),
    ("Comfort Suites", "mid-range", 0.9),
]


@mcp.tool()
def search_hotels(city: str, check_in: str, nights: int = 1, max_price_per_night: int = 0) -> dict:
    """Search hotels in a city for a check-in date (YYYY-MM-DD) and number of nights.
    Optionally filter by maximum price per night in INR (0 means no limit). Returns up to 3 options. Demo data, not live."""
    digest = hashlib.md5(f"{city.lower().strip()}|{check_in}".encode()).hexdigest()
    rng = random.Random(int(digest, 16))
    base = rng.randint(1800, 3200)
    options = []
    for name, tier, mult in rng.sample(STYLES, k=len(STYLES)):
        price = round(base * mult / 50) * 50
        if max_price_per_night and price > max_price_per_night:
            continue
        options.append(
            {
                "hotel_id": f"{city[:3].upper()}-{rng.randint(100, 999)}",
                "name": f"{city.title()} {name}",
                "tier": tier,
                "price_per_night_inr": price,
                "total_inr": price * max(nights, 1),
                "breakfast_included": rng.random() > 0.5,
                "rooms_left": rng.randint(1, 9),
                "free_cancellation": rng.random() > 0.4,
            }
        )
    options = sorted(options, key=lambda o: o["price_per_night_inr"])[:3]
    return {"city": city, "check_in": check_in, "nights": nights, "hotels": options, "source": "mock"}


if __name__ == "__main__":
    mcp.run()
