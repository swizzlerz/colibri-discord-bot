import json
import re
import urllib.parse
import urllib.request
from config import DEFAULT_LOCATION, DEFAULT_COORDS
from utils import log_error

def extract_weather_location(text):
    match = re.search(
        r"\b(?:in|for|at)\s+((?:[^\W\d_]|[\s,.'’-])+?)(?=\s+(?:today|tonight|tomorrow|tommorow|tmrw|this week|right now|later|on)\b|[?!]|\.\s*$|$)",
        text,
        flags=re.IGNORECASE
    )

    if match:
        loc = match.group(1).strip(" ,.-")
        loc = re.sub(
            r"\b(?:(?:this|next|the)\s+)?(?:today|tonight|tomorrow|tommorow|tmrw|weekend|week|morning|afternoon|evening|night)\b",
            "",
            loc,
            flags=re.IGNORECASE
        ).strip(" ,.-")

        if not re.match(r"^(?:[^\W\d_]|[\s,.'’-])+$", loc):
            return DEFAULT_LOCATION

        # Only treat as a city if it's 2–35 chars and 3 words or fewer
        if 2 <= len(loc) <= 35 and len(loc.split()) <= 3:
            return loc

    return DEFAULT_LOCATION

WMO_CODES = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Depositing rime fog", 51: "Light drizzle", 53: "Drizzle",
    55: "Dense drizzle", 61: "Slight rain", 63: "Rain", 65: "Heavy rain",
    71: "Slight snow", 73: "Snow", 75: "Heavy snow", 77: "Snow grains",
    80: "Rain showers", 81: "Moderate rain showers", 82: "Violent rain showers",
    85: "Slight snow showers", 86: "Heavy snow showers",
    95: "Thunderstorm", 96: "Thunderstorm with hail", 99: "Severe thunderstorm with hail",
}

def _geocode(location):
    # Try the whole text as a city name, then treat trailing words as region/country
    if "," in location:
        city, qualifier = location.split(",", 1)
        attempts = [(city.strip(), qualifier.strip())]
    else:
        words = location.split()
        attempts = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(len(words), 0, -1)]

    for name, qualifier in attempts:
        url = (
            "https://geocoding-api.open-meteo.com/v1/search?name="
            + urllib.parse.quote(name)
            + "&count=20&language=en&format=json"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "ColibriBot/1.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            results = json.loads(resp.read().decode("utf-8")).get("results") or []

        for r in results:
            region_names = [str(r.get(k, "")).lower() for k in ("admin1", "country", "country_code")]
            if not qualifier or qualifier.lower() in region_names:
                return r
    return None

def _get_open_meteo_weather(location, display_location, use_default_coords):
    try:
        lat, lon = None, None
        resolved_name = display_location

        if use_default_coords and DEFAULT_COORDS and "," in DEFAULT_COORDS:
            parts = [p.strip() for p in DEFAULT_COORDS.split(",", 1)]
            lat, lon = float(parts[0]), float(parts[1])
        else:
            place = _geocode(location)
            if not place:
                log_error("Weather Warning", f"Open-Meteo found no match for: {location}", level="WARNING")
                return ""
            lat, lon = place["latitude"], place["longitude"]
            resolved_name = ", ".join(p for p in (place["name"], place.get("admin1"), place.get("country")) if p)

        meteo_url = (
            "https://api.open-meteo.com/v1/forecast?latitude="
            + str(lat)
            + "&longitude="
            + str(lon)
            + "&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m"
            + "&daily=temperature_2m_max,temperature_2m_min&timezone=auto&forecast_days=2"
        )

        req = urllib.request.Request(meteo_url, headers={"User-Agent": "ColibriBot/1.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        cur = data.get("current", {})
        daily = data.get("daily", {})
        max_temps = daily.get("temperature_2m_max", [])
        min_temps = daily.get("temperature_2m_min", [])

        desc = WMO_CODES.get(cur.get("weather_code"), "Unknown")
        today_hi = max_temps[0] if len(max_temps) > 0 else "?"
        today_lo = min_temps[0] if len(min_temps) > 0 else "?"
        tmrw_hi = max_temps[1] if len(max_temps) > 1 else today_hi
        tmrw_lo = min_temps[1] if len(min_temps) > 1 else today_lo

        return (
            f"\n\n[Live Weather Data for {resolved_name}]\n"
            f"Current: {cur.get('temperature_2m', '?')}°C (Feels like {cur.get('apparent_temperature', '?')}°C), {desc}, Wind {cur.get('wind_speed_10m', '?')} km/h\n"
            f"Today's High/Low: {today_hi}°C / {today_lo}°C\n"
            f"Tomorrow's High/Low: {tmrw_hi}°C / {tmrw_lo}°C\n"
            f"[Use this live weather data to answer directly.]"
        )
    except Exception:
        log_error("Weather Error", f"Location: {location} (wttr.in + Open-Meteo failed)")
        print(f"Weather fetch failed for {location} (details saved to error.log)")
        return ""

def get_live_weather(text):
    location = extract_weather_location(text)
    norm_loc = re.sub(r"[^a-z0-9\s]", "", location.lower()).strip()
    norm_default = re.sub(r"[^a-z0-9\s]", "", DEFAULT_LOCATION.lower()).strip()
    default_city = DEFAULT_LOCATION.split(",")[0].strip().lower()
    use_default_coords = norm_loc in (norm_default, default_city)

    if use_default_coords:
        encoded_loc = urllib.parse.quote(DEFAULT_COORDS, safe=",") if DEFAULT_COORDS else urllib.parse.quote(DEFAULT_LOCATION)
        display_location = DEFAULT_LOCATION
    else:
        encoded_loc = urllib.parse.quote(location)
        display_location = location

    try:
        url = f"https://wttr.in/{encoded_loc}?format=j1"
        req = urllib.request.Request(url, headers={"User-Agent": "curl/8.0"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        current_list = data.get("current_condition") or []
        weather_list = data.get("weather") or []
        if current_list and weather_list:
            curr = current_list[0]
            today = weather_list[0]
            tomorrow = weather_list[1] if len(weather_list) > 1 else weather_list[0]
            return (
                f"\n\n[Live Weather Data for {display_location}]\n"
                f"Current: {curr['temp_C']}°C (Feels like {curr['FeelsLikeC']}°C), {curr['weatherDesc'][0]['value']}, Wind {curr['windspeedKmph']} km/h\n"
                f"Today's High/Low: {today['maxtempC']}°C / {today['mintempC']}°C\n"
                f"Tomorrow's High/Low: {tomorrow['maxtempC']}°C / {tomorrow['mintempC']}°C\n"
                f"[Use this live weather data to answer directly.]"
            )
        log_error("Weather Warning", f"wttr.in returned no data for: {location}", level="WARNING")
    except Exception as e:
        log_error("Weather Warning", f"wttr.in failed for {location}: {e!r}", level="WARNING")

    return _get_open_meteo_weather(location, display_location, use_default_coords)
