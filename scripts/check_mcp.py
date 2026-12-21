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
            print(f"  {name:28s} {server}")

        print("\nSchema sent to Gemini for search_trains:")
        decl = next(d for d in hub.function_declarations if d.name == "search_trains")
        print(json.dumps(decl.parameters_json_schema, indent=2))

        calls = [
            # --- Trains server (updated tools & schemas) ---
            ("get_station_code", {"station_name": "Nagpur"}),
            ("get_all_station_codes", {"station_name": "Pune"}),
            ("search_trains", {"from_station_code": "NGP", "to_station_code": "PUNE", "travel_date": "2027-01-15"}),
            ("analyze_trains_for_route", {"from_station_code": "NGP", "to_station_code": "PUNE", "travel_date": "2027-01-15"}),
            ("get_cheapest_trains", {"from_station_code": "NGP", "to_station_code": "PUNE", "travel_date": "2027-01-15", "class_preference": "SL", "limit": 3}),
            ("get_fastest_trains", {"from_station_code": "NGP", "to_station_code": "PUNE", "travel_date": "2027-01-15", "limit": 3}),
            (
                "analyze_train_itinerary",
                {
                    "option_name": "Nagpur to Pune Test",
                    "legs": [
                        {
                            "mode": "train",
                            "from": "Nagpur",
                            "to": "Pune",
                            "from_code": "NGP",
                            "to_code": "PUNE",
                            "journey_date": "2027-01-15",
                        }
                    ],
                },
            ),
            # --- Other servers (unchanged) ---
            ("search_hotels", {"city": "Pune", "check_in": "2027-01-15", "nights": 3, "max_price_per_night": 3000}),
            ("estimate_trip_cost", {"travelers": 2, "nights": 3, "train_fare_per_person": 900, "hotel_per_night": 2500}),
            ("save_note", {"text": "check-script note"}),
            ("list_notes", {"limit": 2}),
            # --- Error handling checks ---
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