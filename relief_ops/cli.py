"""Single-command CLI entrypoint for HackShpere Relief Ops."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .pipeline import process_text
from .storage import DEFAULT_EXPORT_TXT_PATH, format_export_text


def main() -> int:
    parser = argparse.ArgumentParser(
        description="HackShpere Flood Relief Agent System (single-command CLI)"
    )
    parser.add_argument("file", nargs="?", help="Path to message pack or live update text file")
    parser.add_argument("--reset", action="store_true", help="Reset existing state before running")
    args = parser.parse_args()

    if not args.file:
        print("Usage: ./run.sh <messages_file.txt> [--reset]", file=sys.stderr)
        return 1

    file_path = Path(args.file)
    if not file_path.exists():
        print(f"Error: file not found: {file_path}", file=sys.stderr)
        return 1

    raw_text = file_path.read_text(encoding="utf-8")
    state = process_text(raw_text=raw_text, reset=args.reset)

    print(format_export_text(state))
    print(f"\n[Saved plan & trace to {DEFAULT_EXPORT_TXT_PATH}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
