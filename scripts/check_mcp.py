"""Offline smoke test (no API key, no microphone): starts the MCP servers, lists the tools as
Gemini will see them, calls a few, and builds the Live config. Run: python -m scripts.check_mcp
"""
import asyncio
import json

from google.genai import types

from app import config
from app.mcp_hub import MCPHub


async def main() -> None:
    hub = MCPHub(config.MCP_SERVERS)
    await hub.start()
    try:
        print("\nTools (name -> server):")
        for name, server in hub.tool_names.items():
            print(f"  {name:24s} {server}")

        print("\nSchema sent to Gemini for search_hotels:")
        decl = next(d for d in hub.function_declarations if d.name == "search_hotels")
        print(json.dumps(decl.parameters_json_schema, indent=2))

        calls = [
            ("search_trains", {"origin": "Nagpur", "destination": "Pune", "date": "2027-01-15"}),
            ("check_seat_availability", {"train_number": "12345", "date": "2027-01-15", "travel_class": "3A"}),
            ("search_hotels", {"city": "Pune", "check_in": "2027-01-15", "nights": 3, "max_price_per_night": 3000}),
            ("estimate_trip_cost", {"travelers": 2, "nights": 3, "train_fare_per_person": 900, "hotel_per_night": 2500}),
            ("save_note", {"text": "check-script note"}),
            ("list_notes", {"limit": 2}),
            ("search_hotels", {"city": "Pune"}),            # missing required arg -> error dict
            ("not_a_tool", {}),                              # unknown tool -> error dict
        ]
        for name, args in calls:
            result = await hub.call(name, args)
            print(f"\n{name}({json.dumps(args)})\n  -> {json.dumps(result)[:400]}")

        # Build (but do not open) the Live config to catch schema problems early
        cfg = types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            tools=[types.Tool(function_declarations=hub.function_declarations)],
        )
        print(f"\nLive config built with {len(cfg.tools[0].function_declarations)} function declarations. OK")
    finally:
        await hub.stop()


if __name__ == "__main__":
    asyncio.run(main())
