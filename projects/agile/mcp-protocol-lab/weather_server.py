"""
Classroom Weather Station - MCP Server

This program creates a small weather station.

Students can use the weather station to:
1. Get the current weather for a city (calls a real weather API).
2. Download the last few days of temperatures for a city.
3. See the weather data saved in the database.
4. Run a simple linear regression on saved temperatures.
5. See past regression results.

All results are saved in a SQLite database file
called weather.db (in the same folder as this file).

The weather station also provides:
- An "about" page (MCP Resource).
- A temperature trend template (MCP Prompt).

Weather API:
- Open-Meteo (https://open-meteo.com)
- Free for classroom use. No API key needed.

Run this file using:
    python server.py
"""


# --------------------------------------------------
# STEP 1: Import the libraries
# --------------------------------------------------

import json
import sqlite3
import urllib.parse
import urllib.request

from datetime import datetime, timezone, date, timedelta
from pathlib import Path
from typing import Annotated
from pydantic import Field

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError


# --------------------------------------------------
# STEP 2: Create the MCP server
# --------------------------------------------------

# This creates a server named "Classroom Weather Station".
# The AI client connects to this server to use its tools.

mcp = MCPServer("Classroom Weather Station")


# --------------------------------------------------
# STEP 3: Settings
# --------------------------------------------------

# The database file is saved next to this Python file.
DATABASE_FILE = Path(__file__).resolve().parent / "weather.db"

# Web addresses for the Open-Meteo API.
GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

# Stop waiting for the API after 15 seconds.
API_TIMEOUT_SECONDS = 15

# A student must ask for a whole number of days from 3 to 30.
# (A regression line needs at least 3 points to be useful.)
Days = Annotated[
    int,
    Field(strict=True, ge=3, le=30)
]

# A student can see between 1 and 50 saved rows at once.
RowLimit = Annotated[
    int,
    Field(strict=True, ge=1, le=50)
]


# --------------------------------------------------
# STEP 4: Set up the SQLite database
# --------------------------------------------------

# The database has three tables:
#
# 1. current_weather
#    One row each time we ask for the current weather.
#
# 2. daily_temperatures
#    One row per city per day (the day's high and low).
#    If we download the same day again, the row is replaced,
#    so there are no duplicates.
#
# 3. regression_results
#    One row each time we run a linear regression.

def open_database():
    """Open the database and create tables if needed."""

    connection = sqlite3.connect(DATABASE_FILE)

    # Lets us read rows like dictionaries: row["city"]
    connection.row_factory = sqlite3.Row

    connection.executescript("""
        CREATE TABLE IF NOT EXISTS current_weather (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            city            TEXT NOT NULL,
            latitude        REAL NOT NULL,
            longitude       REAL NOT NULL,
            temperature_c   REAL,
            wind_speed_kmh  REAL,
            humidity_pct    REAL,
            observed_at     TEXT,
            saved_at        TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS daily_temperatures (
            city      TEXT NOT NULL,
            day       TEXT NOT NULL,
            max_c     REAL,
            min_c     REAL,
            saved_at  TEXT NOT NULL,
            PRIMARY KEY (city, day)
        );

        CREATE TABLE IF NOT EXISTS regression_results (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            city              TEXT NOT NULL,
            first_day         TEXT NOT NULL,
            last_day          TEXT NOT NULL,
            points_used       INTEGER NOT NULL,
            slope_c_per_day   REAL NOT NULL,
            intercept_c       REAL NOT NULL,
            r_squared         REAL,
            predicted_day     TEXT NOT NULL,
            predicted_max_c   REAL NOT NULL,
            saved_at          TEXT NOT NULL
        );
    """)

    return connection


def now_text():
    """Return the current time as text (UTC)."""

    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# --------------------------------------------------
# STEP 5: Call the weather API
# --------------------------------------------------

