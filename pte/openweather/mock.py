import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit


CITIES = json.loads((Path(__file__).resolve().parents[1] / "cities.json").read_text(encoding="utf-8"))
HOUR = 3600
DAY = 24 * HOUR
FORECAST_START = int(time.time()) // HOUR * HOUR
WEATHER = [{"id": 800, "main": "Clear", "description": "clear sky", "icon": "01d"}]


def geocode(query):
    name = query.get("q", [""])[0].split(",", 1)[0].strip().casefold()
    return [
        {field: city[field] for field in ("name", "country", "lat", "lon")}
        for city in CITIES
        if name in city["searchNames"]
    ]


def forecast(city):
    temperature = city["temperature"]
    start_of_day = FORECAST_START // DAY * DAY
    conditions = {
        "weather": WEATHER, "humidity": 66, "pressure": 1018, "wind_speed": 3.2, "clouds": 0,
    }
    return {
        "lat": city["lat"], "lon": city["lon"], "timezone": "Europe/Prague", "timezone_offset": 3600,
        "current": {
            **conditions, "dt": FORECAST_START, "temp": temperature, "feels_like": temperature - 2,
            "sunrise": start_of_day + 7 * HOUR, "sunset": start_of_day + 15 * HOUR,
        },
        "hourly": [
            {
                **conditions, "dt": FORECAST_START + hour * HOUR,
                "temp": temperature + hour % 5, "feels_like": temperature + hour % 5 - 2, "pop": 0,
            }
            for hour in range(48)
        ],
        "daily": [
            {
                **conditions, "dt": start_of_day + day * DAY + 12 * HOUR,
                "temp": {"min": temperature - 3, "max": temperature + 4, "day": temperature + 2},
                "pop": 0,
            }
            for day in range(8)
        ],
    }


FORECASTS = {(city["lat"], city["lon"]): forecast(city) for city in CITIES}


class OpenWeatherMock(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        query = parse_qs(url.query)

        if url.path == "/health":
            self.send_json(200, {"status": "UP"})
        elif url.path == "/geo/1.0/direct":
            self.send_json(200, geocode(query))
        elif url.path == "/data/3.0/onecall":
            try:
                coordinates = (float(query["lat"][0]), float(query["lon"][0]))
            except (KeyError, ValueError):
                self.send_json(400, {"message": "Latitude and longitude are required"})
                return

            data = FORECASTS.get(coordinates)
            if data is None:
                self.send_json(404, {"message": "Outside the PTE city pool"})
                return

            excluded = query.get("exclude", [""])[0].split(",")
            self.send_json(200, {key: value for key, value in data.items() if key not in excluded})
        else:
            self.send_json(404, {"message": "Unknown OpenWeather endpoint"})

    def send_json(self, status, body):
        payload = json.dumps(body, separators=(",", ":")).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


if __name__ == "__main__":
    port = int(os.environ.get("PTE_OPENWEATHER_PORT", "8080"))
    ThreadingHTTPServer(("", port), OpenWeatherMock).serve_forever()
