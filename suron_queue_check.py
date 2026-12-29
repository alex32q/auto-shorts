#!/usr/bin/env python3
"""Validate Suron Ka Safar song queue before any licensed production step.

This gate deliberately refuses to process lyrics/reference audio unless the
operator has confirmed the necessary rights for lyrics, composition, and any
reference recording. It does not download third-party recordings.
"""
import csv
import os
import sys
from pathlib import Path

QUEUE = Path("suron_queue/songs.csv")
LYRICS_DIR = Path("suron_queue/lyrics")

def truthy(value):
    return str(value or "").strip().lower() in {"yes", "true", "1", "confirmed"}

def main():
    if not QUEUE.exists():
        print(f"Queue file missing: {QUEUE}")
        sys.exit(1)
    ready, skipped = [], []
    with QUEUE.open(newline="", encoding="utf-8-sig") as f:
        for number, row in enumerate(csv.DictReader(f), start=2):
            title = (row.get("song_title") or "").strip()
            lyric_file = (row.get("lyrics_file") or "").strip()
            reasons = []
            if not title:
                reasons.append("missing song_title")
            if not truthy(row.get("rights_confirmed")):
                reasons.append("rights_confirmed is not yes")
            if not (row.get("license_note") or "").strip():
                reasons.append("missing license_note")
            if not lyric_file:
                reasons.append("missing lyrics_file")
            else:
                path = (LYRICS_DIR / lyric_file).resolve()
                if LYRICS_DIR.resolve() not in path.parents or not path.is_file():
                    reasons.append(f"lyrics file not found inside {LYRICS_DIR}")
            item = {"row": number, "title": title or "(untitled)"}
            if reasons:
                skipped.append((item, reasons))
            else:
                ready.append(item)

    print("SURON QUEUE VALIDATION")
    print(f"Ready for licensed production: {len(ready)}")
    for item in ready:
        print(f"  READY row {item['row']}: {item['title']}")
    print(f"Skipped: {len(skipped)}")
    for item, reasons in skipped:
        print(f"  SKIP row {item['row']}: {item['title']} — {'; '.join(reasons)}")
    if not ready:
        print("No songs passed the rights and file checks. No audio was generated or uploaded.")
        sys.exit(2)

if __name__ == "__main__":
    main()
