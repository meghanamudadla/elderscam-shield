"""Export and import human review batches for Telugu detection phrases."""

from __future__ import annotations

import csv
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Any

import yaml


CSV_FIELDS = ["id", "signal", "phrase", "approved Y/N", "corrected_text", "notes"]
TELUGU_BLOCK = range(0x0C00, 0x0C80)
ZERO_WIDTH_CHARACTERS = {"\u200c", "\u200d"}


def _read_catalog(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("signals"), list):
        raise ValueError(f"{path}: expected a mapping with a signals list")
    return data


def _valid_telugu_phrase(phrase: str) -> bool:
    if not 2 <= len(phrase.split()) <= 8 or "\ufffd" in phrase:
        return False
    has_telugu = False
    for char in phrase:
        if ord(char) in TELUGU_BLOCK:
            has_telugu = True
            continue
        if char.isspace() or char in ZERO_WIDTH_CHARACTERS:
            continue
        if unicodedata.category(char).startswith(("M", "P")):
            continue
        return False
    return has_telugu


def export_te_signals(
    signals_path: Path, review_dir: Path, batch_size: int = 50
) -> list[Path]:
    """Write provisional Telugu phrases to numbered review CSV batches."""
    signals_path = Path(signals_path)
    review_dir = Path(review_dir)
    if batch_size < 1:
        raise ValueError("batch_size must be positive")

    data = _read_catalog(signals_path)
    rows = []
    for signal in data["signals"]:
        if signal["status"] != "provisional":
            continue
        for index, phrase in enumerate(signal["phrases"]["te"], start=1):
            rows.append(
                {
                    "id": f"{signal['id']}-te-{index:03d}",
                    "signal": signal["id"],
                    "phrase": phrase,
                    "approved Y/N": "",
                    "corrected_text": "",
                    "notes": "",
                }
            )

    batches = [
        rows[index : index + batch_size]
        for index in range(0, len(rows), batch_size)
    ]
    paths = [
        review_dir / f"te_signals_batch_{index:03d}.csv"
        for index in range(1, len(batches) + 1)
    ]
    existing = [path for path in paths if path.exists()]
    if existing:
        raise FileExistsError(
            "Refusing to overwrite review batch(es): "
            + ", ".join(str(path) for path in existing)
        )

    review_dir.mkdir(parents=True, exist_ok=True)
    for path, batch in zip(paths, batches):
        with path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS)
            writer.writeheader()
            writer.writerows(batch)
    return paths


def import_te_signals(signals_path: Path, review_path: Path) -> dict[str, int]:
    """Apply a complete review batch set from a CSV file or review directory."""
    signals_path = Path(signals_path)
    review_path = Path(review_path)
    data = _read_catalog(signals_path)
    signal_by_id = {signal["id"]: signal for signal in data["signals"]}

    csv_paths = (
        sorted(review_path.glob("te_signals_batch_*.csv"))
        if review_path.is_dir()
        else [review_path]
    )
    if not csv_paths:
        raise ValueError(f"{review_path}: no Telugu signal review batches found")

    rows = []
    for csv_path in csv_paths:
        with csv_path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames != CSV_FIELDS:
                raise ValueError(f"{csv_path}: columns must be {', '.join(CSV_FIELDS)}")
            rows.extend(reader)

    row_ids: set[str] = set()
    rows_by_signal: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        row_id = row["id"]
        signal_id = row["signal"]
        if not row_id or row_id in row_ids:
            raise ValueError(f"{csv_path}: row ids must be unique and non-empty")
        row_ids.add(row_id)
        signal = signal_by_id.get(signal_id)
        if signal is None or row["phrase"] not in signal["phrases"]["te"]:
            raise ValueError(f"{csv_path}: unknown signal phrase in row {row_id!r}")
        decision = row["approved Y/N"].strip().upper()
        if decision not in {"Y", "N"}:
            raise ValueError(f"{csv_path}: row {row_id!r} needs approved Y or N")
        row["approved Y/N"] = decision
        rows_by_signal[signal_id].append(row)

    expected_rows = {
        f"{signal['id']}-te-{index:03d}"
        for signal in data["signals"]
        if signal["status"] == "provisional"
        for index, _ in enumerate(signal["phrases"]["te"], start=1)
    }
    if row_ids != expected_rows:
        raise ValueError(f"{csv_path}: review rows do not match the exported draft batch")

    approved_count = 0
    rejected_count = 0
    for signal_id, signal_rows in rows_by_signal.items():
        signal = signal_by_id[signal_id]
        approved_phrases = []
        for row in signal_rows:
            if row["approved Y/N"] == "N":
                rejected_count += 1
                continue
            phrase = row["corrected_text"].strip() or row["phrase"]
            if not _valid_telugu_phrase(phrase):
                raise ValueError(f"{csv_path}: invalid Telugu phrase in row {row['id']!r}")
            approved_count += 1
            if phrase not in approved_phrases:
                approved_phrases.append(phrase)
        signal["phrases"]["te"] = approved_phrases
        signal["status"] = (
            "reviewed"
            if len(approved_phrases) == len(signal_rows) and signal_rows
            else "provisional"
        )

    signals_path.write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    return {"approved": approved_count, "rejected": rejected_count}
