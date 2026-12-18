"""Practical 10: Weather Alert Tool using Open-Meteo API, requests, caching, and JSON."""

from __future__ import annotations

import argparse
import json
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Sequence

import requests

GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

RAIN_PROBABILITY_THRESHOLD = 60.0
HEAT_TEMPERATURE_THRESHOLD_C = 40.0
CACHE_TTL_SECONDS = 30 * 60  # 30 minutes
MAX_RETRIES = 3
DEFAULT_TIMEOUT_SECONDS = 10.0

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CACHE_PATH = BASE_DIR / "weather_cache.json"
DEFAULT_HISTORY_PATH = BASE_DIR / "alert_history.json"


class WeatherToolError(Exception):
    """Base error for weather alert processing."""


class WeatherAPIError(WeatherToolError):
    """Raised when the weather API fails or returns invalid data."""


class CityNotFoundError(WeatherToolError):
    """Raised when geocoding finds no matching city."""


def evaluate_weather_alerts(max_temp_c: float, rain_probability: float) -> list[str]:
    """Apply Practical 10 alert rules: rain probability > 60% or temperature > 40 C."""
    alerts: list[str] = []
    if rain_probability > RAIN_PROBABILITY_THRESHOLD:
        alerts.append(
            f"RAIN ALERT: Rain probability is {rain_probability:.0f}% (above {RAIN_PROBABILITY_THRESHOLD:.0f}%)."
        )
    if max_temp_c > HEAT_TEMPERATURE_THRESHOLD_C:
        alerts.append(
            f"HEAT ALERT: Max temperature is {max_temp_c:.1f} C (above {HEAT_TEMPERATURE_THRESHOLD_C:.0f} C)."
        )
    return alerts


def parse_geocoding_response(payload: Any, city: str) -> dict[str, Any]:
    """Validate and extract the top geocoding match for a city."""
    if not isinstance(payload, dict):
        raise WeatherAPIError(f"Invalid geocoding response format for '{city}'.")

    results = payload.get("results")
    if not results:
        raise CityNotFoundError(f"City '{city}' was not found by the geocoding API.")
    if not isinstance(results, list) or not isinstance(results[0], dict):
        raise WeatherAPIError(f"Malformed geocoding results for '{city}'.")

    top = results[0]
    try:
        latitude = float(top["latitude"])
        longitude = float(top["longitude"])
        name = str(top["name"]).strip()
    except (KeyError, TypeError, ValueError) as exc:
        raise WeatherAPIError(f"Incomplete location coordinates in geocoding response for '{city}'.") from exc

    country = str(top.get("country") or "").strip()
    return {
        "city": name or city.strip(),
        "country": country,
        "latitude": latitude,
        "longitude": longitude,
    }


def parse_forecast_response(payload: Any, city: str) -> dict[str, Any]:
    """Validate and extract daily max/min temperature and rain probability from Open-Meteo."""
    if not isinstance(payload, dict):
        raise WeatherAPIError(f"Invalid forecast response format for '{city}'.")

    daily = payload.get("daily")
    if not isinstance(daily, dict):
        raise WeatherAPIError(f"Missing 'daily' forecast block for '{city}'.")

    try:
        dates = daily["time"]
        max_temps = daily["temperature_2m_max"]
        min_temps = daily["temperature_2m_min"]
        rain_probs = daily["precipitation_probability_max"]
        if not (dates and max_temps and min_temps and rain_probs):
            raise ValueError("Empty daily forecast arrays.")
        forecast_date = str(dates[0])
        max_temp_c = float(max_temps[0])
        min_temp_c = float(min_temps[0])
        rain_probability = float(rain_probs[0])
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise WeatherAPIError(f"Malformed daily forecast metrics for '{city}'.") from exc

    current_temp_c: float | None = None
    current_block = payload.get("current")
    if isinstance(current_block, dict) and current_block.get("temperature_2m") is not None:
        try:
            current_temp_c = float(current_block["temperature_2m"])
        except (TypeError, ValueError):
            current_temp_c = None

    return {
        "forecast_date": forecast_date,
        "max_temp_c": round(max_temp_c, 2),
        "min_temp_c": round(min_temp_c, 2),
        "current_temp_c": round(current_temp_c, 2) if current_temp_c is not None else None,
        "rain_probability": round(rain_probability, 2),
    }


