"""Import a completed Telugu signal review batch."""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.signal_matching import SIGNALS_PATH  # noqa: E402
from app.signal_review import import_te_signals  # noqa: E402


INPUT_DIR = BACKEND_DIR / "kb" / "review"


if __name__ == "__main__":
    result = import_te_signals(SIGNALS_PATH, INPUT_DIR)
    print(
        f"Imported {result['approved']} approved and "
        f"{result['rejected']} rejected Telugu phrases from {INPUT_DIR}"
    )
