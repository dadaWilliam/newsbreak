#!/usr/bin/env python3
"""
One-Sentence Topic Page Generator
Usage: python generate.py "Event description here."
"""

import sys
import os
from pathlib import Path

# Load .env before importing anything that needs API keys
from dotenv import load_dotenv
load_dotenv()

# Validate environment
missing = [k for k in ("ANTHROPIC_API_KEY", "TAVILY_API_KEY") if not os.environ.get(k)]
if missing:
    print(f"Error: missing environment variables: {', '.join(missing)}", file=sys.stderr)
    print("Copy .env.example to .env and fill in your API keys.", file=sys.stderr)
    sys.exit(1)

from src.pipeline import run


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python generate.py \"One-sentence event description.\"")
        sys.exit(1)

    event_sentence = " ".join(sys.argv[1:]).strip()
    if not event_sentence:
        print("Error: event description cannot be empty.")
        sys.exit(1)

    print(f"Input: {event_sentence!r}")
    output_path = run(event_sentence, output_dir=Path("output"))
    print(f"\nDone → {output_path.resolve()}")


if __name__ == "__main__":
    main()
