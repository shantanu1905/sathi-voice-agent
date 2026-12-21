from datetime import datetime
import re
from statistics import mean, median
from typing import Dict, List, Optional

import requests
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("trains-server")

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://www.easemytrip.com",
    "Referer": "https://www.easemytrip.com/railways/",
}
# ------------------------------------------------------------------------
# Internal helpers (from your base code)
# ------------------------------------------------------------------------

def _search_trains_raw(
    from_station: str,
    to_station: str,
    travel_date: str,
    coupon_code: str = "",
) -> Optional[List[Dict]]:
    """Search for trains between stations using EaseMyTrip API."""
    url = "https://railways.easemytrip.com/Train/_TrainBtwnStationList"
    headers = {"Content-Type": "application/json"}
    payload = {
        "fromSec": from_station,
        "toSec": to_station,
        "fromdate": travel_date,
        "couponCode": coupon_code,
    }

    try:
        response = requests.post(url, headers=headers, json=payload, timeout=30)
        response.raise_for_status()
        data = response.json()

        trains = []
        if "trainBtwnStnsList" in data and data["trainBtwnStnsList"]:
            for train in data["trainBtwnStnsList"]:
                train_data = {
                    "trainName": train.get("trainName"),
                    "trainNumber": train.get("trainNumber"),
                    "arrivalTime": train.get("arrivalTime"),
                    "departureTime": train.get("departureTime"),
                    "duration": train.get("duration"),
                    "distance": train.get("distance"),
                    "fromStnName": train.get("fromStnName"),
                    "fromStnCode": train.get("fromStnCode"),
                    "toStnName": train.get("toStnName"),
                    "toStnCode": train.get("toStnCode"),
                    "ArrivalDate": train.get("ArrivalDate"),
                    "departuredate": train.get("departuredate"),
                    "classes": [],
                }

                if "TrainClassWiseFare" in train and train["TrainClassWiseFare"]:
                    for fare in train["TrainClassWiseFare"]:
                        class_data = {
                            "className": fare.get("enqClassName"),
                            "enqClass": fare.get("enqClass"),
                            "quotaName": fare.get("quotaName"),
                            "totalFare": fare.get("totalFare"),
                            "availablityDate": None,
                            "availablityStatus": None,
                        }

                        if "avlDayList" in fare and fare["avlDayList"]:
                            avl = fare["avlDayList"][0]
                            class_data["availablityDate"] = avl.get("availablityDate")
                            class_data["availablityStatus"] = avl.get("availablityStatus")

                        train_data["classes"].append(class_data)

                trains.append(train_data)

        return trains

    except requests.exceptions.RequestException as e:
        print(f"Error searching trains: {e}")
        return None


def _format_date_ddmmyyyy(date_str: str) -> str:
    """Convert YYYY-MM-DD to DD/MM/YYYY if needed; otherwise return as-is."""
    try:
        date_obj = datetime.strptime(date_str, "%Y-%m-%d")
        return date_obj.strftime("%d/%m/%Y")
    except ValueError:
        return date_str


def _calculate_average_fares(trains_data: List[Dict]) -> Dict:
    class_fares = {
        "3A": [],
        "2A": [],
        "1A": [],
        "SL": [],
        "3E": [],
        "CC": [],
        "2S": [],
    }
    class_names = {
        "3A": "AC 3 Tier",
        "2A": "AC 2 Tier",
        "1A": "First AC",
        "SL": "Sleeper",
        "3E": "AC 3 Economy",
        "CC": "Chair Car",
        "2S": "Second Sitting",
    }

    for train in trains_data:
        for cls in train.get("classes", []):
            enq_class = (cls.get("enqClass") or "").upper()
            fare = cls.get("totalFare")
            if fare and enq_class in class_fares:
                try:
                    class_fares[enq_class].append(float(fare))
                except (ValueError, TypeError):
                    continue

    averages = {}
    for code, fares in class_fares.items():
        if fares:
            averages[class_names[code]] = {
                "average": round(mean(fares), 2),
                "min": round(min(fares), 2),
                "max": round(max(fares), 2),
                "median": round(median(fares), 2),
                "count": len(fares),
            }
    return averages


