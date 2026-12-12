from pathlib import Path

from src.models import TripPreferences

# Store local user data in a "data/" folder (ignored by Git via .gitignore)
DATA_DIR = Path("data")
LAST_PREFS_FILE = DATA_DIR / "last_preferences.json"


def save_last_preferences(prefs: TripPreferences) -> None:
    """Save the user's latest validated preferences to disk as JSON."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LAST_PREFS_FILE.write_text(prefs.model_dump_json(indent=2), encoding="utf-8")


def load_last_preferences() -> TripPreferences | None:
    """Load previously saved preferences from disk, if they exist."""
    if not LAST_PREFS_FILE.exists():
        return None
    try:
        raw_json = LAST_PREFS_FILE.read_text(encoding="utf-8")
        return TripPreferences.model_validate_json(raw_json)
    except Exception:
        # If the file was corrupted or schema changed, fall back cleanly to defaults
        return None


def clear_last_preferences() -> None:
    """Delete the saved preferences file so the form resets to defaults."""
    if LAST_PREFS_FILE.exists():
        LAST_PREFS_FILE.unlink()
