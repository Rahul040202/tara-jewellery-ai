"""Validate the JSON product dataset supplied as a command-line argument."""

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    args = parser.parse_args()
    with args.dataset.open(encoding="utf-8") as source:
        records = json.load(source)
    if not isinstance(records, list):
        parser.error("dataset must contain a JSON array")
    print(f"Validated {len(records)} product records")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
