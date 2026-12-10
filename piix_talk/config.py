"""Settings read from the environment, or from a .env file in the repository, all in one place. See "Configuration"
in the README."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# The repository's data/ folder: gitignored, it holds the learner's database.
DATA_DIR = ROOT / "data"


def load_env_file(path: Path) -> None:
    """Put the KEY=value lines of a .env file into the environment. A variable already set (in the shell, or by the
    tests) wins over the file, so one run can still override it. Blank lines and # comments are skipped, and quotes
    around a value are dropped."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.strip().removeprefix("export ").partition("=")
        key = key.strip()
        if not sep or not key or key.startswith("#"):
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key, value)


load_env_file(ROOT / ".env")

LMSTUDIO_URL = os.environ.get("LMSTUDIO_URL", "http://127.0.0.1:1234/v1").rstrip("/")
PORT = int(os.environ.get("PORT", "8765"))
RELOAD = os.environ.get("RELOAD") == "1"


def db_path() -> Path:
    """PIIX_TALK_DB if set, else data/piix_talk.db, keeping a database from before the rename (pii_talk) in use."""
    env = os.environ.get("PIIX_TALK_DB") or os.environ.get("PII_TALK_DB")
    if env:
        return Path(env)
    path = DATA_DIR / "piix_talk.db"
    legacy = DATA_DIR / "pii_talk.db"
    return legacy if legacy.exists() and not path.exists() else path


DB_PATH = db_path()
