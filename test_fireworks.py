"""Start a short right-to-left firework preview for the tracker plugin."""

import json
import os
import tempfile
import time
import uuid
from pathlib import Path


MARKER_PATH = Path(tempfile.gettempdir()) / "ledmatrix-new-years-tracker-test.json"
STAGE_SECONDS = 3


def main():
    marker = {
        "started_at_monotonic": time.monotonic(),
        "run_id": uuid.uuid4().hex,
        "stage_seconds": STAGE_SECONDS,
    }
    temporary_path = MARKER_PATH.with_name(
        f".{MARKER_PATH.name}.{os.getpid()}.tmp"
    )
    with temporary_path.open("w", encoding="utf-8") as marker_file:
        json.dump(marker, marker_file)
        marker_file.flush()
        os.fsync(marker_file.fileno())
    os.replace(temporary_path, MARKER_PATH)
    print(
        "Firework test started: Sydney, India, UK, New York, then Hawaii; "
        f"one landmark at a time, {STAGE_SECONDS} seconds each."
    )


if __name__ == "__main__":
    main()

