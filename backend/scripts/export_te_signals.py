"""Export provisional Telugu signal phrases for human review."""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.signal_matching import SIGNALS_PATH  # noqa: E402
from app.signal_review import export_te_signals  # noqa: E402


OUTPUT_DIR = BACKEND_DIR / "kb" / "review"


if __name__ == "__main__":
    batch_paths = export_te_signals(SIGNALS_PATH, OUTPUT_DIR)
    print(f"Exported {len(batch_paths)} Telugu signal review batches:")
    for batch_path in batch_paths:
        print(f"  {batch_path}")