def _get_trains_with_available_tickets(trains_data: List[Dict]) -> List[Dict]:
    available_trains = []

    for train in trains_data:
        available_classes = []
        total_available_seats = 0

        for cls in train.get("classes", []):
            status = cls.get("availablityStatus") or ""
            if "AVAILABLE" in status.upper() and "RLWL" not in status.upper() and "WL" not in status.upper():
                match = re.search(r"AVAILABLE-(\d+)", status, re.IGNORECASE)
                seats = int(match.group(1)) if match else 0

                available_classes.append({
                    "class_name": cls.get("className"),
                    "class_code": cls.get("enqClass"),
                    "fare": cls.get("totalFare"),
                    "available_seats": seats,
                    "status": status,
                })
                total_available_seats += seats

        if available_classes:
            available_trains.append({
                "train_name": train.get("trainName"),
                "train_number": train.get("trainNumber"),
                "departure_time": train.get("departureTime"),
                "arrival_time": train.get("arrivalTime"),
                "duration": train.get("duration"),
                "from_station": f"{train.get('fromStnName')} ({train.get('fromStnCode')})",
                "to_station": f"{train.get('toStnName')} ({train.get('toStnCode')})",
                "total_available_seats": total_available_seats,
                "available_classes": available_classes,
            })

    return available_trains


def _get_fastest_trains(trains_data: List[Dict], limit: int = 3) -> List[Dict]:
    trains_with_duration = []
    for train in trains_data:
        duration_str = train.get("duration") or "00:00"
        try:
            hours, mins = map(int, duration_str.split(":"))
            total_minutes = hours * 60 + mins
            trains_with_duration.append({
                "train_name": train.get("trainName"),
                "train_number": train.get("trainNumber"),
                "duration": duration_str,
                "duration_minutes": total_minutes,
                "departure_time": train.get("departureTime"),
                "arrival_time": train.get("arrivalTime"),
            })
        except (ValueError, AttributeError):
            continue

    trains_with_duration.sort(key=lambda x: x["duration_minutes"])
    return trains_with_duration[:limit]


def _get_cheapest_trains(
    trains_data: List[Dict],
    class_preference: str = "SL",
    limit: int = 3,
) -> List[Dict]:
    trains_with_fare = []
    for train in trains_data:
        for cls in train.get("classes", []):
            if (cls.get("enqClass") or "").upper() == class_preference.upper():
                try:
                    fare = float(cls.get("totalFare", 0))
                    trains_with_fare.append({
                        "train_name": train.get("trainName"),
                        "train_number": train.get("trainNumber"),
                        "fare": fare,
                        "class": cls.get("className"),
                        "availability": cls.get("availablityStatus"),
                        "departure_time": train.get("departureTime"),
                        "duration": train.get("duration"),
                    })
                except (ValueError, TypeError):
                    continue

    trains_with_fare.sort(key=lambda x: x["fare"])
    return trains_with_fare[:limit]


def _process_train_search_results(trains_data: List[Dict]) -> Dict:
    available_trains = _get_trains_with_available_tickets(trains_data)
    average_fares = _calculate_average_fares(trains_data)
    fastest_trains = _get_fastest_trains(trains_data)
    cheapest_sl = _get_cheapest_trains(trains_data, "SL")
    cheapest_3a = _get_cheapest_trains(trains_data, "3A")
    total_available_seats = sum(t["total_available_seats"] for t in available_trains)

    return {
        "status": True,
        "summary": {
            "total_trains": len(trains_data),
            "trains_with_available_tickets": len(available_trains),
            "total_available_seats": total_available_seats,
        },
        "available_trains": [
            {
                "train_name": t["train_name"],
                "train_number": t["train_number"],
                "departure": t["departure_time"],
                "arrival": t["arrival_time"],
                "duration": t["duration"],
                "route": f"{t['from_station']} → {t['to_station']}",
                "available_seats": t["total_available_seats"],
                "available_classes_count": len(t["available_classes"]),
                "classes": t["available_classes"],
            }
            for t in available_trains
        ],
        "fare_analysis": {
            "by_class": average_fares,
            "cheapest_options": {
                "sleeper_class": cheapest_sl,
                "ac_3_tier": cheapest_3a,
            },
        },
        "fastest_trains": fastest_trains,
        "recommendations": {
            "best_for_speed": fastest_trains[0] if fastest_trains else None,
            "best_for_budget": cheapest_sl[0] if cheapest_sl else None,
            "most_available": max(available_trains, key=lambda x: x["total_available_seats"]) if available_trains else None,
        },
    }