def call_api(url, parameters):
    """Send a request to the weather API and return the JSON reply."""

    full_url = url + "?" + urllib.parse.urlencode(parameters)

    try:
        with urllib.request.urlopen(
            full_url,
            timeout=API_TIMEOUT_SECONDS
        ) as response:
            return json.loads(response.read().decode("utf-8"))

    except Exception as error:
        raise ToolError(
            "Could not reach the weather API. "
            f"({type(error).__name__}) Try again later."
        )


def find_city(city: str):
    """Turn a city name into a name, latitude and longitude."""

    city_name = city.strip()

    if city_name == "":
        raise ToolError("Please give a city name.")

    reply = call_api(GEOCODING_URL, {
        "name": city_name,
        "count": 1,
        "language": "en",
        "format": "json"
    })

    results = reply.get("results") or []

    if not results:
        raise ToolError(
            f"City '{city_name}' was not found. "
            "Check the spelling and try again."
        )

    place = results[0]

    # Build a clear name, for example "Toronto, Canada".
    full_name = place["name"]

    if place.get("country"):
        full_name = full_name + ", " + place["country"]

    return full_name, place["latitude"], place["longitude"]


# --------------------------------------------------
# STEP 6: Simple linear regression (by hand)
# --------------------------------------------------

# We want a straight line:   y = slope * x + intercept
#
# x = day number (0, 1, 2, ...)
# y = the day's highest temperature
#
# Formulas:
#   slope     = sum((x - x_mean) * (y - y_mean))
#               / sum((x - x_mean) ** 2)
#   intercept = y_mean - slope * x_mean
#
# R squared tells us how well the line fits:
#   1.0 = perfect straight line
#   0.0 = the line explains nothing

def linear_regression(x_values, y_values):
    """Return slope, intercept and R squared."""

    count = len(x_values)

    x_mean = sum(x_values) / count
    y_mean = sum(y_values) / count

    top = 0
    bottom = 0

    for x, y in zip(x_values, y_values):
        top = top + (x - x_mean) * (y - y_mean)
        bottom = bottom + (x - x_mean) ** 2

    slope = top / bottom
    intercept = y_mean - slope * x_mean

    # Calculate R squared.
    total_error = 0
    line_error = 0

    for x, y in zip(x_values, y_values):
        prediction = slope * x + intercept
        total_error = total_error + (y - y_mean) ** 2
        line_error = line_error + (y - prediction) ** 2

    if total_error == 0:
        # Every temperature was the same.
        r_squared = None
    else:
        r_squared = 1 - line_error / total_error

    return slope, intercept, r_squared


# --------------------------------------------------
# STEP 7: MCP Tool - Get the current weather
# --------------------------------------------------

@mcp.tool()
def get_current_weather(city: str) -> dict:
    """
    Get the current weather for a city from the weather API.

    The result is saved in the database
    (table: current_weather).
    """

    city_name, latitude, longitude = find_city(city)

    reply = call_api(FORECAST_URL, {
        "latitude": latitude,
        "longitude": longitude,
        "current": (
            "temperature_2m,"
            "relative_humidity_2m,"
            "wind_speed_10m"
        ),
        "timezone": "auto"
    })

    current = reply.get("current", {})

    reading = {
        "city": city_name,
        "latitude": latitude,
        "longitude": longitude,
        "temperature_c": current.get("temperature_2m"),
        "wind_speed_kmh": current.get("wind_speed_10m"),
        "humidity_pct": current.get("relative_humidity_2m"),
        "observed_at": current.get("time"),
        "saved_at": now_text()
    }

    # Save the reading in the database.
    with open_database() as connection:
        cursor = connection.execute(
            """
            INSERT INTO current_weather
            (city, latitude, longitude, temperature_c,
             wind_speed_kmh, humidity_pct, observed_at, saved_at)
            VALUES (:city, :latitude, :longitude, :temperature_c,
                    :wind_speed_kmh, :humidity_pct, :observed_at,
                    :saved_at)
            """,
            reading
        )
        reading["id"] = cursor.lastrowid

    reading["note"] = "Saved to the current_weather table."

    return reading


# --------------------------------------------------
# STEP 8: MCP Tool - Download recent daily temperatures
# --------------------------------------------------

