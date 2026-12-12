from datetime import date

import requests

# Simple weather code descriptions from Open-Meteo (WMO codes)
WEATHER_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Foggy",
    48: "Rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    71: "Slight snow",
    73: "Moderate snow",
    75: "Heavy snow",
    80: "Rain showers",
    95: "Thunderstorm",
}


def get_city_weather(city: str) -> dict:
    """Fetch the current live weather and 3-day forecast for a city using Open-Meteo (free, no key).

    Args:
        city: Name of the destination city (e.g. 'Valencia', 'Lisbon', 'Tokyo').
    """
    try:
        # 1. Convert city name -> latitude & longitude
        geo_resp = requests.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": city, "count": 1, "language": "en", "format": "json"},
            timeout=8,
        )
        geo_resp.raise_for_status()
        results = geo_resp.json().get("results") or []
        if not results:
            return {"error": f"Could not find coordinates for '{city}'."}

        place = results[0]
        lat, lon = place["latitude"], place["longitude"]

        # 2. Fetch live current weather + 3-day daily highs/lows
        weather_resp = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,weather_code,wind_speed_10m",
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                "forecast_days": 3,
                "timezone": "auto",
            },
            timeout=8,
        )
        weather_resp.raise_for_status()
        data = weather_resp.json()
        current = data.get("current", {})
        daily = data.get("daily", {})

        code = current.get("weather_code", -1)
        return {
            "city": place.get("name", city),
            "country": place.get("country", ""),
            "current_temp_c": current.get("temperature_2m"),
            "condition": WEATHER_CODES.get(code, f"Weather code {code}"),
            "wind_kmh": current.get("wind_speed_10m"),
            "next_3_days_max_c": daily.get("temperature_2m_max", []),
            "next_3_days_min_c": daily.get("temperature_2m_min", []),
            "rain_chance_pct": daily.get("precipitation_probability_max", []),
        }
    except Exception as exc:
        return {"error": f"Weather lookup failed: {exc}"}


def convert_currency(amount: float, from_currency: str, to_currency: str) -> dict:
    """Convert a travel budget amount using live exchange rates from Frankfurter API (free, no key).

    Args:
        amount: Amount of money to convert (e.g. 500.0).
        from_currency: 3-letter ISO source currency code (e.g. 'EUR', 'USD', 'GBP').
        to_currency: 3-letter ISO target currency code (e.g. 'PLN', 'JPY', 'USD', 'GBP').
    """
    src = from_currency.strip().upper()
    dst = to_currency.strip().upper()
    if src == dst:
        return {
            "from": src,
            "to": dst,
            "original_amount": amount,
            "converted_amount": round(amount, 2),
            "rate": 1.0,
        }

    try:
        resp = requests.get(
            "https://api.frankfurter.app/latest",
            params={"amount": amount, "from": src, "to": dst},
            timeout=8,
        )
        resp.raise_for_status()
        data = resp.json()
        converted = data.get("rates", {}).get(dst)
        if converted is None:
            return {"error": f"Unsupported currency code: {dst}"}

        return {
            "from": src,
            "to": dst,
            "original_amount": amount,
            "converted_amount": round(float(converted), 2),
            "rate": round(float(converted) / max(amount, 0.0001), 4),
            "date": data.get("date", ""),
        }
    except Exception as exc:
        return {"error": f"Currency conversion failed: {exc}"}


def get_typical_trip_weather(city: str, start_date: str, end_date: str) -> dict:
    """Look up typical weather for future travel dates using the same dates last year (Open-Meteo Archive).

    Args:
        city: Destination city name (e.g. 'Valencia', 'Tokyo').
        start_date: Trip start date in YYYY-MM-DD format.
        end_date: Trip end date in YYYY-MM-DD format.
    """
    try:
        geo_resp = requests.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": city, "count": 1, "language": "en", "format": "json"},
            timeout=8,
        )
        geo_resp.raise_for_status()
        results = geo_resp.json().get("results") or []
        if not results:
            return {"error": f"Could not find coordinates for '{city}'."}

        place = results[0]
        s = date.fromisoformat(start_date)
        e = date.fromisoformat(end_date)
        # Shift to the same calendar dates in the previous year for historical climate reference
        hist_start = s.replace(year=s.year - 1)
        hist_end = e.replace(year=e.year - 1)
        if hist_end >= date.today():
            hist_start = hist_start.replace(year=hist_start.year - 1)
            hist_end = hist_end.replace(year=hist_end.year - 1)

        resp = requests.get(
            "https://archive-api.open-meteo.com/v1/archive",
            params={
                "latitude": place["latitude"],
                "longitude": place["longitude"],
                "start_date": hist_start.isoformat(),
                "end_date": hist_end.isoformat(),
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum",
                "timezone": "auto",
            },
            timeout=8,
        )
        resp.raise_for_status()
        daily = resp.json().get("daily", {})
        maxs = [x for x in daily.get("temperature_2m_max", []) if x is not None]
        mins = [x for x in daily.get("temperature_2m_min", []) if x is not None]
        rain = [x for x in daily.get("precipitation_sum", []) if x is not None]

        return {
            "city": place.get("name", city),
            "country": place.get("country", ""),
            "reference_period": f"{hist_start.isoformat()} to {hist_end.isoformat()} (same dates last year)",
            "avg_daily_high_c": round(sum(maxs) / len(maxs), 1) if maxs else None,
            "avg_daily_low_c": round(sum(mins) / len(mins), 1) if mins else None,
            "rainy_days": sum(1 for r in rain if r >= 1.0),
            "total_days_checked": len(rain),
        }
    except Exception as exc:
        return {"error": f"Historical weather lookup failed: {exc}"}