# ------------------------------------------------------------------------
# MCP Tools
# ------------------------------------------------------------------------

@mcp.tool()
def get_station_code(station_name: str) -> Dict:
    """
    Find the primary Indian Railways station code and name matching a query.
    """
    url = f"https://solr.easemytrip.com/v1/api/auto/GetTrainAutoSuggest/{station_name}"
    try:
        response = requests.get(url, headers=_HEADERS, timeout=10)
        response.raise_for_status()
        stations = response.json()
        

        if stations and isinstance(stations, list):
            first = stations[0]
            return {"status": True, "code": first.get("Code"), "name": first.get("Name")}
        return {"status": False, "message": f"No station found for '{station_name}'"}
    except requests.exceptions.RequestException as e:
        return {"status": False, "error": str(e)}


@mcp.tool()
def get_all_station_codes(station_name: str) -> Dict:
    """
    Fetch all matching Indian Railways station names and codes using EaseMyTrip AutoSuggest.
    """
    url = f"https://solr.easemytrip.com/v1/api/auto/GetTrainAutoSuggest/{station_name}"
    try:
        response = requests.get(url, headers=_HEADERS, timeout=10)
        response.raise_for_status()
        stations = response.json()

        if stations and isinstance(stations, list):
            station_list = [
                {"code": s.get("Code"), "name": s.get("Name")}
                for s in stations
                if s.get("Code") and s.get("Name")
            ]
            return {"status": True, "stations": station_list}
        return {"status": False, "stations": [], "message": f"No stations found for '{station_name}'"}
    except requests.exceptions.RequestException as e:
        return {"status": False, "stations": [], "error": str(e)}


@mcp.tool()
def search_trains(
    from_station_code: str,
    to_station_code: str,
    travel_date: str,
    coupon_code: str = "",
) -> Dict:
    """
    Search for trains between two station codes (e.g., 'NGP' to 'NDLS').
    Accepts travel_date in YYYY-MM-DD or DD/MM/YYYY format.
    """
    formatted_date = _format_date_ddmmyyyy(travel_date)
    trains = _search_trains_raw(from_station_code, to_station_code, formatted_date, coupon_code)

    if trains is None:
        return {"status": False, "message": "Failed to fetch train data from EaseMyTrip API."}
    if not trains:
        return {
            "status": False,
            "message": f"No trains found from {from_station_code} to {to_station_code} on {formatted_date}.",
        }

    return {
        "status": True,
        "from_code": from_station_code,
        "to_code": to_station_code,
        "journey_date": formatted_date,
        "total_trains": len(trains),
        "trains": trains,
    }


@mcp.tool()
def analyze_trains_for_route(
    from_station_code: str,
    to_station_code: str,
    travel_date: str,
    coupon_code: str = "",
) -> Dict:
    """
    Search trains and return comprehensive analysis: available seats, fastest trains,
    cheapest SL/3A options, class-wise average fares, and recommendations.
    Accepts travel_date in YYYY-MM-DD or DD/MM/YYYY format.
    """
    formatted_date = _format_date_ddmmyyyy(travel_date)
    trains = _search_trains_raw(from_station_code, to_station_code, formatted_date, coupon_code)

    if trains is None:
        return {"status": False, "message": "Failed to fetch train data from EaseMyTrip API."}
    if not trains:
        return {
            "status": False,
            "route": f"{from_station_code} → {to_station_code}",
            "journey_date": formatted_date,
            "message": "No trains found for this route.",
        }

    analysis = _process_train_search_results(trains)
    analysis["route"] = f"{from_station_code} → {to_station_code}"
    analysis["journey_date"] = formatted_date
    return analysis


