import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from src.models import DestinationOption, TripItinerary, TripPreferences

DB_PATH = Path("data") / "travel_planner.db"


@dataclass
class SavedTripRecord:
    """One saved trip loaded from our SQLite database."""

    id: int
    created_at: str
    title: str
    destination_city: str
    destination_country: str
    start_date: str
    end_date: str
    currency: str
    estimated_total: float
    preferences: TripPreferences
    destination: DestinationOption
    itinerary: TripItinerary


def _get_connection() -> sqlite3.Connection:
    """Open a connection to the local SQLite database and ensure the table exists."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS saved_trips (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            title TEXT NOT NULL,
            destination_city TEXT NOT NULL,
            destination_country TEXT NOT NULL,
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            currency TEXT NOT NULL,
            estimated_total REAL NOT NULL,
            preferences_json TEXT NOT NULL,
            destination_json TEXT NOT NULL,
            itinerary_json TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def save_trip(
    prefs: TripPreferences,
    destination: DestinationOption,
    itinerary: TripItinerary,
) -> int:
    """Insert a complete trip (preferences + destination + itinerary) into SQLite."""
    with _get_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO saved_trips (
                created_at, title, destination_city, destination_country,
                start_date, end_date, currency, estimated_total,
                preferences_json, destination_json, itinerary_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                datetime.now().strftime("%Y-%m-%d %H:%M"),
                itinerary.title,
                destination.city,
                destination.country,
                prefs.start_date.isoformat(),
                prefs.end_date.isoformat(),
                prefs.currency,
                itinerary.estimated_final_total,
                prefs.model_dump_json(),
                destination.model_dump_json(),
                itinerary.model_dump_json(),
            ),
        )
        return int(cursor.lastrowid)


def list_saved_trips() -> list[SavedTripRecord]:
    """Return all saved trips, newest first."""
    with _get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM saved_trips ORDER BY id DESC"
        ).fetchall()

    trips: list[SavedTripRecord] = []
    for row in rows:
        try:
            trips.append(
                SavedTripRecord(
                    id=row["id"],
                    created_at=row["created_at"],
                    title=row["title"],
                    destination_city=row["destination_city"],
                    destination_country=row["destination_country"],
                    start_date=row["start_date"],
                    end_date=row["end_date"],
                    currency=row["currency"],
                    estimated_total=row["estimated_total"],
                    preferences=TripPreferences.model_validate_json(
                        row["preferences_json"]
                    ),
                    destination=DestinationOption.model_validate_json(
                        row["destination_json"]
                    ),
                    itinerary=TripItinerary.model_validate_json(row["itinerary_json"]),
                )
            )
        except Exception:
            continue
    return trips


def delete_saved_trip(trip_id: int) -> None:
    """Remove a saved trip by its database ID."""
    with _get_connection() as conn:
        conn.execute("DELETE FROM saved_trips WHERE id = ?", (trip_id,))