class WeatherAlertTool:
    """Weather alert client with retries, 30-minute JSON caching, and alert history."""

    def __init__(
        self,
        cache_path: str | Path = DEFAULT_CACHE_PATH,
        history_path: str | Path = DEFAULT_HISTORY_PATH,
        session: Any | None = None,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        max_retries: int = MAX_RETRIES,
        cache_ttl_seconds: int = CACHE_TTL_SECONDS,
        retry_delay_seconds: float = 0.5,
        clock_fn: Callable[[], float] = time.time,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.cache_path = Path(cache_path)
        self.history_path = Path(history_path)
        self.session = session or requests.Session()
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.cache_ttl_seconds = cache_ttl_seconds
        self.retry_delay_seconds = retry_delay_seconds
        self.clock_fn = clock_fn
        self.sleep_fn = sleep_fn

    def _load_json_file(self, path: Path, default: Any) -> Any:
        if not path.exists():
            return default
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return default

    def _save_json_file(self, path: Path, payload: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _request_json_with_retries(self, url: str, params: dict[str, Any]) -> Any:
        """Perform an HTTP GET with timeout and retry up to `max_retries` times on failure."""
        total_attempts = 1 + self.max_retries
        last_error: Exception | None = None

        for attempt in range(1, total_attempts + 1):
            try:
                response = self.session.get(url, params=params, timeout=self.timeout_seconds)
                response.raise_for_status()
                return response.json()
            except (requests.RequestException, ValueError) as exc:
                last_error = exc
                if attempt < total_attempts and self.retry_delay_seconds > 0:
                    self.sleep_fn(self.retry_delay_seconds)

        raise WeatherAPIError(
            f"API request failed after {total_attempts} attempt(s) "
            f"(1 initial + {self.max_retries} retries): {last_error}"
        ) from last_error

    def _get_cached_city(self, city_key: str) -> dict[str, Any] | None:
        cache = self._load_json_file(self.cache_path, {})
        if not isinstance(cache, dict):
            return None
        entry = cache.get(city_key)
        if not isinstance(entry, dict):
            return None

        cached_at = entry.get("cached_at")
        if not isinstance(cached_at, (int, float)):
            return None

        age = self.clock_fn() - float(cached_at)
        if 0 <= age < self.cache_ttl_seconds:
            return entry
        return None

    def _set_cached_city(self, city_key: str, entry: dict[str, Any]) -> None:
        cache = self._load_json_file(self.cache_path, {})
        if not isinstance(cache, dict):
            cache = {}
        cache[city_key] = entry
        self._save_json_file(self.cache_path, cache)

    def fetch_city_forecast(self, city: str) -> dict[str, Any]:
        """Return forecast and alerts for a city, reusing 30-minute cached data when fresh."""
        clean_city = city.strip()
        if not clean_city:
            raise ValueError("City name cannot be empty.")
        city_key = clean_city.lower()

        cached = self._get_cached_city(city_key)
        if cached is not None:
            forecast = cached["forecast"]
            alerts = evaluate_weather_alerts(forecast["max_temp_c"], forecast["rain_probability"])
            return {
                "city": cached["city"],
                "country": cached.get("country", ""),
                "latitude": cached["latitude"],
                "longitude": cached["longitude"],
                "forecast": forecast,
                "alerts": alerts,
                "from_cache": True,
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }

        geo_payload = self._request_json_with_retries(
            GEOCODING_URL,
            {"name": clean_city, "count": 1, "language": "en", "format": "json"},
        )
        location = parse_geocoding_response(geo_payload, clean_city)

        forecast_payload = self._request_json_with_retries(
            FORECAST_URL,
            {
                "latitude": location["latitude"],
                "longitude": location["longitude"],
                "current": "temperature_2m",
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                "forecast_days": 1,
                "timezone": "auto",
            },
        )
        forecast = parse_forecast_response(forecast_payload, location["city"])
        alerts = evaluate_weather_alerts(forecast["max_temp_c"], forecast["rain_probability"])

        cache_entry = {
            "city": location["city"],
            "country": location["country"],
            "latitude": location["latitude"],
            "longitude": location["longitude"],
            "forecast": forecast,
            "cached_at": self.clock_fn(),
        }
        self._set_cached_city(city_key, cache_entry)

        return {
            "city": location["city"],
            "country": location["country"],
            "latitude": location["latitude"],
            "longitude": location["longitude"],
            "forecast": forecast,
            "alerts": alerts,
            "from_cache": False,
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }

    def save_alert_history(self, records: Sequence[dict[str, Any]]) -> Path:
        """Append weather check results and triggered alerts to the JSON history file."""
        history = self._load_json_file(self.history_path, [])
        if not isinstance(history, list):
            history = []

        for rec in records:
            history.append(
                {
                    "checked_at": rec["checked_at"],
                    "city": rec["city"],
                    "country": rec.get("country", ""),
                    "forecast_date": rec["forecast"]["forecast_date"],
                    "max_temp_c": rec["forecast"]["max_temp_c"],
                    "min_temp_c": rec["forecast"]["min_temp_c"],
                    "rain_probability": rec["forecast"]["rain_probability"],
                    "alerts": rec["alerts"],
                    "from_cache": rec["from_cache"],
                }
            )

        self._save_json_file(self.history_path, history)
        return self.history_path

    def load_alert_history(self) -> list[dict[str, Any]]:
        """Read saved alert history entries from JSON."""
        history = self._load_json_file(self.history_path, [])
        return history if isinstance(history, list) else []

    def check_cities(self, cities: Sequence[str], save_history: bool = True) -> dict[str, Any]:
        """Check forecasts for multiple cities without crashing on individual API/network errors."""
        results: list[dict[str, Any]] = []
        errors: list[dict[str, str]] = []

        for city in cities:
            try:
                result = self.fetch_city_forecast(city)
                results.append(result)
            except (WeatherToolError, ValueError) as exc:
                errors.append({"city": city.strip() or city, "error": str(exc)})

        if save_history and results:
            self.save_alert_history(results)

        return {"results": results, "errors": errors}


# ----------------------------------------------------------------------
# Formatting Helpers
# ----------------------------------------------------------------------


def print_weather_report(report: dict[str, Any]) -> None:
    """Print weather forecasts, rain/heat alerts, and any graceful API errors."""
    for rec in report["results"]:
        f = rec["forecast"]
        source = "CACHE" if rec["from_cache"] else "LIVE API"
        loc = f"{rec['city']}, {rec['country']}" if rec["country"] else rec["city"]
        current_str = f" | Now: {f['current_temp_c']:.1f} C" if f["current_temp_c"] is not None else ""
        print(
            f"\n[{source}] {loc} ({f['forecast_date']})"
            f"\n  Temp: {f['min_temp_c']:.1f} C - {f['max_temp_c']:.1f} C{current_str}"
            f" | Rain Probability: {f['rain_probability']:.0f}%"
        )
        if rec["alerts"]:
            for alert in rec["alerts"]:
                print(f"  !! {alert}")
        else:
            print("  OK: No rain or heat alerts.")

    for err in report["errors"]:
        print(f"\n[ERROR] {err['city']}: {err['error']}")


def print_history(history: list[dict[str, Any]]) -> None:
    """Display saved alert history entries."""
    print("\n--- Saved Weather Alert History ---")
    if not history:
        print("No history recorded yet.")
        return

    for idx, entry in enumerate(history, start=1):
        alerts_text = "; ".join(entry["alerts"]) if entry["alerts"] else "None"
        src = "CACHE" if entry.get("from_cache") else "API"
        print(
            f"{idx}. [{entry['checked_at']}] {entry['city']} ({src}) | "
            f"Max: {entry['max_temp_c']:.1f} C, Rain: {entry['rain_probability']:.0f}% | Alerts: {alerts_text}"
        )


# ----------------------------------------------------------------------
# Automated Tests & Demo (Offline-Safe)
# ----------------------------------------------------------------------


class _FakeResponse:
    """Minimal requests.Response stand-in for deterministic offline tests."""

    def __init__(self, status_code: int, payload: Any) -> None:
        self.status_code = status_code
        self._payload = payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def json(self) -> Any:
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


class _FakeSession:
    """Mock requests.Session simulating Open-Meteo, transient retries, and offline failure."""

    def __init__(self, mode: str = "normal") -> None:
        self.mode = mode
        self.calls: list[tuple[str, dict[str, Any], float | None]] = []
        self.fail_counter = 0

    def get(self, url: str, params: dict[str, Any], timeout: float | None = None) -> _FakeResponse:
        self.calls.append((url, dict(params), timeout))

        if self.mode == "offline":
            raise requests.ConnectionError("Failed to establish a new connection: [Errno 11001] getaddrinfo failed")

        if self.mode == "flaky_then_ok":
            self.fail_counter += 1
            if self.fail_counter <= 3:
                raise requests.Timeout("Read timed out")

        if self.mode == "malformed":
            if url == GEOCODING_URL:
                return _FakeResponse(200, {"results": [{"name": "TestCity", "latitude": 19.0, "longitude": 72.8}]})
            return _FakeResponse(200, {"unexpected": "schema"})

        if url == GEOCODING_URL:
            city = params["name"].lower()
            coords = {
                "mumbai": {"name": "Mumbai", "country": "India", "latitude": 19.07, "longitude": 72.87},
                "jaipur": {"name": "Jaipur", "country": "India", "latitude": 26.91, "longitude": 75.78},
                "bengaluru": {"name": "Bengaluru", "country": "India", "latitude": 12.97, "longitude": 77.59},
            }
            if city not in coords:
                return _FakeResponse(200, {})
            return _FakeResponse(200, {"results": [coords[city]]})

        if url == FORECAST_URL:
            lat = round(float(params["latitude"]), 2)
            # Mumbai: Rain > 60% (75%)
            if lat == 19.07:
                return _FakeResponse(
                    200,
                    {
                        "current": {"temperature_2m": 31.2},
                        "daily": {
                            "time": ["2026-12-16"],
                            "temperature_2m_max": [33.5],
                            "temperature_2m_min": [25.1],
                            "precipitation_probability_max": [75],
                        },
                    },
                )
            # Jaipur: Heat > 40 C (43.4 C)
            if lat == 26.91:
                return _FakeResponse(
                    200,
                    {
                        "current": {"temperature_2m": 41.0},
                        "daily": {
                            "time": ["2026-12-16"],
                            "temperature_2m_max": [43.4],
                            "temperature_2m_min": [28.0],
                            "precipitation_probability_max": [10],
                        },
                    },
                )
            # Bengaluru: Normal (28 C, 60% -> boundary NOT above 60%)
            return _FakeResponse(
                200,
                {
                    "current": {"temperature_2m": 24.0},
                    "daily": {
                        "time": ["2026-12-16"],
                        "temperature_2m_max": [28.0],
                        "temperature_2m_min": [18.5],
                        "precipitation_probability_max": [60],
                    },
                },
            )

        raise AssertionError(f"Unexpected URL: {url}")


def run_tests() -> None:
    """Run automated tests covering alerts, caching, retries, validation, and offline safety."""
    # 1. Alert threshold rule tests (strictly > 60% rain, strictly > 40 C heat)
    assert evaluate_weather_alerts(40.0, 60.0) == []
    assert len(evaluate_weather_alerts(40.1, 60.0)) == 1
    assert len(evaluate_weather_alerts(35.0, 61.0)) == 1
    assert len(evaluate_weather_alerts(42.0, 80.0)) == 2

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        cache_file = tmp / "cache.json"
        history_file = tmp / "history.json"
        now = [1_700_000_000.0]

        # 2. Multi-city live fetch + 30-min cache + history save
        session = _FakeSession(mode="normal")
        tool = WeatherAlertTool(
            cache_path=cache_file,
            history_path=history_file,
            session=session,
            clock_fn=lambda: now[0],
            sleep_fn=lambda _: None,
        )

        report1 = tool.check_cities(["Mumbai", "Jaipur", "Bengaluru"])
        assert report1["errors"] == []
        assert len(report1["results"]) == 3
        assert len(session.calls) == 6  # 2 calls (geo + forecast) per city
        assert all(call[2] == DEFAULT_TIMEOUT_SECONDS for call in session.calls)

        by_city = {r["city"]: r for r in report1["results"]}
        assert any("RAIN ALERT" in a for a in by_city["Mumbai"]["alerts"])
        assert any("HEAT ALERT" in a for a in by_city["Jaipur"]["alerts"])
        assert by_city["Bengaluru"]["alerts"] == []

        # 15 minutes later -> must reuse cache (0 new HTTP calls)
        now[0] += 15 * 60
        calls_before = len(session.calls)
        report2 = tool.check_cities(["Mumbai", "Jaipur"])
        assert len(session.calls) == calls_before
        assert all(r["from_cache"] is True for r in report2["results"])

        # 31 minutes after initial fetch -> cache expired -> refreshes from API
        now[0] += 16 * 60
        report3 = tool.check_cities(["Mumbai"])
        assert len(session.calls) == calls_before + 2
        assert report3["results"][0]["from_cache"] is False

        # History saved cleanly
        history = tool.load_alert_history()
        assert len(history) == 6  # 3 + 2 + 1

        # 3. Retry rule: fails 3 times, succeeds on 4th attempt (1 initial + 3 retries)
        flaky_session = _FakeSession(mode="flaky_then_ok")
        sleeps: list[float] = []
        flaky_tool = WeatherAlertTool(
            cache_path=tmp / "flaky_cache.json",
            history_path=tmp / "flaky_history.json",
            session=flaky_session,
            retry_delay_seconds=0.25,
            sleep_fn=sleeps.append,
        )
        flaky_report = flaky_tool.check_cities(["Mumbai"])
        assert flaky_report["errors"] == []
        assert len(flaky_report["results"]) == 1
        assert len(sleeps) == 3

        # 4. Malformed response validation
        bad_tool = WeatherAlertTool(
            cache_path=tmp / "bad_cache.json",
            history_path=tmp / "bad_history.json",
            session=_FakeSession(mode="malformed"),
            sleep_fn=lambda _: None,
        )
        bad_report = bad_tool.check_cities(["TestCity"])
        assert bad_report["results"] == []
        assert len(bad_report["errors"]) == 1

        # 5. REQUIRED TEST CASE: Internet off -> shows error, retries 3 times, does NOT crash
        offline_session = _FakeSession(mode="offline")
        offline_tool = WeatherAlertTool(
            cache_path=tmp / "offline_cache.json",
            history_path=tmp / "offline_history.json",
            session=offline_session,
            sleep_fn=lambda _: None,
        )
        offline_report = offline_tool.check_cities(["Mumbai", "Delhi"])
        assert offline_report["results"] == []
        assert len(offline_report["errors"]) == 2
        assert len(offline_session.calls) == 2 * (1 + MAX_RETRIES)  # 4 attempts per city
        assert "failed after 4 attempt(s)" in offline_report["errors"][0]["error"]

    print("All Practical 10 weather alert, caching, retry, and offline tests passed!")


def run_demo() -> None:
    """Run an offline-safe demonstration showing alerts, caching, history, and offline error handling."""
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        tool = WeatherAlertTool(
            cache_path=tmp / "demo_cache.json",
            history_path=tmp / "demo_history.json",
            session=_FakeSession(mode="normal"),
            sleep_fn=lambda _: None,
        )

        print("1) Checking cities via API (simulated Open-Meteo):")
        print_weather_report(tool.check_cities(["Mumbai", "Jaipur", "Bengaluru"]))

        print("\n2) Re-checking Mumbai & Jaipur within 30 minutes (served from cache):")
        print_weather_report(tool.check_cities(["Mumbai", "Jaipur"]))

        print("\n3) Simulating internet off (graceful error, no crash):")
        offline_tool = WeatherAlertTool(
            cache_path=tmp / "offline_cache.json",
            history_path=tmp / "offline_history.json",
            session=_FakeSession(mode="offline"),
            sleep_fn=lambda _: None,
        )
        print_weather_report(offline_tool.check_cities(["Delhi", "Chennai"]))

        print_history(tool.load_alert_history())


def interactive_cli(cache_path: Path, history_path: Path) -> None:
    """Run an interactive terminal menu for checking live city weather alerts."""
    menu = (
        "\n--- Weather Alert Tool (Open-Meteo) ---\n"
        "1. Check Weather Alerts for Cities\n"
        "2. View Saved Alert History\n"
        "3. Clear Cache\n"
        "4. Run Built-in Tests\n"
        "0. Exit"
    )
    tool = WeatherAlertTool(cache_path=cache_path, history_path=history_path)

    while True:
        print(menu)
        choice = input("Select an option: ").strip()

        if choice == "1":
            raw = input("Enter city names (comma-separated, e.g., Mumbai, Jaipur, Delhi): ")
            cities = [c.strip() for c in raw.split(",") if c.strip()]
            if not cities:
                print("Please enter at least one city name.")
                continue
            report = tool.check_cities(cities)
            print_weather_report(report)

        elif choice == "2":
            print_history(tool.load_alert_history())

        elif choice == "3":
            if cache_path.exists():
                cache_path.unlink()
                print(f"Cleared cache file: {cache_path}")
            else:
                print("Cache is already empty.")

        elif choice == "4":
            run_tests()

        elif choice == "0":
            print("Goodbye.")
            break

        else:
            print("Invalid choice. Please select a valid option.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Practical 10: Weather Alert Tool")
    parser.add_argument(
        "--cities",
        nargs="+",
        help="Check live weather alerts for one or more cities and exit",
    )
    parser.add_argument(
        "--cache",
        default=str(DEFAULT_CACHE_PATH),
        help="Path to JSON cache file",
    )
    parser.add_argument(
        "--history",
        default=str(DEFAULT_HISTORY_PATH),
        help="Path to JSON alert history file",
    )
    parser.add_argument("--test", action="store_true", help="Run built-in automated tests and exit")
    parser.add_argument("--demo", action="store_true", help="Run an offline-safe demonstration and exit")
    args = parser.parse_args()

    if args.test:
        run_tests()
        return

    if args.demo:
        run_tests()
        run_demo()
        return

    if args.cities:
        tool = WeatherAlertTool(cache_path=args.cache, history_path=args.history)
        report = tool.check_cities(args.cities)
        print_weather_report(report)
        return

    interactive_cli(Path(args.cache), Path(args.history))


if __name__ == "__main__":
    main()
