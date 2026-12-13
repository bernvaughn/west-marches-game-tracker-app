#!/usr/bin/env python3
"""
Screenshot script for enchantment pages.

Usage (from repo root):
    uv run scripts/screenshot_pages.py --url "/enchantments/" --output enchantments.png
"""

import argparse
import subprocess
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="Screenshot enchantment pages.")
    parser.add_argument(
        "--url",
        required=True,
        help="URL path (including leading slash) to screenshot, e.g. /enchantments/",
    )
    parser.add_argument(
        "--output",
        required=True,
        help="Output file path (e.g. enchantments.png)",
    )
    parser.add_argument(
        "--width",
        type=int,
        default=1200,
        help="Browser viewport width (default 1200)",
    )
    parser.add_argument(
        "--height",
        type=int,
        default=800,
        help="Browser viewport height (default 800)",
    )
    args = parser.parse_args()

    # Build the full URL
    base_url = "http://localhost:8000"
    full_url = f"{base_url}{args.url}"

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        sys.executable,
        "scripts/screenshot_pages.py",
        "--url",
        full_url,
        "--output",
        str(output_path),
        "--width",
        str(args.width),
        "--height",
        str(args.height),
    ]

    print(f"Running: {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print("STDOUT:", result.stdout)
        print("STDERR:", result.stderr)
        sys.exit(result.returncode)

    print(f"Screenshot saved to {output_path}")


if __name__ == "__main__":
    main()
