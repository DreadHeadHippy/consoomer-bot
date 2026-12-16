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


def save_state(**ids: int) -> None:
    """Persist IDs and apply them to the running bot."""
    state = _load_state()
    for key, value in ids.items():
        if key not in _ID_KEYS:
            raise KeyError(key)
        state[key] = int(value)
        globals()[key] = int(value)
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, indent=2))
