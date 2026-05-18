"""Command line interface for msdial-eic-reader."""

from __future__ import annotations

import argparse
import json
import sys

from .reader import AefFormatError, MsdialEicArchive


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="msdial-eic-reader",
        description="Read MS-DIAL AlignResult*.EIC.aef archives as JSON.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    summary = subparsers.add_parser("summary", help="print archive version and feature count")
    summary.add_argument("file", help="path to AlignResult*.EIC.aef")

    feature = subparsers.add_parser("feature", help="read one zero-based feature index")
    feature.add_argument("file", help="path to AlignResult*.EIC.aef")
    feature.add_argument("index", type=int, help="zero-based feature index")
    feature.add_argument("--max-points", type=int, default=900, help="max points per trace; 0 returns all points")

    window = subparsers.add_parser("window", help="read a window of zero-based feature indices")
    window.add_argument("file", help="path to AlignResult*.EIC.aef")
    window.add_argument("start", type=int, help="zero-based start index")
    window.add_argument("count", type=int, help="number of features to read")
    window.add_argument("--max-points", type=int, default=900, help="max points per trace; 0 returns all points")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    archive = MsdialEicArchive(args.file)

    try:
        if args.command == "summary":
            payload = archive.summary()
        elif args.command == "feature":
            payload = archive.read_feature(args.index, max_points_per_trace=args.max_points)
        elif args.command == "window":
            payload = archive.read_window(args.start, args.count, max_points_per_trace=args.max_points)
        else:
            parser.error(f"unknown command: {args.command}")
    except (AefFormatError, IndexError, OSError, ValueError) as exc:
        parser.exit(1, f"error: {exc}\n")

    json.dump(payload, sys.stdout, separators=(",", ":"))
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
