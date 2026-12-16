import json
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

TOKEN = os.environ["DISCORD_TOKEN"]
GUILD_ID = int(os.environ["GUILD_ID"])

# IDs created by /setup are saved here (a Docker volume in production) so the
# bot needs no manual channel/role IDs. Env vars, when set, take precedence.
STATE_PATH = Path(os.getenv("STATE_PATH", "data/state.json"))

_ID_KEYS = ("SUGGESTIONS_CHANNEL_ID", "ANNOUNCEMENTS_CHANNEL_ID", "ADMIN_ROLE_ID")


def _load_state() -> dict:
    try:
        return json.loads(STATE_PATH.read_text())
    except (FileNotFoundError, ValueError):
        return {}


_state = _load_state()
SUGGESTIONS_CHANNEL_ID = int(os.getenv("SUGGESTIONS_CHANNEL_ID") or _state.get("SUGGESTIONS_CHANNEL_ID", 0))
ANNOUNCEMENTS_CHANNEL_ID = int(os.getenv("ANNOUNCEMENTS_CHANNEL_ID") or _state.get("ANNOUNCEMENTS_CHANNEL_ID", 0))
ADMIN_ROLE_ID = int(os.getenv("ADMIN_ROLE_ID") or _state.get("ADMIN_ROLE_ID", 0))


# Release announcements (all optional; polling is skipped when GITHUB_TOKEN is unset).
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "").strip()
GITHUB_REPO = os.getenv("GITHUB_REPO", "").strip() or "DreadHeadHippy/Consoomer"
ANNOUNCE_PRERELEASES = os.getenv("ANNOUNCE_PRERELEASES", "").strip() == "1"


def get_state(key: str, default=None):
    """Read a value from the persisted state file."""
    return _load_state().get(key, default)


def set_state(**values) -> None:
    """Persist arbitrary JSON-serialisable values (counters, last-seen release, ...)."""
    state = _load_state()
    state.update(values)
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2))


def next_id(kind: str) -> int:
    """Return the next number for a counter such as "suggestion" or "bug" (S-n / B-n)."""
    key = f"{kind}_counter"
    n = int(get_state(key, 0)) + 1
    set_state(**{key: n})
    return n


def save_state(**ids: int) -> None:
    """Persist IDs and apply them to the running bot."""
    for key, value in ids.items():
        if key not in _ID_KEYS:
            raise KeyError(key)
        globals()[key] = int(value)
    set_state(**{k: int(v) for k, v in ids.items()})
