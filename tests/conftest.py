"""Every test runs against a throwaway database, never the learner's real one."""

import os
import tempfile
from pathlib import Path

# The database path is read when the package is imported, so it is set before any test imports it.
os.environ["PIIX_TALK_DB"] = str(Path(tempfile.mkdtemp(prefix="piix-talk-test-")) / "test.db")