@mcp.tool()
def fetch_daily_temperatures(city: str, days: Days) -> dict:
    """
    Download the daily high and low temperatures
    for the last few days (3 to 30) for a city.

    The results are saved in the database
    (table: daily_temperatures).
    Days that were already saved are updated, not duplicated.

    This data is used by run_linear_regression.
    """

    city_name, latitude, longitude = find_city(city)

    reply = call_api(FORECAST_URL, {
        "latitude": latitude,
        "longitude": longitude,
        "daily": "temperature_2m_max,temperature_2m_min",
        "past_days": days,
        # forecast_days=1 means "include today".
        "forecast_days": 1,
        "timezone": "auto"
    })

    daily = reply.get("daily", {})
    all_days = daily.get("time", [])
    max_values = daily.get("temperature_2m_max", [])
    min_values = daily.get("temperature_2m_min", [])

    # The API returns the past days and then today.
    # Today is not finished yet, so we only keep
    # the first "days" entries (the past days).
    rows = []

    for day, max_c, min_c in zip(
        all_days[:days],
        max_values[:days],
        min_values[:days]
    ):
        if max_c is None:
            continue

        rows.append({
            "city": city_name,
            "day": day,
            "max_c": max_c,
            "min_c": min_c,
            "saved_at": now_text()
        })

    if not rows:
        raise ToolError("The weather API returned no daily data.")

    # Save (or update) each day in the database.
    with open_database() as connection:
        connection.executemany(
            """
            INSERT OR REPLACE INTO daily_temperatures
            (city, day, max_c, min_c, saved_at)
            VALUES (:city, :day, :max_c, :min_c, :saved_at)
            """,
            rows
        )

    return {
        "city": city_name,
        "days_saved": len(rows),
        "first_day": rows[0]["day"],
        "last_day": rows[-1]["day"],
        "temperatures": [
            {"day": r["day"], "max_c": r["max_c"], "min_c": r["min_c"]}
            for r in rows
        ],
        "note": "Saved to the daily_temperatures table."
    }


# --------------------------------------------------
# STEP 9: MCP Tool - Show saved weather data
# --------------------------------------------------