@mcp.tool()
def analyze_train_itinerary(legs: List[Dict], option_name: str = "Unknown Route") -> Dict:
    """
    Analyze all train legs in an itinerary. Each leg dict should include:
    mode ('train'), from, to, from_code, to_code, journey_date (YYYY-MM-DD or DD/MM/YYYY).
    """
    train_legs = [leg for leg in legs if (leg.get("mode") or "").lower() == "train"]
    if not train_legs:
        return {
            "status": False,
            "message": "No train journeys found in this route",
            "option_name": option_name,
        }

    leg_analysis = []
    for leg in train_legs:
        from_station = leg.get("from", "")
        to_station = leg.get("to", "")
        from_code = leg.get("from_code", "")
        to_code = leg.get("to_code", "")
        formatted_date = _format_date_ddmmyyyy(leg.get("journey_date", ""))

        try:
            trains_data = _search_trains_raw(from_code, to_code, formatted_date)
            if trains_data:
                details = _process_train_search_results(trains_data)
                details["route"] = f"{from_station} ({from_code}) → {to_station} ({to_code})"
                details["journey_date"] = formatted_date
                leg_analysis.append(details)
            else:
                leg_analysis.append({
                    "route": f"{from_station} ({from_code}) → {to_station} ({to_code})",
                    "journey_date": formatted_date,
                    "status": False,
                    "message": "No trains found for this route",
                })
        except Exception as e:
            leg_analysis.append({
                "route": f"{from_station} ({from_code}) → {to_station} ({to_code})",
                "journey_date": formatted_date,
                "status": False,
                "error": str(e),
                "message": f"Error fetching train data: {str(e)}",
            })

    total_trains = sum(
        leg.get("summary", {}).get("total_trains", 0)
        for leg in leg_analysis
        if leg.get("status", False)
    )
    total_available = sum(
        leg.get("summary", {}).get("trains_with_available_tickets", 0)
        for leg in leg_analysis
        if leg.get("status", False)
    )

    return {
        "status": True,
        "option_name": option_name,
        "overall_statistics": {
            "total_trains_found": total_trains,
            "trains_with_available_tickets": total_available,
        },
        "leg_wise_analysis": leg_analysis,
    }


@mcp.tool()
def get_cheapest_trains(
    from_station_code: str,
    to_station_code: str,
    travel_date: str,
    class_preference: str = "SL",
    limit: int = 3,
) -> Dict:
    """
    Get the cheapest trains for a specific class (e.g., SL, 3A, 2A, 1A, 3E, CC, 2S).
    """
    formatted_date = _format_date_ddmmyyyy(travel_date)
    trains = _search_trains_raw(from_station_code, to_station_code, formatted_date)
    if not trains:
        return {"status": False, "trains": [], "message": "No trains found."}

    cheapest = _get_cheapest_trains(trains, class_preference, limit)
    return {
        "status": True,
        "class_preference": class_preference.upper(),
        "journey_date": formatted_date,
        "cheapest_trains": cheapest,
    }


@mcp.tool()
def get_fastest_trains(
    from_station_code: str,
    to_station_code: str,
    travel_date: str,
    limit: int = 3,
) -> Dict:
    """
    Get the fastest trains between two stations based on journey duration.
    """
    formatted_date = _format_date_ddmmyyyy(travel_date)
    trains = _search_trains_raw(from_station_code, to_station_code, formatted_date)
    if not trains:
        return {"status": False, "trains": [], "message": "No trains found."}

    fastest = _get_fastest_trains(trains, limit)
    return {
        "status": True,
        "journey_date": formatted_date,
        "fastest_trains": fastest,
    }


if __name__ == "__main__":
    mcp.run()