@mcp.tool()
def list_saved_weather(limit: RowLimit = 10) -> dict:
    """
    Show weather data that is already saved in the database.

    This tool only reads the database.
    It does not call the weather API.
    """

    with open_database() as connection:

        current_rows = connection.execute(
            """
            SELECT id, city, temperature_c, wind_speed_kmh,
                   humidity_pct, observed_at
            FROM current_weather
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,)
        ).fetchall()

        # Count how many days are saved for each city.
        city_rows = connection.execute(
            """
            SELECT city,
                   COUNT(*) AS days_saved,
                   MIN(day) AS first_day,
                   MAX(day) AS last_day
            FROM daily_temperatures
            GROUP BY city
            ORDER BY city
            """
        ).fetchall()

    return {
        "recent_current_weather": [dict(row) for row in current_rows],
        "daily_temperatures_by_city": [dict(row) for row in city_rows],
        "units": {"temperature": "Celsius", "wind": "km/h"}
    }


# --------------------------------------------------
# STEP 10: MCP Tool - Run a linear regression
# --------------------------------------------------

@mcp.tool()
def run_linear_regression(city: str) -> dict:
    """
    Fit a straight line to the saved daily high temperatures
    for a city, and predict the next day's high.

    Uses data already saved by fetch_daily_temperatures.
    Use the exact city name from list_saved_weather,
    for example "Toronto, Canada".

    The result is saved in the database
    (table: regression_results).
    """

    city_name = city.strip()

    with open_database() as connection:
        rows = connection.execute(
            """
            SELECT city, day, max_c
            FROM daily_temperatures
            WHERE city = ? COLLATE NOCASE
              AND max_c IS NOT NULL
            ORDER BY day
            """,
            (city_name,)
        ).fetchall()

    if len(rows) < 3:
        raise ToolError(
            f"Found {len(rows)} saved days for '{city_name}'. "
            "At least 3 are needed. "
            "Use fetch_daily_temperatures first, and check the "
            "exact city name with list_saved_weather."
        )

    # Use the city name exactly as it is saved.
    city_name = rows[0]["city"]

    # x = number of days since the first day.
    first_day = date.fromisoformat(rows[0]["day"])

    x_values = []
    y_values = []

    for row in rows:
        this_day = date.fromisoformat(row["day"])
        x_values.append((this_day - first_day).days)
        y_values.append(row["max_c"])

    slope, intercept, r_squared = linear_regression(
        x_values,
        y_values
    )

    # Predict the day after the last saved day.
    last_day = date.fromisoformat(rows[-1]["day"])
    next_day = last_day + timedelta(days=1)
    next_x = (next_day - first_day).days
    prediction = slope * next_x + intercept

    result = {
        "city": city_name,
        "first_day": rows[0]["day"],
        "last_day": rows[-1]["day"],
        "points_used": len(rows),
        "slope_c_per_day": round(slope, 3),
        "intercept_c": round(intercept, 3),
        "r_squared": (
            round(r_squared, 3) if r_squared is not None else None
        ),
        "predicted_day": next_day.isoformat(),
        "predicted_max_c": round(prediction, 1),
        "saved_at": now_text()
    }

    # Save the result in the database.
    with open_database() as connection:
        cursor = connection.execute(
            """
            INSERT INTO regression_results
            (city, first_day, last_day, points_used,
             slope_c_per_day, intercept_c, r_squared,
             predicted_day, predicted_max_c, saved_at)
            VALUES (:city, :first_day, :last_day, :points_used,
                    :slope_c_per_day, :intercept_c, :r_squared,
                    :predicted_day, :predicted_max_c, :saved_at)
            """,
            result
        )
        result["id"] = cursor.lastrowid

    if slope > 0:
        trend = "warming"
    elif slope < 0:
        trend = "cooling"
    else:
        trend = "flat"

    result["trend"] = trend
    result["note"] = (
        "Saved to the regression_results table. "
        "A straight line is a classroom model, "
        "not a real weather forecast."
    )

    return result


# --------------------------------------------------
# STEP 11: MCP Tool - Show past regression results
# --------------------------------------------------

@mcp.tool()
def list_regression_results(limit: RowLimit = 10) -> dict:
    """
    Show regression results saved in the database.

    This tool only reads the database.
    """

    with open_database() as connection:
        rows = connection.execute(
            """
            SELECT * FROM regression_results
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,)
        ).fetchall()

    return {"results": [dict(row) for row in rows]}


# --------------------------------------------------
# STEP 12: MCP Resource - About the weather station
# --------------------------------------------------

@mcp.resource("weather://about")
def about_weather_station() -> str:
    """Return information about the weather station."""

    return (
        "This is a classroom weather station. "
        "Weather data comes from the free Open-Meteo API. "
        "Temperatures are in Celsius and wind in km/h. "
        f"Data is saved in the SQLite file {DATABASE_FILE.name}, "
        "so it stays after the server stops. "
        "The linear regression is a simple straight-line model "
        "for learning, not a real forecast."
    )


# --------------------------------------------------
# STEP 13: MCP Prompt - Temperature trend
# --------------------------------------------------

@mcp.prompt()
def temperature_trend(city: str, days: str = "14") -> str:
    """Create a prompt that studies a city's temperature trend."""

    return (
        f"I want to study the temperature trend in {city}. "
        f"First, download the last {days} days of temperatures. "
        "Then run a linear regression on the saved data. "
        "Explain the slope and R squared in simple words, "
        "and tell me the predicted high for the next day. "
        "Remind me this is a simple model, not a real forecast."
    )


# --------------------------------------------------
# STEP 14: Start the MCP server
# --------------------------------------------------

if __name__ == "__main__":

    # Make sure the database and tables exist.
    open_database().close()

    # Start the server using standard input/output.
    # Do not use print() here, because standard output
    # is used for MCP communication.

    mcp.run(transport="stdio")
